"""Chrome integration test against an isolated SQLite store and the local Tiny model."""
import argparse
import asyncio
import os
import shutil
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.deps import build_container, set_container
from app.examples import EXAMPLES
from app.main import app
from app.vision.analyzer import video_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-outputs", action="store_true", help="Keep MP4 and evidence in a fresh local folder")
    parser.add_argument("--without-media", action="store_true",
                        help="Run the review and export checks without private media or model weights")
    args = parser.parse_args()
    if args.without_media and args.keep_outputs:
        parser.error("No media to keep in the review-only check.")
    clips = [ROOT / f"data/nexar/collision/{key}.mp4" for key in ("00208", "00171")]
    weights = ROOT / "data/models/yolox_tiny.onnx"
    frontend = ROOT.parent / "frontend"
    if args.without_media:
        clips = []
    for path in ([*clips, weights] if clips else []) + [frontend / "dist/index.html"]:
        if not path.is_file():
            raise FileNotFoundError(path)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, socket.socket() as sock:
        token = secrets.token_hex(24)
        container = build_container(Settings(data_dir=tmp, dataset_dir=str(ROOT / "data"), nexar_mode="off",
                                             checkpoint_backend="sqlite", llm_provider="mock", embedding_provider="hash",
                                             vision_allow_download=False, review_token=token, _env_file=None))
        set_container(container)
        source = next(e["source"] for e in EXAMPLES if e["id"] == "aeb-fusion")
        rid = container.runs.start(source, "Disposable browser test", "always")
        deadline = time.monotonic() + 90
        while container.runs.snapshot(rid)["status"] == "running" and time.monotonic() < deadline:
            time.sleep(.1)
        assert container.runs.snapshot(rid)["status"] == "waiting_review"
        app.mount("/", StaticFiles(directory=frontend / "dist", html=True))
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=3))

        def serve():
            # Chrome cancels range reads on source changes. Use a selector in this
            # test thread to avoid Windows Proactor reset errors on socket close.
            with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                runner.run(server.serve(sockets=[sock]))

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        try:
            while not server.started and thread.is_alive():
                time.sleep(.05)
            assert server.started
            env = dict(os.environ, TEST_REVIEW_TOKEN=token)
            env.setdefault("NODE_PATH", str(ROOT / ".pytest_cache/p041-playwright/node_modules"))
            subprocess.run(["node", str(frontend / "scripts/review-output.cjs"), url, rid, *map(str, clips)],
                           env=env, cwd=tmp, check=True, timeout=360)
            history = container.runs.history.history(rid)
            reviews = [r for rev in history["revisions"] for r in rev["reviews"]]
            expected = ["edited", "rejected", "changes_requested", "edited", "approved"] if clips else [
                "edited", "rejected", "approved"]
            assert [r["outcome"] for r in reviews] == expected
            assert history["snapshot"]["status"] == "completed"
            assert reviews[0]["request"]["save_as_rule"]
            assert len(container.memory.list("procedural")) == 1
            assert len(history["videos"]) == len(clips)
            outputs = {v["filename"]: container.videos.get(v["id"]) for v in history["videos"]}
            for media in clips:
                result = outputs[media.name]
                assert result.video_sha256 == video_digest(media) and result.dataset is None
                assert result.model_info["version"] == video_digest(weights)
                assert result.validation["braking_onsets_s"]
                assert result.revision_ref["revision"] == reviews[-2]["revision"]
            if not clips:
                print("Verified review-only browser checks, persisted decisions and memory.")
                return
            withheld = outputs["00208.mp4"]
            assert withheld.summary.what_if is None and withheld.events
            assert all("Anchor box misses image centre" in e.simulation_note for e in withheld.events)
            case = outputs["00171.mp4"].summary.what_if
            assert case["replay_braking_s"] is not None and case["predicted_braking_s"] is not None
            print("00171 model", case["simulation"]["metrics"])
            if args.keep_outputs:
                dest = ROOT / "data/replay-examples" / rid
                dest.mkdir(parents=True, exist_ok=False)
                for result in outputs.values():
                    shutil.copyfile(container.videos.processed_path(result.id), dest / result.filename)
                    (dest / result.filename).with_suffix(".json").write_text(result.model_dump_json(), encoding="utf8")
                print("Kept private test outputs in", dest)
            print("Verified review outcomes, memory, source, model, revision and simulation.")
        finally:
            server.should_exit = True
            thread.join(10)
            set_container(None)
        assert not thread.is_alive()
        reopened = build_container(container.settings)
        try:
            restored = reopened.runs.history.history(rid)
            assert restored["revisions"] == history["revisions"]
            assert restored["video_manifest"] == history["video_manifest"]
            assert restored["snapshot"]["approval"] == history["snapshot"]["approval"]
            evidence = reviews[-2]["video_evidence"]
            assert evidence["video_id"] == outputs["00171.mp4"].id
            assert evidence["event"]["simulation"] == case
            for result in outputs.values():
                assert reopened.videos.get(result.id) == result
                assert video_digest(reopened.videos.processed_path(result.id)) == result.processing["output"]["sha256"]
                assert video_digest(reopened.videos.video_path(result.id)) == result.video_sha256
            print("Reopened all decisions, evidence, checks, source and processed videos after shutdown.")
        finally:
            reopened.close()


if __name__ == "__main__":
    main()
