import ast
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "repository_analysis.json"
OUTPUT = ROOT / "reports" / "discovery_report.json"


def inspect_test(path):
    tree = ast.parse(path.read_text())
    names = set()
    imports = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
            for item in node.names:
                names.add(item.name)
        elif isinstance(node, ast.Import):
            imports.update(item.name for item in node.names)

    return names, imports


def discover_gaps(report: dict[str, Any], repo: Path) -> dict[str, Any]:
    """Derive test/documentation coverage gaps from a repository analysis."""
    results = []
    all_test_text = ""
    for test in report.get("test_analysis", []):
        test_path = repo / test["file"]
        if test_path.exists():
            all_test_text += "\n" + test_path.read_text(encoding="utf-8")

    doc_text = ""
    docs_root = repo / "docs"
    if docs_root.exists():
        doc_text = "\n".join(
            path.read_text(encoding="utf-8", errors="replace")
            for path in sorted(docs_root.rglob("*"))
            if path.is_file() and path.suffix.lower() in {".md", ".rst", ".txt"}
        )

    gaps = []
    for source in report.get("source_analysis", []):
        symbols = list(source.get("functions", []))
        for cls in source.get("classes", []):
            symbols.append(cls["name"])
            symbols.extend(cls.get("methods", []))
        public_symbols = sorted({symbol for symbol in symbols if not symbol.startswith("_")})
        matched = [symbol for symbol in public_symbols if symbol in all_test_text]
        undocumented = [symbol for symbol in public_symbols if symbol not in doc_text]
        module_result = {
            "module": source["file"],
            "public_symbols": public_symbols,
            "tested_symbols": matched,
            "undocumented_symbols": undocumented,
            "test_coverage_ratio": round(len(matched) / len(public_symbols), 3) if public_symbols else 1.0,
        }
        if public_symbols and len(matched) < len(public_symbols):
            gaps.append({
                "kind": "untested_public_api",
                "module": source["file"],
                "symbols": [symbol for symbol in public_symbols if symbol not in matched],
                "evidence": "Public symbols are present in source analysis but not referenced by discovered tests.",
            })
        if undocumented:
            gaps.append({
                "kind": "undocumented_public_api",
                "module": source["file"],
                "symbols": undocumented,
                "evidence": "Public symbols are absent from the repository documentation corpus.",
            })
        results.append(module_result)

    return {
        "repository": report.get("repository"),
        "release": report.get("release"),
        "method": "AST public-symbol coverage plus documentation corpus comparison",
        "modules": results,
        "gaps": gaps,
    }


def main():
    with REPORT.open(encoding="utf-8") as file:
        report = json.load(file)
    output = discover_gaps(report, ROOT / "repos" / "click")
    OUTPUT.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print("Improved discovery report:", OUTPUT)
    print("\nSource module test-reference summary:")
    for item in sorted(output["modules"], key=lambda x: x["test_coverage_ratio"]):
        print(
            f'{item["module"]:<35} '
            f'Tested symbols: {len(item["tested_symbols"]):<3} '
            f'Coverage: {item["test_coverage_ratio"]:.3f}'
        )


if __name__ == "__main__":
    main()
