from app.domain.models import Requirement
from app.export.sysml import ident, to_sysml_v2
from app.export.trace import to_requirement_diagram
from app.judge.verification import verify
from tests.test_verification import MODEL, good_set


def test_ident_is_a_valid_name():
    assert ident("Front Radar") == "FrontRadar" and ident("AEB Controller", upper_first=False) == "aebController"
    assert ident("3D Lidar") == "_3DLidar"


def test_sysml_export_contains_structure_requirements_and_satisfy():
    txt = to_sysml_v2(MODEL, good_set())
    assert txt.startswith("package ") and "part def FrontRadar;" in txt and "requirement def <'REQ-003'> REQ_003" in txt
    assert "connect frontRadar to sensorFusion;" in txt and "satisfy req_003 by aebController;" in txt
    assert txt.count("{") == txt.count("}")


def test_sysml_doc_text_cannot_break_out_of_comment():
    r = Requirement(id="REQ-001", text="The radar shall work */ package Evil {", block_ids=["RAD"])
    assert "*/ package" not in to_sysml_v2(MODEL, [r])


def test_both_exports_distinguish_unverified_and_stale_requirements():
    reqs = good_set()
    report = verify(reqs, MODEL)
    for export in (to_requirement_diagram, to_sysml_v2):
        txt = export(MODEL, reqs, report)
        assert "REQ_001 individual evidence - untested" in txt
        assert "REQ_003 individual evidence - model test verified" in txt
    reqs[2].version += 1
    for export in (to_requirement_diagram, to_sysml_v2):
        assert "REQ_003 individual evidence - no matching verdict" in export(MODEL, reqs, report)


def test_requirement_diagram_has_satisfies_and_verifies():
    reqs = good_set()
    txt = to_requirement_diagram(MODEL, reqs, verify(reqs, MODEL))
    assert txt.startswith("requirementDiagram") and "- satisfies ->" in txt and "- verifies ->" in txt
