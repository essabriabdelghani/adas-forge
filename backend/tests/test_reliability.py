"""Failures are injected at the external boundary. All graph routes and DB writes are real."""
import json
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.agents.contracts import Classifications, Drafts, validate_response
from app.config import Settings
from app.deps import build_container, set_container
from app.engineering import RunConflict
from app.graph.runtime import check_state, checked_update
from app.main import app
from app.reliability import Failure, classify
from tests.conftest import AEB, wait_status


def configured(tmp_path, **overrides):
    return Settings(llm_provider="mock", embedding_provider="hash", data_dir=str(tmp_path),
                    checkpoint_backend="sqlite", retry_backoff_s=0, _env_file=None, **overrides)


def approve(snap):
    return {"decision": "approve", "reviewer": "Reviewer-Private", "revision": snap["revision"],
            "gate_id": snap["evidence_ids"]["gate"]}


def test_state_validation_and_field_ownership():
    state = dict(run_id="run", title="test", source=AEB, next_node="parse", step=0, attempts_limit=3)
    check_state(state, "parse")
    with pytest.raises(Failure):
        check_state(state, "gate")
    with pytest.raises(Failure):
        checked_update(state, "parse", {"run_id": "overwritten"}, "check_model")
    with pytest.raises(ValidationError):
        check_state({**state, "step": "1"}, "parse")
    with pytest.raises(ValidationError):
        check_state({**state, "decision": {"decision": "approve", "review_id": "1"}}, "parse")
    with pytest.raises(Failure):
        check_state({**state, "unrelated": True}, "parse")
    assert state["run_id"] == "run" and state["step"] == 0


@pytest.mark.parametrize("response", [{}, {"requirements": []}, {"requirements": [{"text": "missing keys"}]},
                                      {"requirements": [{"id": "REQ-1234", "text": "The radar shall detect at 50 m.",
                                                         "block_ids": ["AEB"], "asil": "B", "verification": "test",
                                                         "rationale": "The ID exceeds the judge format."}]},
                                      {"requirements": "broken"}])
def test_proposal_contract_is_closed(response):
    with pytest.raises(Failure) as error:
        validate_response(response, Drafts, {"AEB"})
    assert error.value.category == "llm_output"


def test_malformed_classification_and_credentials(container):
    with pytest.raises(Failure):
        validate_response({"blocks": [{"id": "wrong", "kind": "sensor", "description": "invalid"}]},
                          Classifications, {"RAD"})
    with pytest.raises(Failure):
        container.runs.start(AEB + "\npassword=do-not-log")
    assert container.runs.history.list_runs() == []


def test_manual_memory_rejects_credentials_before_embedding(container, monkeypatch):
    set_container(container)
    try:
        monkeypatch.setattr(container.memory.embedder, "embed", lambda _: pytest.fail("Unexpected embedding call"))
        response = TestClient(app).post("/api/memory", json={"text": "password=do-not-log"})
        assert response.status_code == 422 and response.json()["detail"]["category"] == "invalid_input"
        assert "do-not-log" not in response.text
        assert not container.memory.list("procedural")
    finally:
        set_container(None)


@pytest.mark.parametrize("exc,category,retry", [(TimeoutError(), "timeout", True),
                                                (ConnectionError(), "llm_api", True),
                                                (RuntimeError(), "llm_api", False),
                                                (sqlite3.OperationalError(), "persistence", False)])
def test_failure_classification(exc, category, retry):
    f = classify(exc, "llm_api")
    assert (f.category, f.transient) == (category, retry)


def test_retry_backoff_and_execution_contract(container, monkeypatch):
    original = container.llm.complete_json
    calls = []
    container.settings.retry_backoff_s = 0.01

    def flaky(task, *args):
        calls.append(task)
        if len(calls) <= 2:
            raise TimeoutError("private timeout detail")
        return original(task, *args)

    monkeypatch.setattr(container.llm, "complete_json", flaky)
    rid = container.runs.start(AEB)
    snap = wait_status(container.runs, rid, "waiting_review", 30)
    journal = container.runs.history.history(rid)["executions"]
    assert "classify_blocks" not in calls
    assert [e["attempt"] for e in journal if e["status"] == "retry"] == [1, 2]
    assert [e["message"].split()[-2] for e in container.bus.get(rid) if e["type"] == "retry"] == ["0.01", "0.02"]
    assert "private timeout detail" not in json.dumps(journal)
    done = [e for e in journal if e["status"] == "succeeded"]
    assert [e["step"] for e in done] == list(range(1, snap["step"] + 1))
    assert all(e["run_id"] == rid and e["input_valid"] and e["output_valid"] and e["output"]
               and e["duration_ms"] >= 0 for e in done)
    assert [e["next_node"] for e in done] == [e["node"] for e in done[1:]] + ["human_review"]
    assert any(e["validation"] == "engineering" for e in done)
    assert journal[-1]["status"] == "waiting_review"
    assert all(len(e["data_refs"]["state_sha256"]) == 64 for e in done)


