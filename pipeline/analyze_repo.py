
import ast
import json
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT / "repos" / "click"
SOURCE = REPO / "src" / "click"
TESTS = REPO / "tests"
OUTPUT = ROOT / "reports" / "repository_analysis.json"


def run_git(*args):
    result = subprocess.run(
        ["git", *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def analyse_source(path, repo=REPO):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    functions = []
    classes = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)

        elif isinstance(node, ast.ClassDef):
            methods = [
                item.name
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            classes.append({
                "name": node.name,
                "methods": methods,
            })

    return {
        "file": str(path.relative_to(repo)),
        "functions": functions,
        "classes": classes,
    }


def analyse_tests(repo=REPO):
    tests_root = repo / "tests"
    results = []

    for path in sorted(tests_root.rglob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = []

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test_"):
                    names.append(node.name)

            elif isinstance(node, ast.ClassDef):
                for item in node.body:
                    if (
                        isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and item.name.startswith("test_")
                    ):
                        names.append(f"{node.name}.{item.name}")

        results.append({
            "file": str(path.relative_to(repo)),
            "tests": names,
        })

    return results


def analyze_repository(repo=REPO) -> dict[str, Any]:
    """Analyze a Python repository without assuming the Click layout."""
    source_root = repo / "src"
    if not source_root.exists():
        source_root = repo
    source_files = sorted(
        path for path in source_root.rglob("*.py")
        if "tests" not in path.parts and not path.name.startswith("test_")
    )
    docs_root = repo / "docs"
    documentation_files = (
        [
            str(path.relative_to(repo))
            for path in sorted(docs_root.rglob("*"))
            if path.is_file() and path.suffix.lower() in {".md", ".rst", ".txt"}
        ]
        if docs_root.exists()
        else []
    )

    return {
        "repository": repo.name,
        "release": "unknown",
        "base_commit": "uncommitted-or-non-git",
        "source_file_count": len(source_files),
        "source_analysis": [
            analyse_source(path, repo) for path in source_files
        ],
        "test_analysis": analyse_tests(repo),
        "documentation_files": documentation_files,
    }


def main():
    report = analyze_repository(REPO)
    report["repository"] = "pallets/click"
    report["release"] = run_git("describe", "--tags", "--exact-match")
    report["base_commit"] = run_git("rev-parse", "HEAD")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("Repository analysis completed!")
    print(f"Source files analysed: {report['source_file_count']}")
    print(f"Test files analysed: {len(report['test_analysis'])}")
    print(f"Report saved to: {OUTPUT}")


if __name__ == "__main__":
    main()
