"""Check a disposable Actions Compose stack through its published frontend proxy."""
import json
import os
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def request(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request("http://127.0.0.1:8081/api/" + path, data, {"Content-Type": "application/json"})
    with urlopen(req, timeout=5) as response:
        return json.load(response)


def wait_ready():
    deadline = time.monotonic() + 120
    while True:
        try:
            request("ready")
            return
        except HTTPError as exc:
            if exc.code not in (502, 503, 504) or time.monotonic() >= deadline:
                raise
        except (URLError, ConnectionError, TimeoutError):
            if time.monotonic() >= deadline:
                raise
        time.sleep(1)


def check_persistence(restart):
    wait_ready()
    example = next(e for e in request("examples") if e["id"] == "aeb-fusion")
    rid = request("runs", {"source": example["source"], "title": "Persistence check", "policy": "always"})["run_id"]
    path = f"runs/{rid}"
    deadline = time.monotonic() + 120
    before = request(path)
    while before["status"] == "running" and time.monotonic() < deadline:
        time.sleep(1)
        before = request(path)
    if (before["status"] != "waiting_review" or before["revision"] < 1 or before.get("approval")
            or not before["pending_review"]["gate_id"] or not before["verification"]["outcomes"]):
        raise RuntimeError(f"Expected a review with verification evidence, got {before['status']}")
    restart()
    wait_ready()
    after = request(path)
    if before != after:
        raise RuntimeError("Review snapshot changed on restart")


def main():
    run = os.environ.get("GITHUB_RUN_ID", "")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "")
    if (os.getenv("GITHUB_ACTIONS") != "true" or not run.isdecimal() or not attempt.isdecimal()
            or os.getenv("COMPOSE_PROJECT_NAME") != f"adas-ci-{run}-{attempt}"):
        raise SystemExit("This check restarts only the disposable Actions stack.")
    check_persistence(lambda: subprocess.run(["docker", "compose", "restart", "backend"], check=True, timeout=120))
    print("Verified persistence of a pending review and its evidence through the frontend proxy.")


if __name__ == "__main__":
    main()
