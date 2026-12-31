"""Check a disposable Actions Compose stack through its published frontend proxy."""
import hashlib
import json
import os
import re
import subprocess
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


API = f"http://127.0.0.1:{int(os.getenv('ADAS_FRONTEND_PORT', '8081'))}/api/"
# Four seconds of moving texture, encoded inside the container that will decode it.
CLIP = """
import sys, av, numpy as np
noise = np.random.default_rng(0).integers(0, 255, (360, 900, 3), np.uint8)
with av.open('/tmp/clip.mp4', 'w') as out:
    stream = out.add_stream('libx264', rate=25)
    stream.width, stream.height, stream.pix_fmt = 640, 360, 'yuv420p'
    for i in range(100):
        out.mux(stream.encode(av.VideoFrame.from_ndarray(noise[:, i:i + 640].copy(), format='bgr24')))
    out.mux(stream.encode(None))
sys.stdout.buffer.write(open('/tmp/clip.mp4', 'rb').read())
"""


def request(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(API + path, data, {"Content-Type": "application/json"})
    with urlopen(req, timeout=5) as response:
        return json.load(response)


def upload(clip):
    mark = uuid.uuid4().hex
    body = (f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="clip.mp4"\r\n'
            "Content-Type: video/mp4\r\n\r\n").encode() + clip + f"\r\n--{mark}--\r\n".encode()
    with urlopen(Request(API + "video", body, {"Content-Type": f"multipart/form-data; boundary={mark}"}), timeout=30) as r:
        return json.load(r)["video_id"]


def finished(path):
    deadline = time.monotonic() + 180
    while True:
        state = request(path)
        if state["status"] not in ("queued", "running"):
            if state["status"] != "done":
                raise RuntimeError(f"Video job {state['status']}: {state['error']}")
            return state
        if time.monotonic() >= deadline:
            raise RuntimeError("Video job did not finish")
        time.sleep(1)


def check_video(clip):
    """The image must analyze and render video without any extra setup, as an unprivileged user."""
    vid = upload(clip)
    if not re.fullmatch(r"[a-f0-9]{32}", vid):
        raise RuntimeError("Unexpected video ID")
    result = finished(f"video/{vid}")
    if len(result["frames"]) < 10 or not result["model_info"]["version"]:
        raise RuntimeError("Incomplete video analysis")
    request(f"video/{vid}/aeb", {"contact_s": 3})
    applied = finished(f"video/{vid}/aeb")["result"]
    for path, expected in ((f"video/{vid}/processed", result["processing"]["output"]["sha256"]),
                           (f"video/{vid}/aeb/file", applied["output"]["sha256"])):
        with urlopen(API + path, timeout=30) as response:
            if hashlib.sha256(response.read()).hexdigest() != expected:
                raise RuntimeError(f"Downloaded bytes differ from the record: {path}")
    return result["model_info"]["version"]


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
    if not re.fullmatch(r"[a-f0-9]{32}", rid):
        raise RuntimeError("Unexpected run ID")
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
    backend = ["docker", "compose", "exec", "-T", "backend", "python", "-c"]
    if subprocess.check_output([*backend, "import os; print(os.getuid())"], timeout=60).strip() in (b"", b"0"):
        raise RuntimeError("The backend runs as root")
    print("Analyzed and rendered a synthetic clip with model", check_video(subprocess.check_output([*backend, CLIP], timeout=120)))
    print("Verified persistence of a pending review and its evidence through the frontend proxy.")


if __name__ == "__main__":
    main()