@pytest.mark.parametrize("code,retry", [(400, False), (401, False), (429, True), (503, True)])
def test_provider_http_status_is_safe_and_actionable(code, retry):
    exc = RuntimeError("untrusted provider response")
    exc.status_code = code
    failure = classify(exc, "llm_api")
    assert failure.transient is retry and failure.category == "llm_api"
    assert f"HTTP {code}" in str(failure) and "untrusted" not in str(failure)


def test_provider_fallback_is_bounded_and_traceable(tmp_path, monkeypatch):
    settings = configured(tmp_path, llm_model="primary", llm_fallback_model="fallback",
                          llm_max_attempts=2, llm_timeout_s=4, nexar_mode="off")
    settings.llm_provider = "litellm"
    calls = []

    def completion(**kwargs):
        calls.append((kwargs["model"], kwargs["num_retries"], kwargs["timeout"]))
        if len(calls) == 1:
            exc = RuntimeError("private rate limit details")
            exc.status_code = 429
            raise exc
        # Duplicate JSON keys must not silently overwrite a proposal.
        response = SimpleNamespace(content='{"requirements":[],"requirements":[]}')
        return SimpleNamespace(choices=[SimpleNamespace(message=response)])

    monkeypatch.setitem(sys.modules, "litellm", SimpleNamespace(completion=completion))
    c = build_container(settings)
    rid = c.runs.start(AEB)
    snap = wait_status(c.runs, rid, "failed")
    assert snap["error"]["category"] == "llm_output"
    assert calls == [("primary", 0, 4), ("fallback", 0, 4)]
    log = c.runs.history.history(rid)
    rows = [e for e in log["executions"] if e["node"] == "draft_requirements"]
    assert [e["data_refs"]["model_call"]["model"] for e in rows] == ["primary", "fallback"]
    assert [e["status"] for e in rows] == ["retry", "failed"]
    assert "HTTP 429" in rows[0]["error"]["message"]
    assert not log["revisions"] and "private rate" not in json.dumps(log)


def test_tool_timeout_discards_late_result(tmp_path, monkeypatch):
    c = build_container(configured(tmp_path, tool_timeout_s=0.25, nexar_mode="off"))
    release, returned = threading.Event(), threading.Event()

    def slow(*args, **kwargs):
        release.wait(15)
        returned.set()
        return []

    monkeypatch.setattr(c.memory, "search", slow)
    try:
        rid = c.runs.start(AEB)
        snap = wait_status(c.runs, rid, "failed")
        before = c.runs.history.history(rid)
        assert snap["error"]["category"] == "timeout"
        assert [e["status"] for e in before["executions"] if e["node"] == "retrieve_memory"] == ["failed"]
        assert not returned.is_set() and not before["revisions"]
    finally:
        release.set()
    assert returned.wait(3)
    assert c.runs.history.history(rid) == before


@pytest.mark.parametrize("budget", [1, 2])
def test_process_loss_does_not_reset_provider_budget(tmp_path, monkeypatch, budget):
    # Exit the disposable child mid-call. No cleanup handler can finish its node.
    worker = """
import os, sys, time
from app.deps import build_container
from tests.conftest import AEB
from tests.test_reliability import configured
c = build_container(configured(sys.argv[1], llm_max_attempts=int(sys.argv[2]), nexar_mode="off"))
c.llm.complete_json = lambda *args: os._exit(73)
c.runs.start(AEB)
time.sleep(30)
"""
    result = subprocess.run([sys.executable, "-c", worker, str(tmp_path), str(budget)],
                            cwd=Path(__file__).resolve().parents[1], timeout=60)
    assert result.returncode == 73
    c = build_container(configured(tmp_path, llm_max_attempts=5))
    rid = c.runs.history.list_runs()[0]["id"]
    with c.runs.history._connection() as db:
        db.execute("UPDATE workers SET expires=0 WHERE run_id=?", (rid,))
    calls = []

    def timeout(*args):
        calls.append(1)
        raise TimeoutError()

    monkeypatch.setattr(c.llm, "complete_json", timeout)
    c.runs.recover(rid)
    snap = wait_status(c.runs, rid, "failed", 30)
    assert snap["error"]["category"] == ("limit" if budget == 1 else "timeout")
    log = c.runs.history.history(rid)
    rows = [e for e in log["executions"] if e["node"] == "draft_requirements"]
    assert rows[0]["status"] == "interrupted"
    assert [e["attempt"] for e in rows] == list(range(1, budget + 1))
    assert len(calls) == budget - 1 and not log["revisions"] and not snap["trace"]


