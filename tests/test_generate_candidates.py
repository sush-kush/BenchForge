import json
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.generate_candidates import build_markdown
from pipeline.analyze_repo import analyze_repository
from pipeline.discover_gaps import discover_gaps
from pipeline.generate_candidates import discover_all_candidates
from pipeline.generate_candidates import discover_automated_candidates
from pipeline.generate_candidates import discover_candidates
from pipeline.generate_candidates import has_evidence
from pipeline.generate_candidates import load_repository_files
from pipeline.generate_candidates import read_json

def test_reports_and_checkout_produce_ranked_candidates():
    analysis = read_json(ROOT / "reports/repository_analysis.json")
    discovery = read_json(ROOT / "reports/discovery_report.json")

    candidates = discover_candidates(analysis, discovery, load_repository_files())

    assert len(candidates) == 1
    assert candidates[0]["id"] == "declarative-parameter-constraints"
    assert [item["ranking"]["rank"] for item in candidates] == list(range(1, len(candidates) + 1))
    assert all(item["novelty_confidence"] in {"low", "medium", "high"} for item in candidates)
    assert all(item["manual_verification_required"] for item in candidates)
    assert all(item["evidence"]["source_files_and_symbols"] for item in candidates)


def test_second_stage_audit_is_strict_and_complete():
    analysis = read_json(ROOT / "reports/repository_analysis.json")
    discovery = read_json(ROOT / "reports/discovery_report.json")
    candidates = discover_all_candidates(analysis, discovery, load_repository_files())

    assert len(candidates) >= 25
    dispositions = [item["audit"]["disposition"] for item in candidates]
    assert dispositions.count("keep") == 1
    assert dispositions.count("revise") == 3
    assert dispositions.count("reject") == 23
    original_ids = {
        "annotation-driven-parameter-types",
        "command-execution-middleware",
        "declarative-parameter-constraints",
        "progressbar-unknown-length",
        "pty-cli-runner",
        "async-callback-invocation",
        "completion-display-value",
        "config-file-default-source",
        "group-command-aliases",
        "deprecation-replacement-metadata",
    }
    assert len(set(item["id"] for item in candidates) - original_ids) >= 15
    for item in candidates:
        audit = item["second_stage_audit"]
        assert audit["final_disposition"] in {"keep", "revise", "reject"}
        assert audit["modification_files"]
        assert "implementation_feasibility" in audit
        assert "unresolved_risks" in audit


def test_candidates_are_cross_module_and_not_duplicate_ids():
    analysis = read_json(ROOT / "reports/repository_analysis.json")
    discovery = read_json(ROOT / "reports/discovery_report.json")
    candidates = discover_all_candidates(analysis, discovery, load_repository_files())

    assert len({item["id"] for item in candidates}) == len(candidates)
    modules = {
        source["file"]
        for item in candidates
        for source in item["evidence"]["source_files_and_symbols"]
    }
    assert len(modules) >= 3


def test_has_evidence_requires_every_fragment():
    files = {"example.py": "alpha beta"}

    assert has_evidence(files, {"example.py": ["alpha", "beta"]})
    assert not has_evidence(files, {"example.py": ["alpha", "missing"]})
    assert not has_evidence(files, {"missing.py": ["alpha"]})


