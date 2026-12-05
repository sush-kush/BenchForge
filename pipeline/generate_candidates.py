"""Generate evidence-backed feature candidates for the selected repository.

This is intentionally a review aid, not a novelty detector. Candidates are
only emitted when the expected source, test, and documentation evidence is
present in the checked-out repository, and every candidate carries an explicit
manual-review note.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / "repos" / "click"
ANALYSIS = ROOT / "reports" / "repository_analysis.json"
DISCOVERY = ROOT / "reports" / "discovery_report.json"
JSON_OUTPUT = ROOT / "reports" / "candidate_features.json"
MARKDOWN_OUTPUT = ROOT / "reports" / "candidate_review.md"


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON report with a useful error if it is missing or invalid."""
    try:
        with path.open(encoding="utf-8") as file:
            value = json.load(file)
    except FileNotFoundError as exc:
        raise RuntimeError(f"Required report is missing: {path}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Required report is not valid JSON: {path}") from exc

    if not isinstance(value, dict):
        raise RuntimeError(f"Required report must contain a JSON object: {path}")
    return value


def load_repository_files(repo: Path = REPO) -> dict[str, str]:
    """Load Click source, tests, and docs for evidence inspection."""
    files: dict[str, str] = {}
    source_directory = "src/click" if (repo / "src" / "click").exists() else "src"
    directories = [source_directory, "tests", "docs"]
    for directory in directories:
        if not (repo / directory).exists():
            continue
        for path in sorted((repo / directory).rglob("*")):
            if path.is_file() and path.suffix in {".py", ".md"}:
                files[str(path.relative_to(repo))] = path.read_text(encoding="utf-8")
    return files


def has_evidence(files: dict[str, str], requirements: dict[str, list[str]]) -> bool:
    """Return whether each named file contains all required evidence strings."""
    return all(
        path in files and all(fragment in files[path] for fragment in fragments)
        for path, fragments in requirements.items()
    )


def _evidence_path(reference: str) -> str:
    """Strip an optional human-readable symbol suffix from a report path."""
    return reference.split("::", 1)[0]


def validate_candidate_evidence(item: dict[str, Any], files: dict[str, str]) -> list[str]:
    """Return missing evidence references without claiming semantic proof."""
    missing = []
    evidence = item.get("evidence", {})
    for source in evidence.get("source_files_and_symbols", []):
        path = _evidence_path(source.get("file", ""))
        if path not in files:
            missing.append(path)
        elif not any(
            symbol in files[path]
            or all(part in files[path] for part in symbol.split("."))
            for symbol in source.get("symbols", [])
        ):
            missing.append(f"{path}::symbols")
    for key in ("tests_inspected", "documentation_inspected"):
        for reference in evidence.get(key, []):
            path = _evidence_path(reference)
            if path not in files:
                missing.append(path)
    return sorted(set(missing))


def classification_for_item(item: dict[str, Any]) -> str:
    """Classify a generated observation without inferring novelty."""
    candidate_id = item.get("id", "")
    if "untested_public_api" in candidate_id:
        return "Missing test / test coverage improvement"
    if "undocumented_public_api" in candidate_id:
        return "Documentation improvement"
    return "False positive"


def discover_automated_candidates(
    analysis: dict[str, Any],
    discovery: dict[str, Any],
    files: dict[str, str],
) -> list[dict[str, Any]]:
    """Create classified repository observations from measured coverage gaps.

    Coverage gaps are not promoted to feature candidates automatically. This
    prevents missing tests or docs from being mislabeled as product features.
    """
    candidates = []
    tests_by_module = {
        item["module"]: item for item in discovery.get("modules", [])
    }
    documentation_files = analysis.get("documentation_files", [])
    for gap in discovery.get("gaps", []):
        symbols = gap.get("symbols", [])
        module = gap.get("module", "")
        module_result = tests_by_module.get(module, {})
        test_files = [
            test["file"]
            for test in analysis.get("test_analysis", [])
            if test.get("file") in files
        ]
        evidence_score = 1
        if module in files:
            evidence_score += 1
        if module_result.get("tested_symbols"):
            evidence_score += 1
        classification = {
            "untested_public_api": "Missing test / test coverage improvement",
            "undocumented_public_api": "Documentation improvement",
        }.get(gap.get("kind"), "False positive")
        criteria = {
            "evidence": min(evidence_score, 3),
            "user_value": min(1 + len(symbols), 3),
            "distinctness": 0,
            "feasibility": 1,
            "overlap_penalty": 0,
        }
        candidates.append(
            candidate(
                candidate_id=f"automated-{gap['kind']}-{module.replace('/', '-').replace('.', '-')}",
                title=f"Repository observation: {gap['kind']} in {module}",
                behavior=(
                    "Add targeted tests for the uncovered public API."
                    if classification == "Missing test / test coverage improvement"
                    else "Document the uncovered public API and its supported usage."
                    if classification == "Documentation improvement"
                    else "No feature behavior proposed."
                ),
                source=[{
                    "file": module,
                    "symbols": symbols,
                    "evidence": gap["evidence"],
                }],
                tests=test_files,
                documentation=documentation_files,
                usefulness="This is a measurable repository-maintenance observation, not evidence of a missing product capability.",
                overlap="Existing API and extension overlap has not been assessed because this observation is not admitted to the feature pool.",
                novelty="low",
                manual=[
                    "Confirm the public API boundary and whether the apparent gap is intentional.",
                    "Do not create a feature task unless separate source and documentation evidence identifies an unsupported user capability.",
                ],
                criteria=criteria,
                audit={
                    "equivalent_functionality": "Not applicable to a coverage observation; no feature is proposed.",
                    "existing_api_or_extension": "Not applicable; this observation is excluded from task generation.",
                    "meaningful_new_capability": "No capability is established by missing coverage or documentation.",
                    "edge_cases_and_compatibility": "The API may be intentionally private, internal, or already covered indirectly.",
                    "disposition": "reject",
                },
            )
        )
    candidates.sort(key=lambda item: (-item["ranking"]["score"], item["id"]))
    for rank, item in enumerate(candidates, start=1):
        item["ranking"]["rank"] = rank
        item["automation"] = {
            "derived_from_gap": True,
            "novelty_verified": False,
            "classification": classification_for_item(item),
            "feature_candidate": False,
            "evidence_missing": validate_candidate_evidence(item, files),
        }
    return candidates


def candidate(
    *,
    candidate_id: str,
    title: str,
    behavior: str,
    source: list[dict[str, Any]],
    tests: list[str],
    documentation: list[str],
    usefulness: str,
    overlap: str,
    novelty: str,
    manual: list[str],
    criteria: dict[str, int],
    audit: dict[str, Any],
) -> dict[str, Any]:
    """Build the stable JSON shape used by the review report."""
    return {
        "id": candidate_id,
        "title": title,
        "proposed_behavior": behavior,
        "evidence": {
            "source_files_and_symbols": source,
            "tests_inspected": tests,
            "documentation_inspected": documentation,
        },
        "why_useful": usefulness,
        "existing_functionality_overlap": overlap,
        "novelty_confidence": novelty,
        "manual_verification_required": manual,
        "ranking": {"criteria": criteria, "score": sum(criteria.values())},
        "audit": audit,
    }


