import time

import pytest

from app.config import Settings
from app.deps import build_container
from app.examples import EXAMPLES

AEB = next(e["source"] for e in EXAMPLES if e["id"] == "aeb-fusion")


@pytest.fixture()
def container(tmp_path):
    s = Settings(llm_provider="mock", data_dir=str(tmp_path), checkpoint_backend="memory", _env_file=None)
    return build_container(s)


def wait_status(runs, run_id, status, timeout=40):  # upper bound for slow CI hosts, returns as soon as the status is reached
    end = time.time() + timeout
    while time.time() < end:
        if runs.runs[run_id]["status"] == status:
            return runs.snapshot(run_id)
        time.sleep(0.05)
    raise AssertionError(f"timeout: {runs.runs[run_id]['status']} != {status}")
