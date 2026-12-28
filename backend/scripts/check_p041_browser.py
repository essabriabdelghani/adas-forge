"""Inspect a disposable evidence copy or run Chrome checks. Never review the checkpoint."""
import argparse
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path

import uvicorn
from fastapi import Request, Response
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.deps import build_container, set_container
from app.examples import EXAMPLES
from app.main import app
from scripts.validate_road_video import resume_run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect", action="store_true", help="Serve a read-only copy without any test decisions")
    args = parser.parse_args()
    source = Path(os.environ.get("P041_EVALUATION_DIR", ROOT / "evaluations/p04_1")).resolve()
    cache = ROOT / ".pytest_cache/p041-browser" / time.strftime("%Y%m%d-%H%M%S")
    cache.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=cache, ignore_cleanup_errors=True) as tmp:
        history, snap = resume_run(source, Path(tmp))
        if snap["revision"] != 2 or snap["status"] != "waiting_review" or snap.get("approval"):
            raise ValueError("Expected the unapproved evaluation")
        container = build_container(Settings(data_dir=tmp, dataset_dir=str(ROOT / "data"),
                                    llm_provider="mock", embedding_provider="hash", hitl_policy="always",
                                    nexar_mode="required", vision_allow_download=False,
                                    checkpoint_backend="memory", _env_file=None))
        set_container(container)
        if args.inspect:
            @app.middleware("http")
            async def read_only(request: Request, call_next):
                if request.method not in {"GET", "HEAD"}:
                    return Response("Read-only evidence copy", status_code=403)
                return await call_next(request)

            app.mount("/", StaticFiles(directory=ROOT.parent / "frontend/dist", html=True))
            print("Read-only evidence copy. Select the run under Traceability. Press Ctrl+C to stop.", flush=True)
            try:
                uvicorn.run(app, host="127.0.0.1", port=0)
            finally:
                set_container(None)
            return
        source_text = next(e["source"] for e in EXAMPLES if e["id"] == "aeb-fusion")
        fixture = container.runs.start(source_text, "Disposable browser fixture", "always")
        deadline = time.monotonic() + 90
        while container.runs.snapshot(fixture)["status"] == "running" and time.monotonic() < deadline:
            time.sleep(.1)
        draft = container.runs.snapshot(fixture)
        if draft["status"] != "waiting_review":
            raise RuntimeError(draft["status"])
        print("Fixture revision", draft["revision"], "blockers", draft["blockers"], flush=True)

        @app.middleware("http")
        async def protect(request: Request, call_next):
            if request.method not in {"GET", "HEAD"}:
                if request.url.path != f"/api/runs/{fixture}/review" or request.method != "POST":
                    return Response(status_code=403)
                decision = await request.json()
                if decision["decision"] == "approve" and decision["revision"] == 2:
                    return Response(status_code=403)
            return await call_next(request)

        app.mount("/", StaticFiles(directory=ROOT.parent / "frontend/dist", html=True))
        with closing(socket.socket()) as sock:
            sock.bind(("127.0.0.1", 0))
            url = "http://127.0.0.1:" + str(sock.getsockname()[1])
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=2))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            while not server.started and thread.is_alive():
                time.sleep(.05)
            try:
                if not server.started:
                    raise RuntimeError("Loopback startup failed")
                env = dict(os.environ, NODE_PATH=str(ROOT / ".pytest_cache/p041-playwright/node_modules"))
                subprocess.run(["node", str(ROOT.parent / "frontend/scripts/p041-browser.cjs"),
                                url, snap["id"], fixture, str(draft["revision"])], env=env, cwd=cache,
                               check=True, timeout=240)
            finally:
                server.should_exit = True
                thread.join(10)
                assert history.snapshot(snap["id"]) == snap
                with closing(sqlite3.connect(history.path)) as db:
                    assert not db.execute("SELECT 1 FROM reviews WHERE run_id=?", (snap["id"],)).fetchone()
                print("Evaluation snapshot unchanged, zero review decisions", flush=True)
        assert history.snapshot(fixture)["status"] == "completed"
        records = [d for rev in history.history(fixture)["revisions"] for d in rev["reviews"]]
        assert [d["outcome"] for d in records] == ["changes_requested", "rejected", "approved"]
        assert records[0]["revision"] == records[0]["resulting_revision"] == records[1]["revision"]
        assert records[0]["final_evidence"] == records[1]["reviewed_evidence"]
        assert records[1]["resulting_revision"] == records[2]["revision"] != 2
        for d in records:
            assert d["reviewer"] == "Disposable QA reviewer" and d["request"]["feedback"]
            assert 0 < d["created_at"] <= d["finished_at"]
        print("Verified fixture history and timestamps. Screenshots", cache, flush=True)
        set_container(None)


if __name__ == "__main__":
    main()