def test_inconsistent_checkpoint_or_pending_decision_cannot_resume(tmp_path, monkeypatch):
    c = build_container(configured(tmp_path))
    rid = c.runs.start(AEB)
    snap = wait_status(c.runs, rid, "waiting_review", 30)
    graph = c.runs.graph
    state = graph.get_state(c.runs._cfg(rid))
    # Valid types and a matching interrupt are insufficient if the state changed.
    changed = state._replace(values={**state.values, "feedback": "unrecorded change"})
    with monkeypatch.context() as patch:
        patch.setattr(graph, "get_state", lambda *_: changed)
        with pytest.raises(RunConflict):
            c.runs.review(rid, approve(snap))
    assert c.runs.snapshot(rid) == snap
    key = c.runs.history.claim(rid, approve(snap))
    with c.runs.history._connection() as db:
        db.execute("UPDATE workers SET expires=0 WHERE run_id=?", (rid,))
        db.execute("UPDATE reviews SET request='{}' WHERE id=?", (key,))
    before = c.runs.history.history(rid)
    with pytest.raises(RunConflict, match="inconsistent"):
        c.runs.recover(rid)
    assert c.runs.history.history(rid) == before
    assert before["status"] == "interrupted" and before["recoveries"] == 0


@pytest.mark.parametrize("problem,category,attempts", [
    ("timeout", "timeout", 3), ("invalid", "llm_output", 1), ("api", "llm_api", 1),
    ("tool", "tool", 1), ("secret", "invalid_input", 1), ("dataset", "dataset", 1),
])
def test_failed_stage_never_publishes_success(tmp_path, monkeypatch, problem, category, attempts):
    c = build_container(configured(tmp_path, nexar_mode="required" if problem == "dataset" else "off",
                                   llm_timeout_s=0.1 if problem == "timeout" else 5))
    def broken(*args):
        if problem == "timeout":
            time.sleep(0.5)
            return {}
        if problem == "invalid":
            return {"requirements": [{}]}
        if problem == "secret":
            return {"token": "password=private-message"}
        raise RuntimeError("private-message")

    if problem == "tool":
        monkeypatch.setattr(c.memory, "search", broken)
    else:
        monkeypatch.setattr(c.llm, "complete_json", broken)
    rid = c.runs.start(AEB)
    snap = wait_status(c.runs, rid, "failed", 30)
    assert snap["error"]["category"] == category
    history = c.runs.history.history(rid)
    assert not history["revisions"] and not snap["trace"] and not snap.get("approval")
    assert "private-message" not in json.dumps(history)
    assert len([e for e in history["executions"] if e["error"] and e["node"] != "workflow"]) == attempts
    assert "private-message" not in repr(c.runs.graph.get_state(c.runs._cfg(rid)))
    with pytest.raises(RunConflict):
        c.runs.recover(rid)


def test_execution_limit_precedes_new_work(tmp_path):
    c = build_container(configured(tmp_path, max_graph_steps=2))
    rid = c.runs.start(AEB)
    snap = wait_status(c.runs, rid, "failed")
    assert snap["error"]["category"] == "limit"
    assert not c.runs.history.history(rid)["revisions"]


@pytest.mark.parametrize("lose_writes", [True, False])
def test_recover_sqlite_failure_without_redrafting(tmp_path, monkeypatch, lose_writes):
    s = configured(tmp_path)
    first = build_container(s)
    saver = first.runs.graph.checkpointer
    original, writes_before = saver.put, saver.put_writes
    calls = []
    writer = first.llm.complete_json

    def counted(task, *args):
        calls.append(task)
        return writer(task, *args)

    def fail_checkpoint(config, checkpoint, metadata, new_versions):
        values = checkpoint.get("channel_values", {})
        if values.get("revision") == 1 and values.get("next_node") == "validate":
            raise sqlite3.OperationalError("injected checkpoint failure")
        return original(config, checkpoint, metadata, new_versions)

    def fail_writes(config, writes, *args, **kwargs):
        if any(k == "revision" and v == 1 for k, v in writes):
            raise sqlite3.OperationalError("injected write failure")
        return writes_before(config, writes, *args, **kwargs)

    monkeypatch.setattr(first.llm, "complete_json", counted)
    monkeypatch.setattr(saver, "put", fail_checkpoint)
    if lose_writes:
        monkeypatch.setattr(saver, "put_writes", fail_writes)
    rid = first.runs.start(AEB)
    wait_status(first.runs, rid, "interrupted", 30)
    before = first.runs.history.history(rid)["revisions"][0]
    second = build_container(s)
    monkeypatch.setattr(second.llm, "complete_json", counted)
    second.runs.recover(rid)
    with pytest.raises(RunConflict):
        first.runs.recover(rid)
    snap = wait_status(second.runs, rid, "waiting_review", 30)
    log = second.runs.history.history(rid)
    assert len(calls) == len(log["revisions"]) == 2
    assert log["revisions"][0]["requirements"] == before["requirements"]
    assert snap["recoveries"] == 1 and not snap.get("approval")
    statuses = [e["status"] for e in log["executions"]]
    assert "recovered" in statuses and "interrupted" in statuses
    assert statuses[-1] == "recovered" and log["executions"][-1]["revision"] == snap["revision"]
    if lose_writes:
        assert any(e["status"] == "reused" and e["revision"] == 1 for e in log["executions"])
    second.runs.review(rid, approve(snap))
    wait_status(second.runs, rid, "completed", 30)
    assert "Reviewer-Private" not in repr(second.runs.graph.get_state(second.runs._cfg(rid)).values)


