from app.domain.models import Requirement
from app.examples import EXAMPLES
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
        req(3, f"The AEB Controller shall request braking when the time-to-collision is below {ttc} s.", ["AEB"]),
        req(4, "The Brake Actuator shall achieve a deceleration of at least 8 m/s² within 150 ms of a request.", ["BRK"]),
        req(5, "The Driver Warning shall warn the driver at least 0.8 s before braking.", ["HMI"]),
    ]


def test_extractor_takes_worst_case():
    ex = extract_worst_case(good_set() + [req(6, "The Brake Actuator shall achieve a deceleration of at least 5 m/s² within 200 ms.", ["BRK"])], MODEL)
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
    assert status["REQ-003"] == "failed" and status["REQ-005"] == "not_simulable"
    assert all(l["req_id"] != "REQ-005" for l in rep.links)


def test_verification_passes_a_safe_set_and_follows_the_suggestion():
    assert verify(good_set("2.4"), MODEL).all_passed
    bad = verify(good_set("0.3"), MODEL)
    assert verify(good_set(str(bad.suggested_ttc_s)), MODEL).all_passed  # la suggestion est bien suffisante


def test_adversary_finds_failures_and_a_monotonic_boundary():
    weak = {"ttc_threshold_s": 0.5, "sensor_latency_s": 0.2, "actuation_delay_s": 0.3, "brake_decel_mps2": 5.0}
    assert worst_cases(weak) and worst_cases(weak)[0].impact_speed_kph > 0
    gaps = [g["min_safe_gap_m"] for g in critical_gaps(weak) if g["min_safe_gap_m"]]
    assert gaps == sorted(gaps)  # plus on roule vite, plus il faut de distance
    m = risk_map(weak)
    assert len(m.cells) == 12 * 15 and any(c.collided for c in m.cells) and any(not c.collided for c in m.cells)
