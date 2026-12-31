import pytest

from app.domain.models import Requirement
from app.examples import EXAMPLES
from app.export.trace import to_requirement_diagram
from app.graph.gate import approval_blockers
from app.judge.adversary import critical_gaps, risk_map, worst_cases
from app.judge.mermaid_parser import parse_mermaid
from app.judge.param_extractor import extract_worst_case
from app.judge.verification import verify

MODEL, _ = parse_mermaid(next(e["source"] for e in EXAMPLES if e["id"] == "aeb-fusion"))


def req(i, text, blocks, asil="C"):
    return Requirement(id=f"REQ-{i:03d}", text=text, block_ids=blocks, asil=asil)


def good_set(ttc="2.4"):
    return [
        req(1, "The Front Radar shall detect objects up to 150 m with an end-to-end latency of at most 100 ms.", ["RAD"]),
        req(2, "The Sensor Fusion shall output the object list within 20 ms after the radar message.", ["FUS"]),
        req(3, f"The AEB Controller shall request braking when the time-to-collision is below {ttc} s.", ["AEB"]).model_copy(
            update={"verification": "simulation"}),
        req(4, "The Brake Actuator shall begin braking within 150 ms and achieve a deceleration of at least 8 m/s² within 350 ms after receiving a braking request.", ["BRK"]),
        req(5, "The Driver Warning shall warn the driver at least 0.8 s before braking.", ["HMI"]),
    ]


def test_extractor_takes_worst_case():
    ex = extract_worst_case(good_set() + [req(6, "The Brake Actuator shall begin braking within 200 ms and achieve a deceleration of at least 5 m/s² within 400 ms after receiving a braking request.", ["BRK"])], MODEL)
    assert ex.params["ttc_threshold_s"] == 2.4
    assert ex.params["brake_decel_mps2"] == 5          # le plus faible autorisé
    assert ex.params["actuation_delay_s"] == 0.2       # le plus long autorisé
    assert abs(ex.params["sensor_latency_s"] - 0.12) < 1e-9  # capteur 100 ms + fusion 20 ms
    assert ex.sources["ttc_threshold_s"] == ["REQ-003"] and not ex.assumed


def test_missing_values_are_flagged_as_assumed():
    ex = extract_worst_case([req(1, "The Front Radar shall be reliable.", ["RAD"])], MODEL)
    assert set(ex.assumed) == {"ttc_threshold_s", "brake_decel_mps2", "actuation_delay_s", "sensor_latency_s"}


def test_verification_catches_a_threshold_that_looks_fine_on_paper():
    rep = verify(good_set("0.3"), MODEL)  # seuil de 0,3 s : beaucoup trop tardif
    assert not rep.all_passed and rep.suggested_ttc_s and rep.suggested_ttc_s > 0.3
    status = {v.req_id: v.status for v in rep.verdicts}
    # A timely brake request and a collision can coexist.
    assert status["REQ-003"] == "verified" and status["REQ-005"] == "not_simulable"
    assert all(l["req_id"] != "REQ-005" for l in rep.links)


def test_actual_trigger_measurements_and_untested_inputs():
    reqs = good_set()
    rep = verify(reqs, MODEL)
    assert rep.all_passed and len(rep.links) == 4
    assert all(t["req_id"] == "REQ-003" and t["observed_s"] is not None for t in rep.links)
    assert rep.verdicts[0].status == "not_simulable"  # radar latency is an input
    reqs[2].text += " It shall also flash a warning."
    assert not verify(reqs, MODEL).links


def test_timing_evidence_only_applies_to_the_modeled_aeb_controller():
    reqs = good_set()
    reqs[2].block_ids = ["FUS"]
    reqs[2].text = reqs[2].text.replace("AEB Controller", "Sensor Fusion")
    assert not verify(reqs, MODEL).links


def test_partially_observable_timing_is_neither_untested_nor_verified():
    reqs = good_set("3.5")  # 80 km/h case already starts below the threshold
    rep = verify(reqs, MODEL)
    assert rep.all_passed and len(rep.links) == 3 and all(t["passed"] for t in rep.links)
    assert rep.verdicts[2].status == "incomplete"
    assert approval_blockers([], rep.model_dump(), "aeb")
    assert "- verifies ->" not in to_requirement_diagram(MODEL, reqs, rep)


def test_trace_cannot_apply_old_verdicts_to_a_new_version():
    reqs = good_set()
    rep = verify(reqs, MODEL)
    reqs[2].version += 1
    assert "- verifies ->" not in to_requirement_diagram(MODEL, reqs, rep)


def test_conflicting_thresholds_have_distinct_measured_verdicts():
    reqs = good_set("1.7")
    reqs.append(good_set("2.4")[2].model_copy(update={"id": "REQ-006"}))
    rep = verify(reqs, MODEL)
    assert rep.all_passed and rep.verdicts[2].status == "failed"
    assert rep.verdicts[-1].status == "verified"
    assert all(not t["passed"] for t in rep.links if t["req_id"] == "REQ-003")


def test_verification_passes_a_safe_set_and_follows_the_suggestion():
    assert verify(good_set("2.4"), MODEL).all_passed
    bad = verify(good_set("0.3"), MODEL)
    assert verify(good_set(str(bad.suggested_ttc_s)), MODEL).all_passed  # la suggestion est bien suffisante


def test_nearly_matched_speeds_keep_critical_gap_search_inside_ttc_window():
    lead = 20 - 1e-8
    gap = critical_gaps({}, obstacle_kph=lead)[0]
    assert gap["ego_kph"] == 20
    assert 0 < gap["min_safe_gap_m"] < (20 - lead) / 3.6 * 1.6


def test_adversary_finds_failures_and_a_monotonic_boundary():
    weak = {"ttc_threshold_s": 0.5, "sensor_latency_s": 0.2, "actuation_delay_s": 0.3, "brake_decel_mps2": 5.0}
    assert worst_cases(weak) and worst_cases(weak)[0].impact_speed_kph > 0
    assert all(g["min_safe_gap_m"] is None for g in critical_gaps(weak))
    m = risk_map(weak)
    # The entire 0.5 s TTC budget is consumed by delay. The old 20 s cut-off
    # incorrectly reported distant targets as passes before contact occurred.
    assert len(m.cells) == 12 * 15 and all(c.collided for c in m.cells)
    assert all(c.impact_kph == pytest.approx(c.ego_kph) for c in m.cells)
    nominal = risk_map({"ttc_threshold_s": 1.6})
    assert any(c.collided for c in nominal.cells) and any(not c.collided for c in nominal.cells)
    gaps = [g["min_safe_gap_m"] for g in nominal.critical_gaps if g["min_safe_gap_m"] is not None]
    assert len(gaps) > 1 and gaps == sorted(gaps)