def test_markdown_mentions_manual_review_and_exclusions():
    report = {
        "repository": "example/project",
        "release": "1.0",
        "base_commit": "abc",
        "candidates": [
            {
                "id": "example",
                "title": "Example",
                "novelty_confidence": "medium",
                "proposed_behavior": "Do something concrete.",
                "why_useful": "Useful.",
                "existing_functionality_overlap": "Some overlap.",
                "manual_verification_required": ["Check compatibility."],
                "audit": {
                    "equivalent_functionality": "Some.",
                    "existing_api_or_extension": "Some.",
                    "meaningful_new_capability": "Maybe.",
                    "edge_cases_and_compatibility": "Check.",
                    "disposition": "keep",
                },
                "second_stage_audit": {
                    "equivalent_or_partial_behavior": "Some.",
                    "unmet_user_scenario": "Some.",
                    "implementation_feasibility": "Medium.",
                    "standard_library_capabilities": "Some.",
                    "minimal_scope": "Small.",
                    "modification_files": ["src/example.py"],
                    "harbor_suitable": True,
                    "unresolved_risks": "Some.",
                },
                "evidence": {
                    "source_files_and_symbols": [
                        {"file": "src/example.py", "symbols": ["thing"], "evidence": "Evidence."}
                    ],
                    "tests_inspected": ["tests/test_example.py"],
                    "documentation_inspected": ["docs/example.md"],
                },
                "ranking": {"rank": 1, "score": 4, "criteria": {"evidence": 3}},
            }
        ],
        "initial_proposals": [],
        "review_queue": [],
    }

    markdown = build_markdown(report)

    assert "manual review" in markdown.lower()
    assert "Explicit exclusions" in markdown
    assert "Example" in markdown


def test_read_json_rejects_non_object(tmp_path):
    path = tmp_path / "report.json"
    path.write_text(json.dumps([1, 2]), encoding="utf-8")

    with pytest.raises(RuntimeError, match="JSON object"):
        read_json(path)


def _write_mini_repo(root, module_name, function_name, tested=False, documented=False):
    (root / "src").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "docs").mkdir()
    (root / "src" / f"{module_name}.py").write_text(
        f"def {function_name}(value):\n    return value\n",
        encoding="utf-8",
    )
    if tested:
        (root / "tests" / "test_api.py").write_text(
            f"from {module_name} import {function_name}\n\ndef test_api():\n    assert {function_name}(1) == 1\n",
            encoding="utf-8",
        )
    else:
        (root / "tests" / "test_api.py").write_text(
            "def test_unrelated():\n    assert True\n",
            encoding="utf-8",
        )
    if documented:
        (root / "docs" / "api.md").write_text(
            f"# API\n\n`{function_name}` is public.\n",
            encoding="utf-8",
        )
    return analyze_repository(root)


def test_automated_discovery_changes_with_source_and_test_coverage(tmp_path):
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first_analysis = _write_mini_repo(first_root, "alpha", "alpha", tested=True, documented=True)
    second_analysis = _write_mini_repo(second_root, "beta", "beta", tested=False, documented=False)
    first_gaps = discover_gaps(first_analysis, first_root)
    second_gaps = discover_gaps(second_analysis, second_root)

    first_observations = discover_automated_candidates(
        first_analysis, first_gaps, load_repository_files(first_root)
    )
    second_observations = discover_automated_candidates(
        second_analysis, second_gaps, load_repository_files(second_root)
    )

    assert first_observations == []
    assert second_observations
    assert {item["id"] for item in second_observations} != {item["id"] for item in first_observations}
    assert all(not item["automation"]["feature_candidate"] for item in second_observations)
    assert {item["automation"]["classification"] for item in second_observations} <= {
        "Missing test / test coverage improvement",
        "Documentation improvement",
    }


def test_coverage_observations_are_not_feature_candidates(tmp_path):
    repo = tmp_path / "coverage_only"
    analysis = _write_mini_repo(repo, "sample", "uncovered", tested=False, documented=False)
    gaps = discover_gaps(analysis, repo)
    observations = discover_automated_candidates(analysis, gaps, load_repository_files(repo))
    feature_pool = [item for item in observations if item["automation"]["feature_candidate"]]

    assert observations
    assert feature_pool == []
    assert all(item["audit"]["disposition"] == "reject" for item in observations)


def test_automated_scores_use_measured_evidence(tmp_path):
    repo = tmp_path / "measured"
    analysis = _write_mini_repo(repo, "sample", "uncovered", tested=False, documented=False)
    gaps = discover_gaps(analysis, repo)
    candidates = discover_automated_candidates(analysis, gaps, load_repository_files(repo))

    assert candidates
    candidate_item = candidates[0]
    assert candidate_item["ranking"]["criteria"]["evidence"] >= 1
    assert candidate_item["automation"]["novelty_verified"] is False
    assert candidate_item["automation"]["evidence_missing"] == []