def discover_all_candidates(
    analysis: dict[str, Any],
    discovery: dict[str, Any],
    files: dict[str, str],
) -> list[dict[str, Any]]:
    """Discover candidates only when concrete repository evidence is present."""
    if analysis.get("repository") != discovery.get("repository"):
        raise RuntimeError("Analysis and discovery reports refer to different repositories")

    candidates: list[dict[str, Any]] = []

    if has_evidence(
        files,
        {
            "src/click/_termui_impl.py": ["class ProgressBar", "length is None"],
            "src/click/termui.py": ["def progressbar(", "show_eta"],
            "tests/test_termui.py": ["test_progressbar_yields_all_items"],
            "docs/utils.md": ["calculation of remaining time requires that the iterable has a length"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="progressbar-unknown-length",
                title="Indeterminate progress mode for unknown-length iterables",
                behavior=(
                    "Add an explicit indeterminate mode to progressbar/ProgressBar that "
                    "renders elapsed time and processed-item count without treating an "
                    "unknown length as a one-item percentage bar."
                ),
                source=[
                    {
                        "file": "src/click/_termui_impl.py",
                        "symbols": ["ProgressBar.__init__", "ProgressBar.pct", "ProgressBar.eta"],
                        "evidence": "length can remain None; pct currently uses a one-item denominator and eta returns 0.",
                    },
                    {
                        "file": "src/click/termui.py",
                        "symbols": ["progressbar"],
                        "evidence": "public API exposes show_eta/show_percent/show_pos but no explicit indeterminate policy.",
                    },
                ],
                tests=["tests/test_termui.py::test_progressbar_yields_all_items", "tests/test_termui.py::test_progressbar_update"],
                documentation=["docs/utils.md::Showing Progress Bars", "docs/api.md::Utilities/progressbar"],
                usefulness="Long-running generators and streaming jobs can show honest activity without requiring a pre-count pass.",
                overlap="Existing length inference, show_percent=False, show_pos, and manual update() cover parts of this behavior; the API semantics and terminal rendering would need to be specified.",
                novelty="medium",
                manual=[
                    "Confirm whether Click wants to expand beyond its documented simple progress-bar scope.",
                    "Define output for non-TTY files, completion, update_min_steps, and terminal resize.",
                    "Compare against established third-party progress libraries before prioritizing.",
                ],
                criteria={"evidence": 3, "user_value": 3, "distinctness": 2, "feasibility": 2, "overlap_penalty": -1},
                audit={
                    "equivalent_functionality": "Partly yes: format_bar already renders an animated indeterminate bar when length is None, and show_pos can expose the processed count. It intentionally suppresses ETA without a total.",
                    "existing_api_or_extension": "Users can pass show_pos=True and show_percent=False, or use update() with a known length. The docs recommend tqdm when requirements exceed Click's simple bar.",
                    "meaningful_new_capability": "Only a narrower explicit API for elapsed-time/rate reporting without a total would be new; the original broad indeterminate-mode proposal overlaps existing behavior.",
                    "edge_cases_and_compatibility": "Must preserve current animated rendering, non-TTY label-only output, update_min_steps, terminal resize, finish semantics, and custom bar_template behavior.",
                    "disposition": "reject",
                },
            )
        )

    if has_evidence(
        files,
        {
            "src/click/core.py": ["class Parameter", "def handle_parse_result", "def consume_value"],
            "tests/test_options.py": ["test_bool_flag_group_parameter_source", "feature-switch groups"],
            "docs/options.md": ["### Slot arbitration", "Several options can target the same `name`"],
            "docs/contrib.md": ["constraints", "Cloup"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="declarative-parameter-constraints",
                title="Declarative option and parameter constraints",
                behavior=(
                    "Add an opt-in constraint API for relationships such as mutually exclusive, "
                    "required-together, and exactly-one-of parameters, with deterministic parse "
                    "errors and help/introspection metadata."
                ),
                source=[
                    {
                        "file": "src/click/core.py",
                        "symbols": ["Parameter.handle_parse_result", "Parameter.consume_value", "Option"],
                        "evidence": "parameter resolution handles individual values and same-name feature-switch arbitration, but has no cross-parameter constraint model.",
                    }
                ],
                tests=["tests/test_options.py::test_bool_flag_group_parameter_source", "tests/test_options.py::test_multiple_required"],
                documentation=["docs/options.md::Slot arbitration", "docs/contrib.md::Third-party projects"],
                usefulness="Complex CLIs repeatedly need consistent validation for incompatible or dependent flags without hand-written callbacks.",
                overlap="Callbacks and same-name option groups can implement selected constraints; Cloup is listed as a third-party project that adds constraints.",
                novelty="medium",
                manual=[
                    "Define whether constraints run before callbacks and how they interact with prompts, envvars, defaults, and resilient parsing.",
                    "Specify error ownership, help display, nested groups, duplicate parameter names, and introspection shape.",
                    "Compare the public behavior and API design of Cloup before considering core inclusion.",
                ],
                criteria={"evidence": 3, "user_value": 3, "distinctness": 3, "feasibility": 1, "overlap_penalty": -1},
                audit={
                    "equivalent_functionality": "No general constraint engine exists; same-name feature-switch arbitration is narrower and does not express arbitrary relationships.",
                    "existing_api_or_extension": "Callbacks can validate values, and Cloup is documented as providing constraints, but Click has no first-party declarative API.",
                    "meaningful_new_capability": "Yes: a stable constraint model would remove repeated callback boilerplate and make validation/help behavior inspectable.",
                    "edge_cases_and_compatibility": "Precedence with prompts/envvars/defaults, eager callbacks, missing versus explicit false values, chained commands, error ordering, and callback side effects.",
                    "disposition": "keep",
                },
            )
        )

    if has_evidence(
        files,
        {
            "src/click/core.py": ["def invoke(", "def call_on_close", "def with_resource"],
            "tests/test_context.py": ["call_on_close", "with_resource"],
            "docs/advanced.md": ["## Managing Resources", "call_on_close"],
            "docs/extending-click.md": ["## Custom Groups"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="command-execution-middleware",
                title="Opt-in command execution middleware hooks",
                behavior=(
                    "Provide an explicit before/after/error hook layer around command and group "
                    "execution, with access to Context and the resolved result, while preserving "
                    "nested command ordering and cleanup semantics."
                ),
                source=[
                    {
                        "file": "src/click/core.py",
                        "symbols": ["Context.invoke", "Command.invoke", "Context.call_on_close"],
                        "evidence": "execution and cleanup are centralized, but no public lifecycle hook surrounds callback invocation.",
                    }
                ],
                tests=["tests/test_context.py::test_context_call_on_close", "tests/test_commands.py::test_other_command_invoke"],
                documentation=["docs/advanced.md::Managing Resources", "docs/extending-click.md::Custom Groups"],
                usefulness="Logging, tracing, authorization, metrics, and transaction setup currently require wrapping callbacks or subclassing command classes.",
                overlap="Decorators, pass_context, callbacks, call_on_close, and custom Command/Group classes provide partial workarounds.",
                novelty="medium",
                manual=[
                    "Define hook ordering for groups, chained commands, forwarded commands, exceptions, and standalone exits.",
                    "Specify whether hooks may replace results or only observe them, and how async callbacks would compose.",
                    "Check reentrancy and thread/context-local behavior before adding global configuration.",
                ],
                criteria={"evidence": 3, "user_value": 3, "distinctness": 3, "feasibility": 1, "overlap_penalty": -1},
                audit={
                    "equivalent_functionality": "No first-class middleware lifecycle exists; call_on_close is cleanup-only and callbacks wrap individual application functions.",
                    "existing_api_or_extension": "Users can subclass Command/Group or write decorators, but those approaches do not provide one consistent nested execution lifecycle.",
                    "meaningful_new_capability": "Yes, if narrowly scoped to observation and deterministic lifecycle ordering rather than arbitrary callback replacement.",
                    "edge_cases_and_compatibility": "Nested groups, chain mode, exceptions, `ctx.invoke` forwarding, cleanup order, reentrancy, and interaction with the proposed async path.",
                    "disposition": "keep",
                },
            )
        )

    if has_evidence(
        files,
        {
            "src/click/testing.py": ["class CliRunner", "def invoke", "def isolation"],
            "tests/test_testing.py": ["CliRunner()", "capture=\"fd\"", "Nested CliRunner.invoke"],
            "docs/testing.md": ["CliRunner", "isolated_filesystem"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="pty-cli-runner",
                title="PTY-backed CliRunner mode",
                behavior=(
                    "Add an opt-in pseudo-terminal runner mode that exercises TTY detection, "
                    "interactive redraw, terminal sizing, signals, and color behavior while "
                    "retaining Result capture and cleanup guarantees."
                ),
                source=[
                    {
                        "file": "src/click/testing.py",
                        "symbols": ["CliRunner.invoke", "CliRunner.isolation", "_NamedTextIOWrapper"],
                        "evidence": "CliRunner patches streams and captures sys/fd output but does not create a real PTY.",
                    }
                ],
                tests=["tests/test_testing.py::test_cli_runner", "tests/test_testing.py::test_nested_runner_fd_capture", "tests/test_termui.py::test_progressbar_no_tty"],
                documentation=["docs/testing.md::Testing", "docs/utils.md::Showing Progress Bars"],
                usefulness="TTY-sensitive behavior is difficult to test with stream capture alone, especially progress bars, prompts, colors, and signal handling.",
                overlap="CliRunner already supports sys/fd capture, isolated filesystems, input, env, terminal width, and color flags; none emulates a terminal device.",
                novelty="high",
                manual=[
                    "Assess platform support and whether a PTY dependency can remain optional, especially on Windows.",
                    "Define timeout, signal, resize, subprocess, and teardown behavior without destabilizing existing capture modes.",
                    "Compare with pytest's capfd/capsys and external PTY tools before committing to Click core.",
                ],
                criteria={"evidence": 3, "user_value": 3, "distinctness": 3, "feasibility": 0, "overlap_penalty": 0},
                audit={
                    "equivalent_functionality": "No PTY mode exists; current capture replaces streams or file descriptors and reports `isatty` based on those streams.",
                    "existing_api_or_extension": "Users can test through external PTY libraries or subprocess tools, but CliRunner itself has no terminal-device abstraction.",
                    "meaningful_new_capability": "Yes for terminal-heavy CLIs, because redraw and TTY branches cannot be faithfully exercised by ordinary StringIO or fd capture.",
                    "edge_cases_and_compatibility": "Unix versus Windows PTYs, child process lifecycle, signal delivery, terminal resize, encoding, deadlocks, timeouts, and existing Result semantics.",
                    "disposition": "keep",
                },
            )
        )

    if has_evidence(
        files,
        {
            "src/click/types.py": ["def _guess_type", "def convert_type"],
            "src/click/decorators.py": ["def option(", "def argument("],
            "tests/test_types/test_convert_type.py": ["convert_type"],
            "docs/parameter-types.md": ["How Click Infers a Type", "How to Implement Custom Types"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="annotation-driven-parameter-types",
                title="Opt-in Python-annotation-driven parameter types",
                behavior=(
                    "Offer an opt-in decorator or helper that derives Click parameter types "
                    "from function annotations, including supported unions, enums, literals, "
                    "and container shapes, while leaving current inference unchanged by default."
                ),
                source=[
                    {
                        "file": "src/click/types.py",
                        "symbols": ["_guess_type", "convert_type"],
                        "evidence": "type inference uses explicit type/default values and does not inspect callback annotations.",
                    },
                    {
                        "file": "src/click/decorators.py",
                        "symbols": ["option", "argument", "_param_memo"],
                        "evidence": "decorators construct parameters from declarations and kwargs rather than annotations.",
                    },
                ],
                tests=["tests/test_types/test_convert_type.py", "tests/test_basic.py::test_enum_choice"],
                documentation=["docs/parameter-types.md::How Click Infers a Type", "docs/parameter-types.md::How to Implement Custom Types"],
                usefulness="Typed Python CLIs could avoid repeating a type declaration while still using Click's conversion, metavar, completion, and error machinery.",
                overlap="Explicit `type=`, default-based inference, Choice with Enum values, and custom ParamType/decorator extensions already cover individual cases.",
                novelty="medium",
                manual=[
                    "Define the opt-in API and annotation support matrix without making runtime typing constructs a hard dependency.",
                    "Specify Optional/Union, Annotated, Literal, Enum, forward references, defaults, multiple/nargs, and unsupported annotations.",
                    "Verify that generated help, shell completion, and type-checker expectations remain predictable.",
                ],
                criteria={"evidence": 3, "user_value": 3, "distinctness": 3, "feasibility": 1, "overlap_penalty": -1},
                audit={
                    "equivalent_functionality": "No annotation inspection occurs in the Click decorator/type pipeline; existing inference uses explicit type and default values.",
                    "existing_api_or_extension": "Users can write a custom decorator that reads annotations or pass explicit ParamType/Choice values, but no first-party opt-in exists.",
                    "meaningful_new_capability": "Yes if kept opt-in and bounded: it would connect modern typing metadata to Click's existing conversion and completion system.",
                    "edge_cases_and_compatibility": "Forward references, postponed annotations, `Annotated`, unions, enums, literals, container arity, default conflicts, and Python-version typing behavior.",
                    "disposition": "keep",
                },
            )
        )

    if has_evidence(
        files,
        {
            "src/click/core.py": ["deprecated: bool | str", "_format_deprecated_suffix"],
            "tests/test_commands.py": ["test_deprecated_in_help_messages", "test_deprecated_in_invocation"],
            "docs/commands-and-groups.md": ["To mark a command as deprecated"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="deprecation-replacement-metadata",
                title="Structured deprecation replacement metadata",
                behavior=(
                    "Allow commands and parameters to declare structured replacement metadata "
                    "that can be rendered consistently in help, warnings, and introspection, "
                    "rather than embedding free-form replacement text in deprecated strings."
                ),
                source=[
                    {
                        "file": "src/click/core.py",
                        "symbols": ["Command.deprecated", "Parameter.deprecated", "_format_deprecated_suffix"],
                        "evidence": "deprecation accepts bool or free-form str and appends/renders that text; no structured replacement field exists.",
                    }
                ],
                tests=["tests/test_commands.py::test_deprecated_in_help_messages", "tests/test_commands.py::test_deprecated_in_invocation", "tests/test_options.py::test_deprecated_warning"],
                documentation=["docs/commands-and-groups.md::Deprecating Commands", "docs/options.md::Value sources"],
                usefulness="Tooling could identify migration targets consistently instead of parsing human warning text.",
                overlap="The existing deprecated string can contain a replacement message, and help/introspection already expose deprecated values.",
                novelty="low",
                manual=[
                    "Decide whether structured migration metadata is sufficiently valuable beyond a documented message convention.",
                    "Specify localization, aliases, replacement arguments, and behavior for commands versus parameters.",
                ],
                criteria={"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 2, "overlap_penalty": -2},
                audit={
                    "equivalent_functionality": "The core deprecation mechanism already supports a custom string and exposes it in help, warnings, and info dictionaries.",
                    "existing_api_or_extension": "Yes: applications can put a replacement message in deprecated= and external tooling can establish its own convention.",
                    "meaningful_new_capability": "Probably not enough for core inclusion; it is mostly structured metadata around an existing message channel.",
                    "edge_cases_and_compatibility": "String/bool compatibility, localization, command aliases, parameter replacement syntax, and serialization of richer metadata.",
                    "disposition": "reject",
                },
            )
        )

    if has_evidence(
        files,
        {
            "src/click/core.py": ["class Group", "def get_command", "def resolve_command"],
            "tests/test_commands.py": ["test_aliased_command_canonical_name"],
            "docs/extending-click.md": ["## Command Aliases", "class AliasedGroup"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="group-command-aliases",
                title="First-class command aliases on Group",
                behavior=(
                    "Allow Group to declare exact aliases, and optionally unique prefix aliases, "
                    "while keeping canonical command names in help, context metadata, and errors."
                ),
                source=[
                    {
                        "file": "src/click/core.py",
                        "symbols": ["Group.get_command", "Group.resolve_command", "Group.list_commands"],
                        "evidence": "command lookup is centralized in Group and alias resolution currently requires subclass overrides.",
                    }
                ],
                tests=["tests/test_commands.py::test_aliased_command_canonical_name", "tests/typing/typing_aliased_group.py"],
                documentation=["docs/extending-click.md::Command Aliases", "docs/api.md::Commands"],
                usefulness="Common CLI ergonomics could be available without repeating a custom Group subclass, while preserving canonical telemetry and help output.",
                overlap="Click already supports custom aliases through Group.get_command/resolve_command overrides, and token normalization plus error suggestions already exist.",
                novelty="low",
                manual=[
                    "Determine whether a built-in API would be accepted given the documented extension pattern.",
                    "Specify collision, ambiguity, help, completion, lazy-loading, and canonical-name semantics.",
                    "Check compatibility with CommandCollection and chained groups.",
                ],
                criteria={"evidence": 3, "user_value": 3, "distinctness": 1, "feasibility": 2, "overlap_penalty": -2},
                audit={
                    "equivalent_functionality": "No built-in aliases mapping exists, but the documented AliasedGroup example already implements prefix aliases and canonical names.",
                    "existing_api_or_extension": "Yes: subclass Group.get_command and resolve_command, or use the repository's aliases example.",
                    "meaningful_new_capability": "A core API would reduce boilerplate, but it would mostly package an established extension pattern rather than add new semantics.",
                    "edge_cases_and_compatibility": "Exact versus prefix collisions, ambiguous aliases, help and completion visibility, lazy groups, CommandCollection, chained groups, and canonical context names.",
                    "disposition": "reject",
                },
            )
        )

    if has_evidence(
        files,
        {
            "src/click/shell_completion.py": ["class CompletionItem", "self.value", "self.help"],
            "src/click/core.py": ["def shell_complete", "CompletionItem"],
            "tests/test_shell_completion.py": ["test_completion_item_data"],
            "docs/faqs.md": ["The value a completer returns is both what the shell displays and what it inserts"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="completion-display-value",
                title="Separate completion display text from inserted value",
                behavior=(
                    "Extend CompletionItem with an optional display field so a shell can show a "
                    "short label or description while inserting the full value returned by the completer."
                ),
                source=[
                    {
                        "file": "src/click/shell_completion.py",
                        "symbols": ["CompletionItem", "ShellComplete.format_completion"],
                        "evidence": "CompletionItem has value/help metadata, but built-in formats receive no separate display value.",
                    },
                    {
                        "file": "src/click/core.py",
                        "symbols": ["Command.shell_complete", "Parameter.shell_complete"],
                        "evidence": "command and parameter completion both produce CompletionItem values.",
                    },
                ],
                tests=["tests/test_shell_completion.py::test_completion_item_data", "tests/test_shell_completion.py::test_fish_format_completion_escapes_help", "tests/test_shell_completion.py::test_powershell_format_completion_escapes_help"],
                documentation=["docs/shell-completion.md::Custom Type Completion", "docs/faqs.md::Custom completions show the full value"],
                usefulness="Completion systems often need a readable label while inserting a canonical path, identifier, or qualified name.",
                overlap="CompletionItem.help already supplies an optional annotation, and shell-specific formatting currently controls display; a new field could duplicate or complicate that contract.",
                novelty="medium",
                manual=[
                    "Verify whether Bash, Fish, Zsh, and PowerShell can represent the distinction consistently.",
                    "Define escaping, fallback behavior, and whether custom shell adapters must support the field.",
                    "Compare with shell-native completion APIs and existing Click extensions.",
                ],
                criteria={"evidence": 3, "user_value": 2, "distinctness": 2, "feasibility": 2, "overlap_penalty": -1},
                audit={
                    "equivalent_functionality": "Partly yes: CompletionItem already has help metadata, and built-in shells can display it. Path/File completion also delegates display to the shell.",
                    "existing_api_or_extension": "Yes: custom ShellComplete subclasses can define a shell-specific protocol, and the FAQ explicitly directs display changes to the shell side.",
                    "meaningful_new_capability": "Potentially, but only for shells whose protocol supports distinct insertion and display text; it is not portable across Click's existing built-ins.",
                    "edge_cases_and_compatibility": "All four shell wire formats, escaping, custom completion classes, fallback to value, shell sorting, and the meaning of help must remain backward compatible.",
                    "disposition": "reject",
                },
            )
        )

    if has_evidence(
        files,
        {
            "src/click/core.py": ["class ParameterSource", "default_map", "get_parameter_source"],
            "tests/test_defaults.py": ["test_parameter_source", "default_map"],
            "docs/commands-and-groups.md": ["Context.default_map", "Parameter Source Priority"],
            "docs/prompts.md": ["configuration file"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="config-file-default-source",
                title="Explicit configuration-file source for parameter defaults",
                behavior=(
                    "Provide an opt-in configuration-file loading hook that maps values into "
                    "default_map, records a CONFIG_FILE parameter source, and preserves the "
                    "documented precedence of command line, prompt, environment, and defaults."
                ),
                source=[
                    {
                        "file": "src/click/core.py",
                        "symbols": ["Context.default_map", "ParameterSource", "Context.get_parameter_source"],
                        "evidence": "default_map is a mapping-based source and ParameterSource has no configuration-file member.",
                    },
                    {
                        "file": "src/click/types.py",
                        "symbols": ["Parameter.to_info_dict"],
                        "evidence": "parameter metadata already exposes defaults and could document the new source.",
                    },
                ],
                tests=["tests/test_defaults.py::test_parameter_source", "tests/test_context.py::test_parameter_source"],
                documentation=["docs/commands-and-groups.md::Parameter Source Priority", "docs/prompts.md::Dynamic Defaults for Prompts"],
                usefulness="Applications repeatedly implement config-file parsing and precedence glue around Click's default_map API.",
                overlap="default_map, envvar, prompt, and callback mechanisms already allow applications to implement configuration loading; Click intentionally has no file-format dependency today.",
                novelty="medium",
                manual=[
                    "Decide whether this belongs in Click core or an extension, and which file formats are acceptable.",
                    "Specify security, errors, nested groups, repeated options, type conversion, and source precedence.",
                    "Check whether adding a new ParameterSource enum member would be a compatibility concern.",
                ],
                criteria={"evidence": 3, "user_value": 3, "distinctness": 2, "feasibility": 1, "overlap_penalty": -2},
                audit={
                    "equivalent_functionality": "Yes at the value-loading level: default_map is already a first-class source, and the documentation explicitly says it can read values from a configuration file.",
                    "existing_api_or_extension": "Yes: applications parse a file themselves and pass the resulting mapping through Context.default_map; no file-format dependency is required.",
                    "meaningful_new_capability": "A core file loader would add convenience, but a new ParameterSource alone would not add loading behavior and would create an API/precedence burden.",
                    "edge_cases_and_compatibility": "Format dependencies, missing or malformed files, nested groups, repeated values, type conversion, secrets, precedence, and the ordering guarantees of ParameterSource.",
                    "disposition": "reject",
                },
            )
        )

    if has_evidence(
        files,
        {
            "src/click/core.py": ["def invoke(self, ctx: Context)", "return ctx.invoke(self.callback, **ctx.params)"],
            "tests/test_commands.py": ["def test_other_command_invoke", "runner.invoke"],
            "docs/advanced.md": ["## Callbacks and Eager Options", "callback"],
        },
    ):
        candidates.append(
            candidate(
                candidate_id="async-callback-invocation",
                title="Opt-in async callback invocation",
                behavior=(
                    "Add an explicit async entry point, such as an async command runner or "
                    "Context.invoke_async, that awaits coroutine callbacks while retaining "
                    "Click's parameter conversion, nested context, error, and exit semantics."
                ),
                source=[
                    {
                        "file": "src/click/core.py",
                        "symbols": ["Command.invoke", "Context.invoke"],
                        "evidence": "Command.invoke passes callbacks directly to the synchronous Context.invoke path; no coroutine detection or await path exists.",
                    }
                ],
                tests=["tests/test_commands.py::test_other_command_invoke", "tests/test_commands.py::test_other_command_forward"],
                documentation=["docs/advanced.md::Callbacks and Eager Options", "docs/complex.md::Calling Convention", "docs/api.md::Commands"],
                usefulness="Async CLI applications currently need an adapter around Click's synchronous runner, while callback parameter injection and Click error handling are useful to retain.",
                overlap="Users can call asyncio.run from a synchronous callback or wrap the whole Click command externally; neither path makes coroutine callbacks a Click-managed capability.",
                novelty="medium",
                manual=[
                    "Confirm that async support belongs in Click core rather than an integration package.",
                    "Define whether the API is async-only, how standalone exit behavior works, and how sync callbacks compose with async groups.",
                    "Test running-loop environments, nested commands, async generators, cancellation, close callbacks, and Python version support.",
                ],
                criteria={"evidence": 3, "user_value": 3, "distinctness": 3, "feasibility": 0, "overlap_penalty": -1},
                audit={
                    "equivalent_functionality": "No equivalent callback execution path exists in Click 8.5.1; the normal path invokes callbacks synchronously.",
                    "existing_api_or_extension": "Only an application-level wrapper such as asyncio.run can be used today. The inspected callback documentation and tests describe synchronous invocation.",
                    "meaningful_new_capability": "Yes, if deliberately opt-in: Click could preserve its parser/context/error machinery while awaiting user callbacks instead of returning an unawaited coroutine.",
                    "edge_cases_and_compatibility": "Event-loop ownership, already-running loops, sync/async mixed command trees, standalone exit codes, exception propagation, cleanup callbacks, cancellation, and Python support policy.",
                    "disposition": "keep",
                },
            )
        )

    additional_specs = [
        {
            "id": "plugin-command-discovery",
            "title": "First-class entry-point command discovery",
            "behavior": "Discover and register Group commands from installed package entry points with deterministic names and load errors.",
            "source": [{"file": "src/click/core.py", "symbols": ["CommandCollection", "Group"], "evidence": "Click can merge explicit sources but does not own package discovery."}],
            "tests": ["tests/test_commands.py", "tests/test_custom_classes.py"],
            "docs": ["docs/entry-points.md", "docs/extending-click.md"],
            "usefulness": "Plugin CLIs need a repeatable way to expose independently installed commands.",
            "overlap": "Entry-point loading and CommandCollection can be implemented by applications, and extending Group is documented.",
            "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 1, "overlap_penalty": -2},
            "equivalent": "The documented entry-point pattern and CommandCollection already cover composition; core discovery would mainly package application bootstrap code.",
            "scenario": "The missing convenience is automatic packaging integration, not command execution capability.", "feasibility": "Medium, but entry-point group naming, import failures, packaging tools, and lazy loading require policy outside Click.",
            "scope": "Reject; retain the documented entry-point and CommandCollection extension pattern.", "files": ["src/click/core.py", "tests/test_commands.py", "docs/entry-points.md"], "harbor": False, "risks": "Import-time side effects and nondeterministic plugin failures would become core behavior.",
        },
        {
            "id": "command-schema-export", "title": "Versioned machine-readable command schema export", "behavior": "Export a stable JSON schema for commands, parameters, types, defaults, and completion metadata.",
            "source": [{"file": "src/click/core.py", "symbols": ["Context.to_info_dict", "Command.to_info_dict"], "evidence": "Click already traverses command metadata into dictionaries."}],
            "tests": ["tests/test_info_dict.py"], "docs": ["docs/complex.md", "docs/api.md"], "usefulness": "Tooling could generate shell adapters or GUI forms from CLI metadata.",
            "overlap": "to_info_dict is the existing introspection API and applications can serialize or normalize it.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 2, "overlap_penalty": -2},
            "equivalent": "The public info-dictionary traversal already exposes command and parameter metadata; a JSON wrapper would not add runtime capability.", "scenario": "Consumers want a stable schema contract, but that is an API/versioning request around existing data.", "feasibility": "Medium, with schema versioning and custom object serialization as the hard parts.", "scope": "Reject as a serialization/documentation layer over to_info_dict.", "files": ["src/click/core.py", "tests/test_info_dict.py", "docs/complex.md"], "harbor": False, "risks": "Freezing internal metadata and exposing defaults or callbacks could create compatibility obligations.",
        },
        {
            "id": "structured-error-output", "title": "Built-in structured CLI error output", "behavior": "Offer an opt-in JSON error renderer preserving exception class, parameter, command path, usage, and exit code.",
            "source": [{"file": "src/click/exceptions.py", "symbols": ["ClickException", "UsageError", "BadParameter"], "evidence": "Errors already retain context and render through show()."}],
            "tests": ["tests/test_basic.py", "tests/test_exceptions/test_FileError.py"], "docs": ["docs/exceptions.md", "docs/advanced.md"], "usefulness": "Automation and IDEs benefit from machine-readable diagnostics.",
            "overlap": "Applications can subclass ClickException or intercept standalone_mode and serialize exception attributes.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 1, "overlap_penalty": -2},
            "equivalent": "Exception subclasses, show(), and standalone_mode=False already provide the data and interception points needed for an application renderer.", "scenario": "The missing part is a standardized wire contract, not an inability to obtain error information.", "feasibility": "Medium, but every exception and localization path would need a schema.", "scope": "Reject; keep rendering policy in the application or an integration package.", "files": ["src/click/exceptions.py", "tests/test_basic.py", "docs/exceptions.md"], "harbor": False, "risks": "A JSON contract would constrain future exception fields and break custom exception renderers.",
        },
        {
            "id": "atomic-file-output", "title": "Atomic output-file parameter mode", "behavior": "Add an opt-in File/Path mode that writes to a temporary sibling and atomically replaces the destination on successful command completion.",
            "source": [{"file": "src/click/types.py", "symbols": ["File", "Path"], "evidence": "File opens streams and Path validates filesystem values but neither owns commit semantics."}],
            "tests": ["tests/test_types/test_File.py", "tests/test_types/test_Path.py"], "docs": ["docs/handling-files.md", "docs/parameter-types.md"], "usefulness": "Commands generating configuration or artifacts need crash-safe replacement instead of truncating a destination early.",
            "overlap": "A custom ParamType, callback, or application context manager can already create a temporary file and replace it.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 3, "distinctness": 1, "feasibility": 1, "overlap_penalty": -2},
            "equivalent": "The required filesystem operations are available through Python and Click's custom type/context APIs; the proposed mode would be a policy wrapper.", "scenario": "Safe writes are useful, but ownership of commit timing, permissions, symlinks, and multiple outputs is application-specific.", "feasibility": "Low-to-medium because Windows replacement, permissions, cancellation, and command failure cleanup are subtle.", "scope": "Reject as a general File-mode feature; consider a separate focused library if demand is demonstrated.", "files": ["src/click/types.py", "tests/test_types/test_File.py", "docs/handling-files.md"], "harbor": False, "risks": "Changing when files become visible and how handles close could surprise existing commands.",
        },
        {
            "id": "mkdir-path-option", "title": "Create-missing-directories Path option", "behavior": "Add an opt-in Path/File flag that creates missing parent directories before opening an output path.",
            "source": [{"file": "src/click/types.py", "symbols": ["Path.convert", "File.convert"], "evidence": "Path validates and resolves paths while File handles opening."}],
            "tests": ["tests/test_types/test_Path.py", "tests/test_types/test_File.py"], "docs": ["docs/handling-files.md", "docs/parameter-types.md"], "usefulness": "Output-oriented CLIs commonly repeat mkdir-parent logic.",
            "overlap": "Callbacks and a custom ParamType can call pathlib.Path.mkdir before opening; Click intentionally separates validation from side effects.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 2, "overlap_penalty": -2},
            "equivalent": "A documented callback or custom type can perform the operation, so this is convenience rather than a new Click capability.", "scenario": "The desired behavior differs for input versus output, existing files, permissions, and dry-run modes.", "feasibility": "Medium, but side effects during parsing and race conditions make the API risky.", "scope": "Reject; do not add filesystem mutation to generic parameter conversion.", "files": ["src/click/types.py", "tests/test_types/test_Path.py", "docs/handling-files.md"], "harbor": False, "risks": "Parsing would mutate the filesystem before callbacks or validation complete.",
        },
        {
            "id": "async-shell-completion", "title": "Async shell-completion providers", "behavior": "Allow a completion provider to await network or filesystem work under an explicit completion event-loop policy.",
            "source": [{"file": "src/click/shell_completion.py", "symbols": ["ShellComplete.get_completions", "shell_complete"], "evidence": "Completion dispatch is synchronous and invokes ParamType/command completion methods directly."}],
            "tests": ["tests/test_shell_completion.py"], "docs": ["docs/shell-completion.md", "docs/extending-click.md"], "usefulness": "Remote or expensive completion sources could avoid blocking synchronous providers.",
            "overlap": "Custom ShellComplete or shell_complete methods can call an application-owned asyncio adapter; this also overlaps the async callback candidate.", "novelty": "medium", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 0, "overlap_penalty": -2},
            "equivalent": "An application can wrap a synchronous provider with asyncio.run, and the proposal shares event-loop policy with async command execution.", "scenario": "The gap is real for network completion, but shell completion processes have strict latency and protocol constraints.", "feasibility": "Low due to loop ownership, cancellation, timeouts, shell latency, and sync/async provider mixing.", "scope": "Reject as overlapping async infrastructure; do not split it from async callback support.", "files": ["src/click/shell_completion.py", "tests/test_shell_completion.py", "docs/shell-completion.md"], "harbor": False, "risks": "Completion hangs or leaked loops would affect every shell invocation.",
        },
        {
            "id": "completion-timeout", "title": "Completion provider timeout and cancellation policy", "behavior": "Give shell completion a bounded timeout and standard cancellation result for slow custom providers.",
            "source": [{"file": "src/click/shell_completion.py", "symbols": ["ShellComplete.get_completions", "ShellComplete.complete"], "evidence": "Providers are called without a timeout policy."}],
            "tests": ["tests/test_shell_completion.py"], "docs": ["docs/shell-completion.md", "docs/faqs.md"], "usefulness": "A slow provider can make interactive shells appear frozen.",
            "overlap": "Providers can implement their own cache/timeout, and shells impose their own process lifecycle; no Click API can safely stop arbitrary Python code.", "novelty": "medium", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 2, "feasibility": 0, "overlap_penalty": -2},
            "equivalent": "The call boundary is extensible but Python cannot safely preempt arbitrary provider code in-process; a timeout would require subprocess or async policy.", "scenario": "The need is valid, but a generic timeout cannot guarantee cancellation or preserve provider state.", "feasibility": "Low and coupled to the rejected async completion proposal.", "scope": "Reject; leave timeout ownership to provider/application or shell integration.", "files": ["src/click/shell_completion.py", "tests/test_shell_completion.py", "docs/shell-completion.md"], "harbor": False, "risks": "Partial results, leaked resources, and inconsistent shell behavior.",
        },
        {
            "id": "raw-argument-provenance", "title": "Public raw-token provenance for parsed parameters", "behavior": "Expose the exact argv token positions and spelling that produced each parsed parameter value.",
            "source": [{"file": "src/click/parser.py", "symbols": ["OptionParser", "ParsingState"], "evidence": "The parser tracks options and values internally but public parameter sources expose only source categories."}],
            "tests": ["tests/test_parser.py", "tests/test_options.py"], "docs": ["docs/options.md", "docs/commands-and-groups.md"], "usefulness": "Audit tools and diagnostics could point to the original flag or token rather than only the normalized parameter name.",
            "overlap": "ParameterSource and ctx.params expose normalized values/source categories; custom parser or wrapper code can inspect argv before invoking Click.", "novelty": "medium", "disposition": "revise", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 2, "feasibility": 1, "overlap_penalty": -1},
            "equivalent": "No public token-position API exists, but applications can preserve argv and correlate known option declarations; the need is narrower than a general parser rewrite.", "scenario": "Security/audit tooling needs to report whether `--flag=value`, a short cluster, envvar, or default supplied a value.", "feasibility": "Medium if limited to a read-only ParsedParameter metadata object; aliases, nargs, prompts, envvars, and resilient parsing complicate it.", "scope": "Revise: define a stable read-only provenance record without exposing parser internals.", "files": ["src/click/parser.py", "src/click/core.py", "tests/test_parser.py", "tests/test_options.py", "docs/options.md"], "harbor": False, "risks": "Token positions may be unavailable for envvars/defaults and can expose secrets from argv.",
        },
        {
            "id": "command-timeout-runner", "title": "Timeout-aware command invocation", "behavior": "Provide an opt-in runner that aborts a command after a deadline and reports a Click-managed timeout error.",
            "source": [{"file": "src/click/core.py", "symbols": ["Command.main", "Context.invoke"], "evidence": "Command callbacks execute in the caller thread without deadline management."}],
            "tests": ["tests/test_commands.py", "tests/test_testing.py"], "docs": ["docs/commands-and-groups.md", "docs/testing.md"], "usefulness": "Tests and service wrappers need bounded execution for commands that may block.",
            "overlap": "Applications can enforce subprocess or async timeouts; Python cannot safely interrupt arbitrary synchronous callbacks in a thread.", "novelty": "medium", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 2, "feasibility": 0, "overlap_penalty": -1},
            "equivalent": "A safe timeout requires an external process or cooperative async code, neither of which can be transparently added around arbitrary Click callbacks.", "scenario": "The use case is legitimate but belongs in the hosting runtime or test harness rather than Click's command semantics.", "feasibility": "Low because timeout, cleanup, signals, threads, and exit behavior cannot be made safe generically.", "scope": "Reject; document subprocess/cooperative cancellation patterns if needed.", "files": ["src/click/core.py", "tests/test_commands.py", "tests/test_testing.py"], "harbor": False, "risks": "Interrupted callbacks could corrupt files, locks, or application state.",
        },
        {
            "id": "signal-lifecycle-hooks", "title": "Scoped signal lifecycle hooks for commands", "behavior": "Install opt-in pre-callback and cancellation hooks that translate selected OS signals into Click cleanup and exit behavior.",
            "source": [{"file": "src/click/core.py", "symbols": ["Context.call_on_close", "Command.main"], "evidence": "Click has cleanup and abort handling but no command-scoped signal registration API."}],
            "tests": ["tests/test_abort_interrupt.py", "tests/test_context.py"], "docs": ["docs/exceptions.md", "docs/advanced.md"], "usefulness": "Long-running commands need coordinated cancellation and cleanup.",
            "overlap": "Applications can use signal.signal, Context.call_on_close, and Abort; middleware and async proposals also overlap lifecycle ownership.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 0, "overlap_penalty": -2},
            "equivalent": "The standard signal module plus Click's cleanup hooks provide the primitives; Click cannot choose application-wide signal ownership safely.", "scenario": "The desired composition is useful but conflicts with existing signal handlers, threads, and nested invocations.", "feasibility": "Low due to process-global signal state and platform differences.", "scope": "Reject as an application lifecycle concern.", "files": ["src/click/core.py", "tests/test_abort_interrupt.py", "docs/exceptions.md"], "harbor": False, "risks": "Overwriting handlers or handling signals in non-main threads would be breaking and unsafe.",
        },
        {
            "id": "progress-rate-callback", "title": "Progress-bar rate callback", "behavior": "Expose a documented callback or metric object for processed count, elapsed time, rate, and ETA updates.",
            "source": [{"file": "src/click/_termui_impl.py", "symbols": ["ProgressBar.update", "ProgressBar.eta"], "evidence": "The implementation computes timing and ETA internally but does not publish metrics."}],
            "tests": ["tests/test_termui.py"], "docs": ["docs/utils.md", "docs/api.md"], "usefulness": "Applications may want metrics or structured logs alongside the terminal display.",
            "overlap": "ProgressBar is subclassable and users can wrap iteration or use a separate metrics library; this does not add terminal capability.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 1, "overlap_penalty": -2},
            "equivalent": "Subclassing or wrapping ProgressBar already exposes update points, so a callback would be an observability convenience.", "scenario": "Structured progress metrics are useful but are not a missing user-facing Click behavior.", "feasibility": "Medium, with callback frequency and exception semantics to define.", "scope": "Reject as an observability wrapper rather than a core feature.", "files": ["src/click/_termui_impl.py", "tests/test_termui.py", "docs/utils.md"], "harbor": False, "risks": "Callbacks could slow rendering or fail commands unexpectedly.",
        },
        {
            "id": "progress-cancellation", "title": "Progress-bar cancellation protocol", "behavior": "Allow a progress bar to stop iteration through a documented cancellation predicate or token.",
            "source": [{"file": "src/click/_termui_impl.py", "symbols": ["ProgressBar.__iter__", "ProgressBar.update"], "evidence": "Iteration owns the source loop and currently yields until the iterable ends."}],
            "tests": ["tests/test_termui.py"], "docs": ["docs/utils.md"], "usefulness": "Interactive jobs may need a cooperative stop without raising an unrelated exception from the callback.",
            "overlap": "The iterable can already stop itself or raise an application-defined exception; signal and timeout policy are external concerns.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 1, "overlap_penalty": -2},
            "equivalent": "Cancellation belongs to the iterable or application control flow; the progress display does not own the work source.", "scenario": "A progress bar cannot safely decide whether stopping is valid or how resources should close.", "feasibility": "Medium but semantically ambiguous for context-manager cleanup and partial results.", "scope": "Reject; keep cancellation in the producer/application.", "files": ["src/click/_termui_impl.py", "tests/test_termui.py", "docs/utils.md"], "harbor": False, "risks": "Silent partial completion could be mistaken for success.",
        },
        {
            "id": "prompt-history-provider", "title": "Prompt history and persistent default provider", "behavior": "Add a first-class history-backed prompt provider that supplies prior values and persists them across invocations.",
            "source": [{"file": "src/click/termui.py", "symbols": ["prompt", "confirm"], "evidence": "Prompt reads a value and applies conversion but has no history store."}],
            "tests": ["tests/test_utils/test_prompt.py"], "docs": ["docs/prompts.md", "docs/utils.md"], "usefulness": "Interactive tools often want repeatable values without retyping.",
            "overlap": "prompt default, value_proc, and application-managed readline/history can implement this; persistence format and privacy are outside Click.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 1, "overlap_penalty": -2},
            "equivalent": "The prompt API already accepts a dynamic default and conversion callback; persistent history is an application policy.", "scenario": "The feature would need storage, redaction, locking, and terminal backend policy rather than Click parsing.", "feasibility": "Low-to-medium with security and platform-specific readline behavior.", "scope": "Reject; do not make prompt persistence a Click core responsibility.", "files": ["src/click/termui.py", "tests/test_utils/test_prompt.py", "docs/prompts.md"], "harbor": False, "risks": "Secrets could be persisted accidentally and concurrent processes could corrupt history.",
        },
        {
            "id": "style-theme-registry", "title": "Named terminal style theme registry", "behavior": "Register reusable named color/style themes and select them consistently for echo, prompts, help, and progress output.",
            "source": [{"file": "src/click/utils.py", "symbols": ["style", "echo"], "evidence": "Style is a direct formatting helper with explicit keyword attributes."}],
            "tests": ["tests/test_utils/test_style.py", "tests/test_utils/test_echo.py"], "docs": ["docs/utils.md", "docs/documentation.md"], "usefulness": "Large CLIs repeat style choices across commands and output surfaces.",
            "overlap": "Applications can define style helper functions or use custom HelpFormatter; this is presentation configuration rather than command capability.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 1, "distinctness": 1, "feasibility": 1, "overlap_penalty": -2},
            "equivalent": "A small application helper already supplies named styles, and output APIs accept explicit styling.", "scenario": "The benefit is consistency/convenience, not functionality unavailable through Click APIs.", "feasibility": "Medium but would need color capability, inheritance, and precedence rules.", "scope": "Reject as cosmetic/configuration work.", "files": ["src/click/utils.py", "tests/test_utils/test_style.py", "docs/utils.md"], "harbor": False, "risks": "Theme globals could leak across commands and break existing explicit colors.",
        },
        {
            "id": "output-encoding-policy", "title": "Per-command output encoding and error policy", "behavior": "Configure output encoding and decoding-error handling as command or Context policy rather than relying on the process streams.",
            "source": [{"file": "src/click/_compat.py", "symbols": ["get_text_stream", "_NonClosingTextIOWrapper"], "evidence": "Click normalizes text streams but does not expose command-level encoding policy."}],
            "tests": ["tests/test_utils/test_echo.py", "tests/test_testing.py"], "docs": ["docs/unicode-support.md", "docs/testing.md"], "usefulness": "Commands processing mixed encodings need deterministic output behavior in services and tests.",
            "overlap": "Applications can wrap streams or set environment/locale policy; CliRunner already controls isolated streams and charset behavior.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 1, "feasibility": 1, "overlap_penalty": -2},
            "equivalent": "The public stream and testing hooks already allow replacement/wrapping, so a command policy would mostly be a wrapper.", "scenario": "Encoding is process/stream state and changing it per nested command risks corrupting shared output.", "feasibility": "Low-to-medium because stdout/stderr, pager, subprocess, and Windows console paths differ.", "scope": "Reject; retain stream-level configuration.", "files": ["src/click/_compat.py", "tests/test_utils/test_echo.py", "docs/unicode-support.md"], "harbor": False, "risks": "Nested commands could fight over stream wrappers and error handling.",
        },
        {
            "id": "help-section-registration", "title": "Declarative help-section registration API", "behavior": "Let extensions add named help sections and entries without replacing HelpFormatter or overriding format_help.",
            "source": [{"file": "src/click/formatting.py", "symbols": ["HelpFormatter", "HelpFormatter.section"], "evidence": "HelpFormatter already provides section and definition-list primitives."}],
            "tests": ["tests/test_formatting.py", "tests/test_commands.py"], "docs": ["docs/documentation.md", "docs/extending-click.md"], "usefulness": "Extensions could add plugin or environment sections to help consistently.",
            "overlap": "formatter_class, HelpFormatter subclassing, command.format_help, and custom decorators already provide registration points.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 1, "distinctness": 1, "feasibility": 2, "overlap_penalty": -2},
            "equivalent": "The documented formatter extension seam can add sections; a registration API would duplicate it and risk ordering ambiguity.", "scenario": "The request is API ergonomics for a formatting customization, not a missing command behavior.", "feasibility": "Medium but inheritance and ordering would be difficult to standardize.", "scope": "Reject as an extension wrapper/cosmetic change.", "files": ["src/click/formatting.py", "tests/test_formatting.py", "docs/documentation.md"], "harbor": False, "risks": "Third-party formatters could receive duplicate sections or incompatible metadata.",
        },
        {
            "id": "parameter-validation-phase-hook", "title": "Explicit post-parse validation phase hook", "behavior": "Run a command-level validation hook after all parameter values are available but before the callback executes.",
            "source": [{"file": "src/click/core.py", "symbols": ["Command.invoke", "Context.params"], "evidence": "Values are parsed before callback invocation but no dedicated validation phase exists."}],
            "tests": ["tests/test_commands.py", "tests/test_options.py"], "docs": ["docs/advanced.md", "docs/options.md"], "usefulness": "Cross-parameter validation could run in one predictable phase.",
            "overlap": "A callback or the declarative constraints candidate can already validate after parsing; a hook is a narrower duplicate of that feature.", "novelty": "low", "disposition": "reject", "criteria": {"evidence": 3, "user_value": 2, "distinctness": 0, "feasibility": 2, "overlap_penalty": -3},
            "equivalent": "This is a wrapper around command callbacks and directly overlaps declarative parameter constraints.", "scenario": "No independent capability remains once constraints have a defined validation phase.", "feasibility": "Medium technically, but it would create competing validation order semantics.", "scope": "Reject and incorporate phase ordering into the constraints design only.", "files": ["src/click/core.py", "tests/test_commands.py", "docs/advanced.md"], "harbor": False, "risks": "Duplicate validation and callback side effects could change error ordering.",
        },
    ]
    for spec in additional_specs:
        candidates.append(
            candidate(
                candidate_id=spec["id"], title=spec["title"], behavior=spec["behavior"],
                source=spec["source"], tests=spec["tests"], documentation=spec["docs"],
                usefulness=spec["usefulness"], overlap=spec["overlap"], novelty=spec["novelty"],
                manual=["Manually compare the proposed scope with Click's documented extension patterns and ecosystem packages.", "Confirm whether the stated user scenario can be supported without changing existing Click semantics."],
                criteria=spec["criteria"],
                audit={"equivalent_functionality": spec["equivalent"], "existing_api_or_extension": spec["overlap"], "meaningful_new_capability": spec["scenario"], "edge_cases_and_compatibility": spec["risks"], "disposition": spec["disposition"]},
            )
        )

    second_stage = {
        "annotation-driven-parameter-types": {
            "equivalent_or_partial_behavior": "Click already accepts explicit type=, infers from defaults, and supports custom decorators and ParamType subclasses. Reading annotations would automate declaration, but would not add a conversion primitive.",
            "unmet_user_scenario": "A typed callback currently receives raw CLI strings unless the author repeats type metadata; however, a custom decorator can already inspect annotations and pass type=.",
            "implementation_feasibility": "Medium-to-low: typing forms and decorator ordering are manageable, but unions, Annotated, forward references, containers, defaults, completion, and Python-version differences make the scope large.",
            "standard_library_capabilities": "inspect.signature and typing.get_type_hints/get_origin/get_args can read annotations, but the standard library provides no Click parameter mapping or CLI conversion policy.",
            "minimal_scope": "Reject for Harbor as proposed. A future experiment would need to support only a documented subset, such as scalar int/float/bool/str annotations, behind an opt-in decorator.",
            "modification_files": ["src/click/decorators.py", "src/click/types.py", "tests/test_types/test_convert_type.py", "tests/test_command_decorators.py", "docs/parameter-types.md"],
            "harbor_suitable": False,
            "unresolved_risks": "This is primarily a convenience wrapper over existing APIs and could become a competing annotation framework rather than a core Click capability.",
            "final_disposition": "reject",
        },
        "command-execution-middleware": {
            "equivalent_or_partial_behavior": "Context.invoke, custom Command subclasses, decorators, pass_context/pass_obj, call_on_close, and with_resource cover invocation, injection, and cleanup pieces.",
            "unmet_user_scenario": "A library author cannot install one documented observer around every nested command without wrapping each callback or replacing Command/Group classes; tracing and authorization are plausible examples.",
            "implementation_feasibility": "Low-to-medium: the call path is centralized, but hook ordering across groups, chain mode, forwarded commands, errors, exits, and async execution is a major semantic design problem.",
            "standard_library_capabilities": "contextlib.ExitStack and ContextDecorator support scoped cleanup and wrappers, but neither supplies Click's nested command lifecycle semantics.",
            "minimal_scope": "Reject for Harbor as currently framed. A defensible future scope would be observation-only hooks on one explicit Command/Context object, with no result replacement or global middleware.",
            "modification_files": ["src/click/core.py", "tests/test_context.py", "tests/test_commands.py", "docs/advanced.md", "docs/extending-click.md"],
            "harbor_suitable": False,
            "unresolved_risks": "The proposed hooks may duplicate decorators/subclassing and create surprising double invocation or cleanup behavior.",
            "final_disposition": "reject",
        },
        "declarative-parameter-constraints": {
            "equivalent_or_partial_behavior": "Callbacks and same-name feature-switch groups provide partial validation, but Click has no general cross-parameter constraint model. Cloup is documented as a third-party package adding constraints.",
            "unmet_user_scenario": "A CLI requiring exactly one of --json/--yaml and requiring --output when --input is absent needs repeated callback/state logic and custom error ordering today.",
            "implementation_feasibility": "Medium: constraints can run after parsing, but precedence, prompts, envvars, defaults, eager callbacks, resilient parsing, and help/introspection need explicit rules.",
            "standard_library_capabilities": "The standard library has no declarative CLI constraint engine; validation would remain a Click-specific parameter-resolution feature.",
            "minimal_scope": "Add opt-in mutually-exclusive and required-together constraints with deterministic UsageError messages; defer arbitrary boolean expressions and help redesign.",
            "modification_files": ["src/click/core.py", "src/click/exceptions.py", "tests/test_options.py", "tests/test_context.py", "docs/options.md", "docs/advanced.md"],
            "harbor_suitable": True,
            "unresolved_risks": "Potential overlap with Cloup and compatibility questions around callbacks that mutate ctx.params.",
            "final_disposition": "keep",
        },
        "progressbar-unknown-length": {
            "equivalent_or_partial_behavior": "ProgressBar.format_bar already renders an animated indeterminate bar for length=None; show_pos exposes a count and show_percent defaults off. The missing behavior is not a general indeterminate bar.",
            "unmet_user_scenario": "Only a narrow elapsed-time/rate display for unknown totals remains unsupported; the original proposal does not isolate that need.",
            "implementation_feasibility": "Medium, but the behavior is already substantially present and the remaining addition is incremental.",
            "minimal_scope": "Reject; do not create a Harbor task from the broad proposal.",
            "modification_files": ["src/click/_termui_impl.py", "src/click/termui.py", "tests/test_termui.py", "docs/utils.md"],
            "harbor_suitable": False,
            "unresolved_risks": "Would duplicate or alter existing animation, non-TTY behavior, update thresholds, and custom templates.",
            "final_disposition": "reject",
        },
        "pty-cli-runner": {
            "equivalent_or_partial_behavior": "CliRunner supports sys/fd capture, input, env, color, terminal width, and isolation, but does not allocate a real terminal device.",
            "unmet_user_scenario": "Tests for progress redraw, isatty branches, interactive terminal sizing, and signal/line-discipline behavior cannot be faithful with BytesIO or fd redirection alone.",
            "implementation_feasibility": "Low for portable core support: Unix pty/os.openpty are available, but Windows, teardown, signals, resize, deadlocks, and optional dependencies are substantial.",
            "standard_library_capabilities": "Unix Python exposes pty.openpty/pty.fork, os.openpty, selectors, and terminal process-group calls; the pty module is unavailable on Windows.",
            "minimal_scope": "Revise before Harbor: define an optional Unix-only PTY backend with explicit timeout/cleanup semantics, leaving current sys/fd modes unchanged.",
            "modification_files": ["src/click/testing.py", "tests/test_testing.py", "docs/testing.md", "pyproject.toml"],
            "harbor_suitable": False,
            "unresolved_risks": "Cross-platform support and test-runner hangs make an unbounded implementation unsafe for an automated task.",
            "final_disposition": "revise",
        },
        "async-callback-invocation": {
            "equivalent_or_partial_behavior": "Command.invoke and Context.invoke call callbacks synchronously. An async callback returns an unawaited coroutine; asyncio.run or asyncio.Runner can wrap an application externally but is not Click-managed.",
            "unmet_user_scenario": "An async CLI needs Click parsing, nested contexts, parameter injection, cleanup, and Click error/exit handling while awaiting callbacks; today it must build an external adapter and risks unawaited coroutines.",
            "implementation_feasibility": "Low-to-medium: asyncio.run/Runner and inspect.iscoroutinefunction exist, but running-loop ownership, nested commands, mixed sync/async trees, cancellation, exit handling, and cleanup are difficult.",
            "standard_library_capabilities": "asyncio.run/Runner can own a loop, asyncio.get_running_loop detects an existing loop, and inspect.iscoroutinefunction identifies callbacks; none resolves nested Click invocation policy.",
            "minimal_scope": "Revise before Harbor: an explicit async entry point only, with one event-loop policy, coroutine callbacks, sync callback compatibility, nested Command invocation, and focused cleanup/error tests.",
            "modification_files": ["src/click/core.py", "src/click/testing.py", "tests/test_commands.py", "tests/test_context.py", "tests/test_testing.py", "docs/advanced.md", "docs/testing.md"],
            "harbor_suitable": False,
            "unresolved_risks": "Adding an async API can imply broad support guarantees and may conflict with applications that already own an event loop.",
            "final_disposition": "revise",
        },
        "completion-display-value": {
            "equivalent_or_partial_behavior": "CompletionItem.help already carries display metadata, built-in shells format it, and Path/File completion delegates display to the shell.",
            "unmet_user_scenario": "A portable separate insertion/display value is not available, but the FAQ explicitly directs shell-side customization and custom ShellComplete classes can define a protocol.",
            "implementation_feasibility": "Low-to-medium because all four wire formats and custom shell implementations would need a compatible contract.",
            "minimal_scope": "Reject; the proposal is protocol/cosmetic work and relies on shell capabilities rather than a Click-wide capability.",
            "modification_files": ["src/click/shell_completion.py", "tests/test_shell_completion.py", "docs/shell-completion.md", "docs/faqs.md"],
            "harbor_suitable": False,
            "unresolved_risks": "Could duplicate help metadata and break custom completion formatters.",
            "final_disposition": "reject",
        },
        "config-file-default-source": {
            "equivalent_or_partial_behavior": "default_map is already the documented mapping source for configuration-file values, and applications can parse files before invoking Click.",
            "unmet_user_scenario": "The missing piece is convenience file parsing, not a Click parameter-resolution capability.",
            "implementation_feasibility": "Low for core because format, dependency, security, and precedence policy are product choices outside Click's current scope.",
            "minimal_scope": "Reject; no core Harbor task.",
            "modification_files": ["src/click/core.py", "tests/test_defaults.py", "docs/commands-and-groups.md"],
            "harbor_suitable": False,
            "unresolved_risks": "A new ParameterSource would add API complexity without solving file loading.",
            "final_disposition": "reject",
        },
        "group-command-aliases": {
            "equivalent_or_partial_behavior": "The documented AliasedGroup extension overrides get_command and resolve_command and the repository includes an aliases example.",
            "unmet_user_scenario": "Only boilerplate reduction remains; command alias semantics are already expressible.",
            "implementation_feasibility": "Medium, but exact/prefix collisions, help, completion, lazy loading, CommandCollection, and canonical names require policy.",
            "minimal_scope": "Reject; this is packaging an established extension pattern.",
            "modification_files": ["src/click/core.py", "tests/test_commands.py", "docs/extending-click.md", "examples/aliases"],
            "harbor_suitable": False,
            "unresolved_risks": "Core behavior could conflict with custom Group subclasses and existing aliases.",
            "final_disposition": "reject",
        },
        "deprecation-replacement-metadata": {
            "equivalent_or_partial_behavior": "deprecated accepts a custom string and exposes it in help, warnings, and info dictionaries; that string can already name a replacement.",
            "unmet_user_scenario": "External tooling cannot rely on structured replacement fields, but adding one would mostly formalize a message convention.",
            "implementation_feasibility": "Medium technically, low product value for core.",
            "minimal_scope": "Reject as a minor metadata variation rather than a meaningful capability.",
            "modification_files": ["src/click/core.py", "tests/test_commands.py", "tests/test_options.py", "docs/commands-and-groups.md"],
            "harbor_suitable": False,
            "unresolved_risks": "Localization and compatibility with existing free-form strings would complicate the API.",
            "final_disposition": "reject",
        },
    }
    for spec in additional_specs:
        second_stage[spec["id"]] = {
            "equivalent_or_partial_behavior": spec["equivalent"],
            "unmet_user_scenario": spec["scenario"],
            "implementation_feasibility": spec["feasibility"],
            "standard_library_capabilities": "The relevant Python standard-library primitives are available, but they do not define Click's public lifecycle, serialization, terminal, or policy semantics.",
            "minimal_scope": spec["scope"],
            "modification_files": spec["files"],
            "harbor_suitable": spec["harbor"],
            "unresolved_risks": spec["risks"],
            "final_disposition": spec["disposition"],
        }
    for item in candidates:
        item["second_stage_audit"] = second_stage[item["id"]]
        item["audit"]["disposition"] = second_stage[item["id"]]["final_disposition"]
        if item["id"] in {"annotation-driven-parameter-types", "command-execution-middleware"}:
            item["novelty_confidence"] = "low"
        elif item["id"] == "declarative-parameter-constraints":
            item["novelty_confidence"] = "medium"
        elif item["id"] == "pty-cli-runner":
            item["novelty_confidence"] = "high"
        elif item["id"] == "async-callback-invocation":
            item["novelty_confidence"] = "medium"

    candidates.sort(key=lambda item: (-item["ranking"]["score"], item["id"]))
    for rank, item in enumerate(candidates, start=1):
        item["ranking"]["rank"] = rank
    return candidates


def discover_candidates(
    analysis: dict[str, Any],
    discovery: dict[str, Any],
    files: dict[str, str],
) -> list[dict[str, Any]]:
    """Return only proposals ready for an independent feature task."""
    survivors = [
        item
        for item in discover_all_candidates(analysis, discovery, files)
        if item["audit"]["disposition"] == "keep"
    ]
    for rank, item in enumerate(survivors, start=1):
        item["ranking"]["rank"] = rank
    return survivors


def build_markdown(report: dict[str, Any]) -> str:
    """Render a human-reviewable companion report."""
    lines = [
        "# BenchForge candidate feature review",
        "",
        f"Repository: `{report['repository']}`  ",
        f"Release: `{report['release']}`  ",
        f"Base commit: `{report['base_commit']}`",
        "",
        "This report is an evidence-backed audit, not a claim that any candidate is definitely novel. "
        "Only `keep` candidates are recommended for an independent task; `revise` candidates remain "
        "in the review queue and all candidates require the listed manual verification.",
        "",
        f"Discovery totals: {report.get('initial_proposal_count', len(report.get('initial_proposals', [])))} proposals, {report.get('survivor_count', len(report.get('candidates', [])))} keep, "
        f"{report.get('revision_count', 0)} revise, {report.get('rejected_count', 0)} reject.",
        f"Automated classification: {report.get('automated_candidate_count', 0)} potential features, "
        f"{len(report.get('maintenance_suggestions', []))} maintenance suggestions, "
        f"{len(report.get('false_positives', []))} false positives.",
        "",
        "## Ranking criteria",
        "",
        "Score = evidence (0–3) + user value (0–3) + distinctness (0–3) + feasibility (0–2) "
        "+ overlap penalty (0 to −3). Higher scores rank first.",
        "",
    ]
    for item in report["candidates"]:
        ranking = item["ranking"]
        lines.extend(
            [
                f"## {ranking['rank']}. {item['title']}",
                "",
                f"**ID:** `{item['id']}`  ",
                f"**Score:** {ranking['score']}  ",
                f"**Novelty confidence:** {item['novelty_confidence']} (manual review required)",
                f"**Audit disposition:** {item['audit']['disposition']}",
                "",
                f"**Proposed behavior:** {item['proposed_behavior']}",
                "",
                f"**Why useful:** {item['why_useful']}",
                "",
                f"**Existing overlap:** {item['existing_functionality_overlap']}",
                "",
                "### Critical audit",
                "",
                f"1. **Equivalent functionality already exists?** {item['audit']['equivalent_functionality']}",
                f"2. **Existing API or documented extension?** {item['audit']['existing_api_or_extension']}",
                f"3. **Meaningful new capability?** {item['audit']['meaningful_new_capability']}",
                f"4. **Edge cases and compatibility risks:** {item['audit']['edge_cases_and_compatibility']}",
                f"5. **Recommendation:** {item['audit']['disposition']}",
                "",
                "### Second-stage novelty and feasibility audit",
                "",
                f"- **Equivalent or partial behavior:** {item['second_stage_audit']['equivalent_or_partial_behavior']}",
                f"- **Concrete unmet scenario:** {item['second_stage_audit']['unmet_user_scenario']}",
                f"- **Implementation feasibility:** {item['second_stage_audit']['implementation_feasibility']}",
                f"- **Standard-library capability check:** {item['second_stage_audit'].get('standard_library_capabilities', 'Not recorded.')}",
                f"- **Minimal scope:** {item['second_stage_audit']['minimal_scope']}",
                f"- **Files to modify:** {', '.join(item['second_stage_audit']['modification_files'])}",
                f"- **Suitable for automated Harbor task:** {item['second_stage_audit']['harbor_suitable']}",
                f"- **Unresolved risks:** {item['second_stage_audit']['unresolved_risks']}",
                "",
                "### Evidence inspected",
                "",
            ]
        )
        for source in item["evidence"]["source_files_and_symbols"]:
            lines.append(f"- `{source['file']}` — `{', '.join(source['symbols'])}`: {source['evidence']}")
        for path in item["evidence"]["tests_inspected"]:
            lines.append(f"- Test: `{path}`")
        for path in item["evidence"]["documentation_inspected"]:
            lines.append(f"- Documentation: `{path}`")
        lines.extend(["", "### Manual verification still required", ""])
        lines.extend(f"- {question}" for question in item["manual_verification_required"])
        lines.extend(["", f"**Ranking detail:** `{ranking['criteria']}`", ""])

    review_queue = [
        item
        for item in report.get("review_queue", [])
    ]
    lines.extend(["## Candidates requiring revision before task generation", ""])
    for item in review_queue:
        audit = item["audit"]
        second = item["second_stage_audit"]
        lines.extend(
            [
                f"### {item['title']}",
                "",
                f"**Novelty confidence:** {item['novelty_confidence']}  ",
                f"**Decision:** {audit['disposition']}",
                f"**Why considered:** {item['proposed_behavior']}",
                f"**Equivalent functionality:** {audit['equivalent_functionality']}",
                f"**Existing API or extension:** {audit['existing_api_or_extension']}",
                f"**Meaningful new capability:** {audit['meaningful_new_capability']}",
                f"**Implementation feasibility:** {second['implementation_feasibility']}",
                f"**Standard-library capability check:** {second.get('standard_library_capabilities', 'Not recorded.')}",
                f"**Minimal scope:** {second['minimal_scope']}",
                f"**Files to modify:** {', '.join(second['modification_files'])}",
                f"**Suitable for automated Harbor task:** {second['harbor_suitable']}",
                f"**Unresolved risks:** {second['unresolved_risks']}",
                "",
                "**Evidence:**",
            ]
        )
        for source in item["evidence"]["source_files_and_symbols"]:
            lines.append(f"- `{source['file']}` — `{', '.join(source['symbols'])}`: {source['evidence']}")
        for path in item["evidence"]["tests_inspected"]:
            lines.append(f"- Test: `{path}`")
        for path in item["evidence"]["documentation_inspected"]:
            lines.append(f"- Documentation: `{path}`")
        lines.extend(["", "**Manual verification:**"])
        lines.extend(f"- {question}" for question in item["manual_verification_required"])
        lines.append("")

    rejected = [
        item
        for item in report["initial_proposals"]
        if item["audit"]["disposition"] == "reject"
    ]
    lines.extend(["## Rejected proposals from the initial discovery set", ""])
    for item in rejected:
        audit = item["audit"]
        lines.extend(
            [
                f"### {item['title']}",
                "",
                f"**Why considered:** {item['proposed_behavior']}",
                f"**Equivalent functionality:** {audit['equivalent_functionality']}",
                f"**Existing API or extension:** {audit['existing_api_or_extension']}",
                f"**Meaningful new capability:** {audit['meaningful_new_capability']}",
                f"**Risks:** {audit['edge_cases_and_compatibility']}",
                f"**Second-stage feasibility:** {item['second_stage_audit']['implementation_feasibility']}",
                f"**Second-stage scope:** {item['second_stage_audit']['minimal_scope']}",
                f"**Second-stage unresolved risks:** {item['second_stage_audit']['unresolved_risks']}",
                f"**Decision:** {audit['disposition']}",
                "",
                "**Evidence:**",
            ]
        )
        for source in item["evidence"]["source_files_and_symbols"]:
            lines.append(f"- `{source['file']}` — `{', '.join(source['symbols'])}`: {source['evidence']}")
        for path in item["evidence"]["tests_inspected"]:
            lines.append(f"- Test: `{path}`")
        for path in item["evidence"]["documentation_inspected"]:
            lines.append(f"- Documentation: `{path}`")
        lines.append("")

    lines.extend(
        [
            "## Automated repository-derived observations",
            "",
            "The following observations are derived from measured public-symbol coverage gaps. "
            "They are classified separately from feature hypotheses and are excluded from task generation. "
            "Automated novelty verification remains false.",
            "",
        ]
    )
    for item in report.get("automated_observations", []):
        lines.extend(
            [
                f"### {item['title']}",
                "",
                f"**Rank:** {item['ranking']['rank']}  ",
                f"**Score:** {item['ranking']['score']}  ",
                f"**Classification:** {item['automation']['classification']}  ",
                f"**Feature candidate:** {item['automation']['feature_candidate']}",
                f"**Novelty verified automatically:** {item['automation']['novelty_verified']}",
                f"**Behavior hypothesis:** {item['proposed_behavior']}",
                f"**Evidence validation missing:** {item['automation']['evidence_missing'] or 'none'}",
                "",
            ]
        )
    lines.extend(
        [
            "## Explicit exclusions",
            "",
            "- `Context.to_info_dict` and parameter metadata export: already implemented and tested.",
            "- Environment variables, `default_map`, prompts, and parameter-source inspection: already implemented.",
            "- Built-in Bash, Zsh, Fish, and PowerShell completion: already implemented.",
            "- AST-only unmatched names, bug fixes, duplicates, and vague requests: excluded without concrete source/documentation evidence.",
            "",
        ]
    )
    return "\n".join(lines)


def generate() -> tuple[dict[str, Any], str]:
    """Generate both report formats without modifying the Click checkout."""
    analysis = read_json(ANALYSIS)
    discovery = read_json(DISCOVERY)
    files = load_repository_files()
    all_candidates = discover_all_candidates(analysis, discovery, files)
    automated_observations = discover_automated_candidates(analysis, discovery, files)
    automated_candidates = [
        item for item in automated_observations if item["automation"]["feature_candidate"]
    ]
    maintenance_suggestions = [
        item for item in automated_observations
        if item["automation"]["classification"] in {
            "Missing test / test coverage improvement",
            "Documentation improvement",
            "Refactoring or maintenance",
        }
    ]
    false_positives = [
        item for item in automated_observations
        if item["automation"]["classification"] == "False positive"
    ]
    candidates = [
        item
        for item in all_candidates
        if item["audit"]["disposition"] == "keep"
    ]
    candidates.sort(key=lambda item: (-item["ranking"]["score"], item["id"]))
    for rank, item in enumerate(candidates, start=1):
        item["ranking"]["rank"] = rank
    report = {
        "repository": analysis.get("repository"),
        "release": analysis.get("release"),
        "base_commit": analysis.get("base_commit"),
        "method": "report-guided AST evidence plus direct source, test, and documentation inspection",
        "automation_boundary": {
            "automated_candidate_discovery": "coverage-gap hypotheses derived from repository analysis and discovery reports",
            "automated_novelty_verification": False,
            "human_reviewed_click_audit": True,
        },
        "ranking_criteria": {
            "evidence": "0-3: concrete support in source, tests, and docs",
            "user_value": "0-3: likely usefulness to Click users",
            "distinctness": "0-3: separation from existing APIs",
            "feasibility": "0-2: bounded implementation scope",
            "overlap_penalty": "0 to -3: existing functionality or ecosystem overlap",
        },
        "candidates": candidates,
        "automated_candidates": automated_candidates,
        "automated_observations": automated_observations,
        "maintenance_suggestions": maintenance_suggestions,
        "false_positives": false_positives,
        "automated_observation_count": len(automated_observations),
        "automated_candidate_count": len(automated_candidates),
        "automated_evidence_validation": {
            item["id"]: item["automation"]["evidence_missing"]
            for item in automated_observations
        },
        "review_queue": [
            item for item in all_candidates if item["audit"]["disposition"] == "revise"
        ],
        "initial_proposals": all_candidates,
        "initial_proposal_count": len(all_candidates),
        "survivor_count": len(candidates),
        "revision_count": sum(
            item["audit"]["disposition"] == "revise" for item in all_candidates
        ),
        "rejected_count": sum(
            item["audit"]["disposition"] == "reject" for item in all_candidates
        ),
        "manual_review_required": True,
        "audit_required": True,
    }
    return report, build_markdown(report)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-output", type=Path, default=JSON_OUTPUT)
    parser.add_argument("--markdown-output", type=Path, default=MARKDOWN_OUTPUT)
    args = parser.parse_args()

    report, markdown = generate()
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.markdown_output.write_text(markdown, encoding="utf-8")
    print(f"Generated {len(report['candidates'])} candidates")
    print(f"JSON report: {args.json_output}")
    print(f"Review report: {args.markdown_output}")


if __name__ == "__main__":
    main()