def test_expired_worker_reclaims_pending_review_only_once(tmp_path):
    s = configured(tmp_path)
    c = build_container(s)
    rid = c.runs.start(AEB)
    snap = wait_status(c.runs, rid, "waiting_review", 30)
    # Crash after claiming the decision, before scheduling the worker.
    c.runs.history.claim(rid, approve(snap))
    with pytest.raises(RunConflict):
        c.runs.recover(rid)
    with c.runs.history._connection() as db:
        db.execute("UPDATE workers SET expires=0 WHERE run_id=?", (rid,))
    b = build_container(s)
    set_container(b)
    try:
        client = TestClient(app)
        url = f"/api/runs/{rid}"
        before = b.runs.history.history(rid)
        journal = client.get(url + "/executions").json()
        assert journal["status"] == "interrupted" and journal["recovery_blocker"] is None
        assert journal["durable"] and all("output" not in e for e in journal["executions"])
        assert client.get(url + "/history").json() == before
        assert b.runs.history.history(rid) == before
        assert client.post(url + "/recover").status_code == 200
        done = wait_status(b.runs, rid, "completed", 30)
        assert client.post(url + "/recover").status_code == 409
        assert done["approval"]["revision"] == snap["revision"]
        reviews = b.runs.history.history(rid)["revisions"][-1]["reviews"]
        assert len(reviews) == 1 and reviews[0]["outcome"] == "approved"
    finally:
        set_container(None)


@pytest.mark.parametrize("backend,recoveries,reason", [
    ("memory", 0, "in-memory"), ("sqlite", 1, "recovery limit"),
])
def test_restart_cannot_change_recovery_eligibility(tmp_path, monkeypatch, backend, recoveries, reason):
    first = build_container(configured(tmp_path).model_copy(update={"checkpoint_backend": backend}))
    # Stop after the run is persisted, then start another server against the same history.
    monkeypatch.setattr(first.runs, "_launch", lambda *args, **kwargs: None)
    rid = first.runs.start(AEB)
    with first.runs.history._connection() as db:
        db.execute("UPDATE workers SET expires=0, recoveries=? WHERE run_id=?", (recoveries, rid))
    second = build_container(configured(tmp_path, max_recoveries=1))
    set_container(second)
    try:
        client = TestClient(app)
        url = f"/api/runs/{rid}"
        journal = client.get(url + "/executions").json()
        assert journal["status"] == "interrupted" and journal["durable"] == (backend == "sqlite")
        assert reason in journal["recovery_blocker"]
        response = client.post(url + "/recover")
        assert response.status_code == 409 and response.json()["detail"] == journal["recovery_blocker"]
        assert client.get(url + "/executions").json() == journal
    finally:
        set_container(None)


def test_publication_and_workflow_record_roll_back_together(tmp_path, monkeypatch):
    c = build_container(configured(tmp_path))
    monkeypatch.setattr(c.runs, "_launch", lambda *args, **kwargs: None)
    rid = c.runs.start(AEB)
    history = c.runs.history
    before = history.history(rid)
    with history._connection() as db:
        db.execute("""CREATE TRIGGER stop_journal BEFORE INSERT ON executions
                      BEGIN SELECT RAISE(ABORT, 'journal unavailable'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        history.suspend(rid, Failure("checkpoint", True).info())
    assert history.history(rid) == before
    with pytest.raises(sqlite3.IntegrityError):
        history.finish(rid, {**before["snapshot"], "status": "failed", "error": Failure("graph").info()}, None)
    assert history.history(rid) == before
