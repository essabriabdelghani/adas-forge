"""Counterexamples observed in the engineering audit. No recorded result is modified."""
from copy import deepcopy

import pytest

from app.domain.models import Requirement
from app.examples import EXAMPLES
from app.graph.gate import approval_blockers
from app.judge.mermaid_parser import parse_mermaid
from app.judge.param_extractor import extract_worst_case
from app.judge.requirements_validator import errors, validate_requirements
from app.judge.verification import verify
from app.llm.mock import mock_response

MODEL, _ = parse_mermaid(next(e["source"] for e in EXAMPLES if e["id"] == "aeb-fusion"))


def draft():
    rows = mock_response("draft_requirements", {"blocks": MODEL.model_dump(mode="json")["blocks"],
                                              "feedback": "SUGGESTED_TTC_S=1.8"})["requirements"]
    return [Requirement(**r) for r in rows]


@pytest.mark.parametrize("index,old,new", [
    (5, "m/s²", "m/s"), (5, "m/s²", "m/s³"), (5, "at least", "at most"),
    (5, "8 m/s²", "-8 m/s²"), (5, "350 ms", "140 ms"),
    (3, "shall request", "shall not request"), (3, "below", "above"),
    (3, "1.8 s", "1.8 km"), (3, "1.8 s", "1.8 s or above 3 s"),
    (0, " with an end-to-end latency of at most 100 ms", ""),
    (0, "80 m", "80 ms"), (0, "100 ms", "100 MS"),
    (1, "20 Hz", "0 Hz"), (4, "at least", "at most"),
])
def test_bad_physics_cannot_get_a_passing_gate(index, old, new):
    reqs = draft()
    assert old in reqs[index].text
    reqs[index].text = reqs[index].text.replace(old, new)
    issues = errors(validate_requirements(reqs, MODEL))
    assert any(reqs[index].id in i.ref_ids for i in issues)
    assert approval_blockers([i.model_dump() for i in issues], None, "aeb")


@pytest.mark.parametrize("index,code", [(4, "R020"), (1, "R021")])
def test_removing_a_timing_obligation_cannot_bypass_checks(index, code):
    reqs = draft()
    removed = reqs.pop(index)
    assert code in {i.code for i in errors(validate_requirements(reqs, MODEL))}
    removed.text = "The system shall operate every 10 ms."
    assert {"R010", code} <= {i.code for i in errors(validate_requirements([*reqs, removed], MODEL))}


def test_unrecognized_negative_predicate_cannot_hide_beside_a_valid_trigger():
    reqs = draft()
    extra = deepcopy(reqs[3])
    extra.id = "REQ-007"
    extra.text = "The AEB Controller shall not request braking within 2 s."
    assert "R010" in {i.code for i in errors(validate_requirements([*reqs, extra], MODEL))}


def test_attainment_deadline_alone_never_supplies_onset():
    reqs = draft()
    reqs[5].text = ("The Brake Actuator shall achieve a deceleration of at least 8 m/s² "
                    "within 150 ms after receiving a braking request.")
    assert "actuation_delay_s" in extract_worst_case(reqs, MODEL).assumed
    assert errors(validate_requirements(reqs, MODEL))


def test_conflicting_inputs_are_identified_before_simulation():
    reqs = draft()
    duplicate = deepcopy(reqs[3])
    duplicate.id = "REQ-007"
    duplicate.text = duplicate.text.replace("1.8 s", "1900 ms")
    assert "R012" in {i.code for i in validate_requirements([*reqs, duplicate], MODEL)}
    duplicate.text = duplicate.text.replace("1900 ms", "1800 ms")
    assert not errors(validate_requirements([*reqs, duplicate], MODEL))


def test_revision_checks_observe_onset_attainment_and_warning():
    reqs = draft()
    assert not errors(validate_requirements(reqs, MODEL))
    report = verify(reqs, MODEL)
    assert not approval_blockers([], report.model_dump(), "aeb")
    assert [v.status for v in report.verdicts] == ["not_simulable"] * 3 + ["verified"] * 3
    assert len(report.links) == 12
    for case in report.outcomes:
        assert case.scenario.sensor_range_m == 80
        assert case.metrics.brake_response_s == pytest.approx(.15)
        assert case.decel_attained_s - case.metrics.emergency_request_s == pytest.approx(.35)
        assert case.metrics.emergency_request_s - case.metrics.warning_s >= .8
    for row in report.links:
        if row["test"] == "aeb.actuator/v1":
            assert row["observed_s"] == pytest.approx(.35)
            assert row["observed_onset_s"] == pytest.approx(.15)
            assert row["peak_mps2"] == pytest.approx(8)


