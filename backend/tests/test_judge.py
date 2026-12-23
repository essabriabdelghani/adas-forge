from app.domain.models import BlockKind, Requirement, Scenario
from app.examples import EXAMPLES
from app.judge.aeb_sim import run_suite, simulate
from app.judge.mermaid_parser import parse_mermaid
from app.judge.model_checker import check_model
from app.judge.requirements_validator import errors, validate_requirements


def src(i):
    return next(e["source"] for e in EXAMPLES if e["id"] == i)


def test_parser_reads_nodes_edges_and_kinds():
    m, issues = parse_mermaid(src("aeb-fusion"))
    assert not issues and len(m.blocks) == 7 and len(m.links) == 6
    assert m.block("BRK").kind == BlockKind.actuator
    assert any(l.label == "brake request" for l in m.links)


def test_parser_chains_groups_and_text_edges():
    m, issues = parse_mermaid("flowchart TD\n A[Radar] & B[Camera] -- fused --> C[AEB Controller] --> D[Brake]")
    assert not issues and len(m.links) == 3
    assert m.block("D").kind == BlockKind.actuator


def test_parser_rejects_non_flowchart():
    _, issues = parse_mermaid("sequenceDiagram\n A->>B: hi")
    assert issues and issues[0].code == "P001"


def test_model_checker_good_and_broken():
    good, _ = parse_mermaid(src("aeb-fusion"))
    assert not [i for i in check_model(good) if i.severity == "error"]
    bad, _ = parse_mermaid(src("broken"))
    codes = {i.code for i in check_model(bad)}
    assert {"M005", "M007"} <= codes


def test_requirements_validator():
    m, _ = parse_mermaid(src("aeb-fusion"))
    r = Requirement(id="REQ-1", text="The brake works fast", block_ids=["NOPE"])
    codes = {i.code for i in validate_requirements([r], m)}
    assert {"R001", "R003", "R004", "R008", "R009"} <= codes
    assert errors(validate_requirements([], m))


def test_aeb_sim_physics():
    slow = simulate(Scenario(ego_speed_kph=30, obstacle_distance_m=40))
    assert slow.passed and slow.brake_start_s is not None
    no_brake = simulate(Scenario(ego_speed_kph=50, obstacle_distance_m=20, ttc_threshold_s=0.3, brake_decel_mps2=1))
    assert no_brake.collided and no_brake.impact_speed_kph > 0
    results = {r.scenario.id: r.passed for r in run_suite()}
    assert results["ccrs-30"] and not results["ccrs-80"]  # le scénario rapide révèle une limite du système
