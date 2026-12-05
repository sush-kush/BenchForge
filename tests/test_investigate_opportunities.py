import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.investigate_opportunities import inspect_opportunities
from pipeline.investigate_opportunities import render_markdown


def test_opportunities_are_evidence_backed_and_human_reviewed():
    report = inspect_opportunities()

    assert report["automated_novelty_verification"] is False
    assert report["existing_human_candidate"] == "declarative-parameter-constraints"
    assert report["counts"] == {
        "credible_for_human_review": 4,
        "keep": 0,
        "revise": 4,
        "rejected": 5,
    }
    assert report["candidate_counts"] == {"keep": 1, "revise": 4, "reject": 0}
    assert len(report["candidates"]) == 5
    assert [item["ranking"]["rank"] for item in report["candidates"]] == [1, 2, 3, 4, 5]
    assert all(item["human_review_required"] for item in report["candidates"])
    assert all(not item["automated_novelty_verified"] for item in report["candidates"])
    assert all(not item["evidence_validation_missing"] for item in report["candidates"])
    assert all(len(item["acceptance_criteria"]) >= 5 for item in report["candidates"])

    constraints = report["candidates"][0]
    assert constraints["id"] == "declarative-parameter-constraints"
    assert constraints["api_semantics"]["MutuallyExclusive"] == (
        "At most one named parameter is supplied."
    )
    assert "explicit false" in constraints["parameter_presence_semantics"].lower()
    assert constraints["harbor_suitable"] is True
    assert len(constraints["test_matrix"]) >= 5
    assert constraints["go_no_go"].startswith("GO")
    assert constraints["implementation_readiness"] == "READY FOR IMPLEMENTATION"
    assert constraints["public_api"]["constructors"].startswith("MutuallyExclusive")
    assert len(constraints["complete_acceptance_matrix"]) >= 10
    assert len(constraints["source_files_to_modify"]) == 3
    assert constraints["unresolved_blockers"] == []
    assert len(constraints["approved_decisions"]) == 4
    assert "exact Parameter object" in constraints["custom_command_safety"]["binding_rule"]
    assert "RuntimeError" in constraints["custom_command_safety"]["execution_recheck"]
    assert len(constraints["custom_command_acceptance"]) >= 7
    assert "DEFAULT_MAP" in constraints["default_map_decision"]
    assert "source alone" in constraints["source_alone_insufficient"].lower()
    assert len(constraints["verified_source_observations"]) >= 5

    pty = next(item for item in report["candidates"] if item["id"] == "pty-cli-runner")
    assert pty["dependencies"].startswith("Linux/POSIX stdlib modules")
    assert "process group" in pty["cleanup_behavior"]
    assert pty["prototype"] == "prototypes/pty_runner.py"
    assert pty["harbor_suitable"] is True
    assert len(pty["test_matrix"]) >= 5
    assert "in_memory_click_command" in pty["actual_click_prototype_evidence"]
    assert "NO-GO" in pty["go_no_go"]
    assert pty["result_semantics_assessment"]["return_value"].startswith("Pickleable")


def test_opportunity_report_is_json_and_markdown_deterministic(tmp_path):
    first = inspect_opportunities()
    second = inspect_opportunities()

    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    markdown = render_markdown(first)
    output = tmp_path / "opportunities.md"
    output.write_text(markdown, encoding="utf-8")
    assert "Automated novelty verification:** false" in markdown
    assert "Rejected ideas" in markdown
    assert "Finalized task specification" in markdown
    assert "PTY-backed CliRunner mode" in markdown
    assert "GO / NO-GO recommendation" in markdown
    assert "Complete acceptance matrix" in markdown
    assert output.read_text(encoding="utf-8") == render_markdown(second)