@pytest.mark.parametrize("index,old,new", [(3, "1.8 s", "2.4 s"), (5, "350 ms", "150 ms")])
def test_scenario_success_does_not_approve_failed_individual_test(index, old, new):
    reqs = draft()
    reqs[index].text = reqs[index].text.replace(old, new)
    report = verify(reqs, MODEL)
    assert report.all_passed
    assert report.verdicts[4 if index == 3 else 5].status == "failed"
    assert approval_blockers([], report.model_dump(), "aeb")


def test_limiting_sensor_range_reaches_solver_and_changes_results():
    reqs = draft()
    reqs[0].text = reqs[0].text.replace("80 m", "10 m")
    report = verify(reqs, MODEL)
    assert report.params["sensor_range_m"] == 10
    assert all(o.scenario.sensor_range_m == 10 for o in report.outcomes)
    assert not report.all_passed and approval_blockers([], report.model_dump(), "aeb")


# At 400 ms the suite still passes, but no margin is left for fused data one interval old.
@pytest.mark.parametrize("deadline,rise,safe,approvable", [
    ("350 ms", .2, True, True), ("400 ms", .25, True, False), ("1 s", .85, False, False)])
def test_loose_deceleration_deadline_is_simulated_at_its_slowest(deadline, rise, safe, approvable):
    reqs = draft()
    reqs[5].text = reqs[5].text.replace("350 ms", deadline)
    report = verify(reqs, MODEL)
    assert report.params["pressure_rise_s"] == pytest.approx(rise)
    assert report.sources["pressure_rise_s"] == ["REQ-006"]
    assert all(o.scenario.pressure_rise_s == pytest.approx(rise) for o in report.outcomes)
    assert report.all_passed is safe
    assert bool(approval_blockers([], report.model_dump(), "aeb")) is not approvable


def test_strict_deadline_cannot_make_the_modeled_brake_faster():
    reqs = draft()
    reqs[5].text = reqs[5].text.replace("350 ms", "349 ms")
    report = verify(reqs, MODEL)
    assert report.params["pressure_rise_s"] == .2
    assert report.verdicts[5].status == "failed"


def test_threshold_suggestion_never_breaks_another_requirement():
    reqs = draft()
    reqs[3].text = reqs[3].text.replace("1.8 s", "1.6 s")
    report = verify(reqs, MODEL)
    assert report.suggested_ttc_s == 1.8
    reqs[3].text = reqs[3].text.replace("1.6 s", "1.8 s")
    assert not approval_blockers([], verify(reqs, MODEL).model_dump(), "aeb")
    # With 5 m/s² only a threshold near 2.6 s avoids contact, which starts too late to warn the driver.
    reqs[1].text = reqs[1].text.replace("20 Hz", "100 Hz")
    reqs[5].text = reqs[5].text.replace("8 m/s²", "5 m/s²")
    report = verify(reqs, MODEL)
    assert not report.all_passed and report.suggested_ttc_s is None
    assert "avoids these collisions but REQ-005" in report.suggestion


@pytest.mark.parametrize("rate,status", [("20 Hz", "not_simulable"), ("10 Hz", "failed"), ("1 Hz", "failed")])
def test_slow_fusion_rate_blocks_approval_without_claiming_a_pass(rate, status):
    reqs = draft()
    reqs[1].text = reqs[1].text.replace("20 Hz", rate)
    report = verify(reqs, MODEL)
    assert report.all_passed and report.params["sensor_latency_s"] == .1
    assert report.verdicts[1].status == status
    assert len(report.links) == 12
    assert bool(approval_blockers([], report.model_dump(), "aeb")) is (status == "failed")


def test_zero_latency_and_implausible_warning_are_reported():
    reqs = draft()
    reqs[0].text = reqs[0].text.replace("100 ms", "0 ms")
    reqs[1].text = "The Sensor Fusion shall output the object list within 0 ms after the radar message."
    reqs[4].text = reqs[4].text.replace("0.8 s", "0.8 ms")
    issues = validate_requirements(reqs, MODEL)
    assert {i.code for i in errors(issues)} == {"R014", "R015"}
    assert [i.ref_ids for i in issues if i.code == "R022"] == [["REQ-005"]]
