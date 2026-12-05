"""Investigate feature opportunities that survive repository evidence checks.

This is a human-review queue, not a novelty detector. The opportunity list is
deliberately small and evidence-gated; coverage observations and Click's
existing declarative-constraints audit remain separate.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / "repos" / "click"
OUTPUT_JSON = ROOT / "reports" / "feature_opportunities.json"
OUTPUT_MD = ROOT / "reports" / "feature_opportunities.md"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.generate_candidates import load_repository_files
from pipeline.generate_candidates import validate_candidate_evidence


def opportunity_specs() -> list[dict[str, Any]]:
    """Return independently scoped opportunities supported by Click evidence."""
    return [
        {
            "id": "nested-chain-groups",
            "title": "Nested chain-group execution",
            "status": "revise",
            "novelty_confidence": "medium",
            "user_problem": "Pipeline-style CLIs cannot compose a chain group below another group because Click documents that nested groups are not possible in chain mode.",
            "proposed_behavior": "Extend an opt-in chain execution plan so a chain group may invoke nested groups, preserving command order and returning structured results for each nested segment.",
            "api_design": "Add an explicit opt-in execution mode or Command/Group strategy object; do not silently change existing chain=True parsing or result_callback behavior.",
            "why_existing_is_insufficient": "Group(chain=True) currently restricts nested groups, while result_callback only aggregates the flat chain's return values. Custom Group subclasses can replace lookup, but must reimplement parsing and execution semantics.",
            "source": [
                {"file": "src/click/core.py", "symbols": ["Group", "Group.invoke", "Group.chain"], "evidence": "Group owns chain parsing and invocation; chain mode has a restricted command execution path."},
            ],
            "tests": ["tests/test_chain.py", "tests/test_commands.py"],
            "docs": ["docs/commands-and-groups.md::When using chaining", "docs/extending-click.md::Custom Groups"],
            "scope": "Support one nested chain level with deterministic result ordering and explicit rejection of unsupported deeper combinations; retain current behavior by default.",
            "risks": "Parser ambiguity, result_callback nesting, invoked_subcommand semantics, help rendering, error propagation, and backward compatibility with custom Group subclasses.",
            "not_implemented_evidence": "The documentation explicitly states nested groups below a chain group are not possible, and the chain tests cover flat chains rather than nested chain execution.",
            "human_questions": ["Confirm this limitation is a desired product gap rather than an intentional design boundary.", "Compare nested chain semantics with existing pipeline frameworks before API design."],
            "score": {"user_value": 3, "distinctness": 3, "feasibility": 1, "evidence": 3},
        },
        {
            "id": "pty-cli-runner",
            "title": "PTY-backed CliRunner mode",
            "status": "revise",
            "novelty_confidence": "high",
            "user_problem": "Tests using stream or fd capture cannot faithfully exercise isatty branches, redraw behavior, terminal line discipline, signals, and interactive terminal sizing.",
            "proposed_behavior": "Add an opt-in pseudo-terminal backend for CliRunner that captures Result output while exposing a real TTY to the command.",
            "api_design": "Add a separate runner mode, leaving existing sys/fd capture unchanged; define explicit timeout, teardown, input, terminal-width, and platform behavior.",
            "why_existing_is_insufficient": "CliRunner currently replaces streams or redirects file descriptors. That does not create a terminal device, so TTY-sensitive code takes different branches.",
            "source": [{"file": "src/click/testing.py", "symbols": ["CliRunner", "CliRunner.invoke", "CliRunner.isolation"], "evidence": "The runner supports sys/fd capture and isolation but has no PTY allocation."}],
            "tests": ["tests/test_testing.py::test_cli_runner", "tests/test_testing.py::test_nested_runner_fd_capture", "tests/test_termui.py::test_progressbar_no_tty"],
            "docs": ["docs/testing.md::Testing", "docs/testing.md::Running Tests in Parallel", "docs/utils.md::Showing Progress Bars"],
            "scope": "Prototype an optional Unix-only PTY backend with bounded cleanup and focused TTY tests; do not alter existing capture modes.",
            "risks": "Windows support, deadlocks, child-process cleanup, signals, resize, encoding, timeouts, and test-runner hangs.",
            "not_implemented_evidence": "CliRunner's documented capture modes are sys and fd; no PTY or terminal-device abstraction exists in the implementation or tests.",
            "human_questions": ["Decide whether a Unix-only backend is acceptable for Click core.", "Compare pytest and external PTY libraries before committing to a core API."],
            "score": {"user_value": 3, "distinctness": 3, "feasibility": 1, "evidence": 3},
        },
        {
            "id": "async-callback-invocation",
            "title": "Opt-in async callback invocation",
            "status": "revise",
            "novelty_confidence": "medium",
            "user_problem": "An async callback currently returns an unawaited coroutine when invoked through Click's synchronous path, forcing applications to wrap Click externally and potentially lose context/error/cleanup semantics.",
            "proposed_behavior": "Provide an explicit async command entry point that awaits coroutine callbacks while preserving parameter conversion, nested contexts, Click exceptions, and cleanup.",
            "api_design": "Use an async-only entry point or Context.invoke_async; keep synchronous Command.main behavior unchanged and define mixed sync/async command-tree rules.",
            "why_existing_is_insufficient": "asyncio.run or asyncio.Runner can wrap an application, but Click does not manage callback awaiting, nested invocation, or Click cleanup within that loop.",
            "source": [{"file": "src/click/core.py", "symbols": ["Command.invoke", "Context.invoke"], "evidence": "The invocation path calls callbacks synchronously and has no coroutine detection or await path."}],
            "tests": ["tests/test_commands.py::test_other_command_invoke", "tests/test_commands.py::test_other_command_forward", "tests/test_context.py"],
            "docs": ["docs/advanced.md::Callbacks and Eager Options", "docs/complex.md::Calling Convention", "docs/api.md::Commands"],
            "scope": "Prototype one explicit async entry point with coroutine callbacks, sync callback compatibility, nested invocation, cancellation, and close-callback tests.",
            "risks": "Already-running event loops, loop ownership, mixed command trees, cancellation, standalone exit behavior, exception propagation, and Python-version policy.",
            "not_implemented_evidence": "The source and synchronous invocation tests contain no coroutine execution path; runtime probing produces an unawaited coroutine for an async callback.",
            "human_questions": ["Determine whether async support belongs in Click core or an integration package.", "Define loop ownership before considering implementation."],
            "score": {"user_value": 3, "distinctness": 3, "feasibility": 1, "evidence": 3},
        },
        {
            "id": "raw-argv-provenance",
            "title": "Read-only raw argv provenance for parameters",
            "status": "revise",
            "novelty_confidence": "medium",
            "user_problem": "Diagnostic, audit, and IDE tooling can inspect normalized values and broad ParameterSource categories, but cannot identify the original argv spelling and token position that supplied a value.",
            "proposed_behavior": "Expose read-only provenance metadata for each parsed parameter, including token positions, option spelling, occurrence order, and whether the value came from argv, envvar, prompt, default, or default_map.",
            "api_design": "Add a metadata object accessed from Context or ParameterSource APIs; exclude secret values and preserve current normalized parameter behavior.",
            "why_existing_is_insufficient": "ParameterSource reports the source category but not raw token spelling or location. Wrapping argv externally cannot reliably map nargs, short-option clusters, prompts, and parser normalization.",
            "source": [{"file": "src/click/parser.py", "symbols": ["OptionParser", "ParsingState"], "evidence": "The parser has internal parsing state but no public token provenance object."}, {"file": "src/click/core.py", "symbols": ["ParameterSource", "Context.get_parameter_source"], "evidence": "Public provenance currently stops at source categories."}],
            "tests": ["tests/test_parser.py", "tests/test_options.py", "tests/test_defaults.py"],
            "docs": ["docs/options.md::Parameter Source", "docs/commands-and-groups.md::Parameter Source Priority"],
            "scope": "Define a read-only provenance record for argv and non-argv sources, with explicit redaction and unsupported-case behavior.",
            "risks": "Secrets in argv, short-option clusters, nargs, repeated options, prompts, envvars, resilient parsing, and parser implementation exposure.",
            "not_implemented_evidence": "ParameterSource and get_parameter_source expose only source categories; tests do not assert token positions or original spelling.",
            "human_questions": ["Confirm that this is a meaningful public capability rather than an internal diagnostics hook.", "Compare with parser instrumentation in competing CLI frameworks."],
            "score": {"user_value": 2, "distinctness": 2, "feasibility": 1, "evidence": 3},
        },
    ]


def declarative_constraints_spec() -> dict[str, Any]:
    """Return the existing Click candidate in the refinement schema."""
    return {
        "id": "declarative-parameter-constraints",
        "title": "Declarative option and parameter constraints",
        "status": "keep",
        "novelty_confidence": "medium",
        "user_problem": "CLI authors repeatedly hand-write callback state checks for relationships such as exactly-one-of, mutually exclusive, and required-together parameters.",
        "proposed_behavior": "Add opt-in constraint objects evaluated after parameter resolution and before the command callback, producing deterministic UsageError messages tied to the relevant parameters.",
        "api_design": "Support command-level declarations such as `@click.command(constraints=[MutuallyExclusive('json', 'yaml'), RequiredTogether('input', 'output')])`; keep callbacks and current parsing behavior unchanged when no constraints are declared.",
        "usage_example": "`@click.command(constraints=[MutuallyExclusive('json', 'yaml')])` rejects `--json --yaml` before the callback and identifies both option names.",
        "why_existing_is_insufficient": "Callbacks can implement checks but repeat ordering, error formatting, and source-precedence logic. Same-name feature-switch groups do not express relationships between distinct parameters. Cloup is an external constraint extension, not a Click core API.",
        "source": [{"file": "src/click/core.py", "symbols": ["Parameter.handle_parse_result", "Parameter.consume_value", "Option"], "evidence": "Parameter resolution handles individual values and same-name feature-switch arbitration but has no general cross-parameter constraint model."}],
        "tests": ["tests/test_options.py::test_bool_flag_group_parameter_source", "tests/test_options.py::test_multiple_required", "tests/test_context.py"],
        "docs": ["docs/options.md::Slot arbitration", "docs/contrib.md::Third-party projects", "docs/advanced.md::Callbacks and Eager Options"],
        "scope": "Implement only mutually-exclusive and required-together constraints, one validation phase, deterministic UsageError formatting, and no arbitrary expression language or help redesign.",
        "risks": "Defaults, envvars, prompts, eager callbacks, missing versus explicit false, chained commands, callback mutation of ctx.params, and overlap with Cloup.",
        "edge_cases": "Define missing versus explicit false values, precedence for envvars, defaults, prompts, and default_map, eager callbacks, chained commands, callback mutation, and deterministic multi-error ordering.",
        "not_implemented_evidence": "The inspected source and tests contain no first-party cross-parameter constraint objects; existing feature-switch arbitration is limited to options sharing one destination name.",
        "human_questions": ["Compare exact semantics and naming against Cloup before calling this novel.", "Decide whether constraints should see prompted/default values or only explicitly supplied values."],
        "distinctness": "This is parameter-resolution validation; it does not change command composition, terminal emulation, callback scheduling, or parser provenance.",
        "score": {"user_value": 3, "distinctness": 3, "feasibility": 2, "evidence": 3},
        "acceptance_criteria": [
            "Two mutually exclusive flags produce a UsageError naming both parameters.",
            "Exactly one-of semantics distinguish absent values from explicit false flags.",
            "Required-together parameters reject only partial presence and accept both values.",
            "Constraints observe values from argv, envvars, prompts, default_map, and defaults according to documented precedence.",
            "Constraint failures occur before the callback and preserve existing exit code and usage formatting.",
            "Multiple constraints report deterministic ordering without changing behavior when no constraints are configured.",
        ],
        "original_behavior": "Click resolves each parameter independently in command-line, environment, default_map, default, or prompt order, then invokes the callback. Required parameters use MissingParameter; cross-parameter relationships require callback code. A boolean flag supplied as --no-json resolves to False but is still command-line input.",
        "api_semantics": {
            "MutuallyExclusive": "At most one named parameter is supplied.",
            "ExactlyOneOf": "Exactly one named parameter is supplied.",
            "RequiredTogether": "Either all named parameters are supplied or none are supplied.",
            "parameter_names": "Names refer to Parameter.name values and are resolved at command construction; unknown or duplicate names are rejected deterministically.",
        },
        "parameter_presence_semantics": "A parameter is supplied when its final source is COMMANDLINE, ENVIRONMENT, PROMPT, or DEFAULT_MAP. A DEFAULT source is absent. Explicit false values such as --no-json count as supplied because presence is based on source, not truthiness. Empty multiple/nargs values are absent after Click's value_is_missing rule. Defaults never activate a relationship; default_map, envvars, and prompts do because they are explicit configuration/input sources.",
        "validation_phase": "After all parameters for the command have completed handle_parse_result and source recording, and before the command callback is invoked. Constraint validation is skipped during resilient parsing and does not run when no constraints are configured. Group and chained-command behavior is scoped to each command that declares constraints.",
        "error_format": "Raise UsageError with the command context and stable declaration-order messages: 'parameters are mutually exclusive: --json, --yaml', 'exactly one of --json, --yaml is required', or 'parameters must be provided together: --input, --output'. Multiple failures are emitted in constraint declaration order.",
        "backward_compatibility": "The default constraints argument is empty, so existing constructors, decorators, parsing, callbacks, exceptions, help output, and parameter source behavior remain unchanged. New validation only runs for commands that opt in.",
        "implementation_plan": [
            "Add immutable constraint classes and public exports with name validation.",
            "Store constraints on Command and accept them through command decorators without changing existing positional arguments.",
            "Add a Context/Command validation step after parameter parsing and before callback invocation.",
            "Use Context.get_parameter_source and Parameter.value_is_missing to compute suppliedness without truthiness assumptions.",
            "Format UsageError messages from declaration order and attach the active context.",
            "Document only the three constrained relationships and defer arbitrary boolean expressions and help redesign.",
        ],
        "test_matrix": [
            "MutuallyExclusive: neither, first only, second only, both, explicit --no-* false flags.",
            "ExactlyOneOf: none, each single member, multiple members, defaults and explicit false values.",
            "RequiredTogether: none, all members, each partial subset, nargs/multiple missing values.",
            "Sources: argv, environment, prompt, default_map, and parameter defaults.",
            "Lifecycle: validation before callback, deterministic multiple errors, resilient parsing, chained commands, and callback mutation isolation.",
        ],
        "pre_implementation_tests": [
            "test_mutually_exclusive_rejects_two_supplied_parameters: currently both --json and --yaml reach the callback; after implementation it must raise UsageError.",
            "test_exactly_one_of_rejects_none_and_multiple: currently no built-in relationship validation exists; after implementation only one supplied member succeeds.",
            "test_required_together_rejects_partial_presence: currently partial input reaches the callback; after implementation it must fail before callback execution.",
            "test_constraint_source_semantics: currently callbacks must inspect get_parameter_source manually; after implementation argv/envvar/prompt/default_map and default cases follow the specified suppliedness rules.",
        ],
        "regression_tests": [
            "Existing commands without constraints produce identical output, exit codes, callbacks, and help.",
            "Existing required, envvar, prompt, default_map, feature-switch, and resilient-parsing tests remain unchanged.",
        ],
        "implementation_risks": "The main semantic risk is whether configuration sources should count as supplied; this specification chooses yes for envvars, prompts, and default_map, and no for defaults. Additional risks include eager callbacks, callback mutation of ctx.params, chained groups, duplicate names, and overlap with Cloup.",
        "harbor_suitable": True,
        "harbor_assessment": "Suitable as a self-contained task if the three classes, source semantics, validation phase, error text, and focused test matrix are fixed in the task statement. Human novelty review remains required.",
        "verified_source_observations": [
            "With no CLI value and an ordinary default, get_parameter_source returns DEFAULT.",
            "A command-line value returns COMMANDLINE, including an explicit --no-flag value of False.",
            "A non-empty environment variable returns ENVIRONMENT; Click ignores an empty environment variable and continues resolution.",
            "A present default_map key returns DEFAULT_MAP, including falsy and explicit None values; a command-line value still wins.",
            "A prompt-sourced value returns PROMPT.",
            "value_is_missing returns True for UNSET and empty tuple values used by multiple or non-single nargs; it does not treat scalar None as missing.",
        ],
        "default_map_decision": "Count DEFAULT_MAP as supplied. It is an explicit configuration source and Click records it distinctly from DEFAULT, including falsy and None entries. This makes constraints apply consistently to configuration-driven invocations; users needing command-line-only policy can omit those parameters from constraints or use a future explicit policy, which is out of scope.",
        "source_alone_insufficient": "Source distinguishes DEFAULT_MAP from DEFAULT and explicit false from an absent flag, but source alone cannot identify empty multiple/nargs values or whether a converted value is missing. Constraint evaluation must combine source with Parameter.value_is_missing and must run before callback mutation. Scalar None is not missing under Click's current value_is_missing implementation, so the specification treats a DEFAULT_MAP scalar None as supplied and documents that choice.",
        "go_no_go": "GO for an opt-in first-party constraint API with the specified source and missing-value semantics; do not expand scope to arbitrary expressions or command-line-only modes in the initial task.",
        "implementation_readiness": "READY FOR IMPLEMENTATION",
        "public_api": {
            "module": "click.constraints",
            "exports": "Re-export MutuallyExclusive, ExactlyOneOf, and RequiredTogether from click so users can write from click import MutuallyExclusive. Keep any shared base implementation private to avoid expanding the extension surface.",
            "constructors": "MutuallyExclusive(*param_names: str), ExactlyOneOf(*param_names: str), and RequiredTogether(*param_names: str). Each requires at least two non-empty unique strings and stores names in declaration order. Non-string names raise TypeError; empty or duplicate names raise ValueError.",
            "command_signature": "Extend Command.__init__ with a final constraints: Sequence[Constraint] | None = None parameter; callers should pass it by keyword so all existing positional arguments retain their meaning.",
            "direct_command": "click.Command(name, params=[...], constraints=[MutuallyExclusive('json', 'yaml')])",
            "decorator": "@click.command(constraints=[MutuallyExclusive('json', 'yaml')]) or @click.group(constraints=[...]); Click's existing decorator forwarding passes the keyword to the command class.",
            "group_command_decorator": "@cli.command(constraints=[RequiredTogether('input', 'output')]) uses the existing Group.command forwarding path.",
            "resolution": "Names resolve to the command's Parameter.name values after decorated parameters have been collected. Option aliases are not accepted as constraint names; unknown names raise ValueError during Command construction. Error display uses the resolved Parameter.get_error_hint(ctx).",
        },
        "exact_error_messages": {
            "MutuallyExclusive": "parameters are mutually exclusive: '--json', '--yaml'",
            "ExactlyOneOf": "exactly one of '--json', '--yaml' is required",
            "RequiredTogether": "parameters must be provided together: '--input', '--output'",
            "rendering": "UsageError supplies Click's normal usage/help hint and renders the message as 'Error: <message>'; no new exception type is required.",
        },
        "source_files_to_modify": [
            "src/click/constraints.py (new public constraint classes and validation helpers)",
            "src/click/core.py (Command storage, parameter resolution, validation phase, and Group inheritance behavior)",
            "src/click/__init__.py (public re-exports)",
        ],
        "test_files_to_modify": [
            "tests/test_constraints.py (new complete constraint matrix)",
            "tests/test_command_decorators.py (decorator, direct construction, and Group.command forwarding)",
            "tests/test_defaults.py (source precedence and get_parameter_source integration)",
            "tests/test_options.py (explicit false flags, multiple, nargs, and existing feature-switch regressions)",
            "tests/test_context.py (context ownership and UsageError rendering)",
        ],
        "documentation_files_to_modify": [
            "docs/options.md (constraint semantics and source rules)",
            "docs/api.md (public classes and Command.constraints API)",
            "docs/advanced.md (validation phase and callback ordering)",
            "docs/commands-and-groups.md (decorator usage on commands and groups)",
        ],
        "implementation_steps": [
            "Create click.constraints with a small immutable base representation and the three public constraint classes.",
            "Validate constructor inputs: at least two unique non-empty parameter names; reject unknown constraint types and invalid names deterministically.",
            "Add an empty constraints sequence to Command.__init__ and preserve positional argument ordering; Group passes it through kwargs unchanged.",
            "Resolve each constraint against Parameter.name after decorated parameters are collected; retain declaration order for validation and messages.",
            "Add a private Command validation hook called after parse_args has processed all parameters and before Command.invoke calls the callback.",
            "Compute suppliedness from get_parameter_source plus value_is_missing; do not use truthiness and do not allow callback mutation to affect the pre-callback decision.",
            "Raise UsageError(message, ctx) using Click's existing rendering and exit-code behavior.",
            "Skip validation during resilient parsing and leave commands with an empty constraints sequence byte-for-byte compatible.",
            "Add public docs and focused regression tests before considering the task complete.",
        ],
        "complete_acceptance_matrix": [
            "API: all three classes are importable from click and click.constraints; constructors reject fewer than two, duplicate, empty, or non-string names.",
            "API: direct Command construction, @click.command, @click.group, and Group.command accept constraints without changing existing decorator behavior.",
            "Resolution: parameter names resolve from Parameter.name, aliases are display-only, unknown names fail deterministically, and declaration order is preserved.",
            "MutuallyExclusive: neither, first only, second only, both, explicit --no-* false flags, arguments, and multi-value parameters.",
            "ExactlyOneOf: none, each single member, multiple members, explicit false, defaults, envvars, prompts, and default_map.",
            "RequiredTogether: none, all members, every partial subset, empty multiple/nargs values, and a default_map entry containing None.",
            "Source precedence: COMMANDLINE beats ENVIRONMENT, which beats DEFAULT_MAP, which beats DEFAULT; PROMPT is recorded and counts when invoked.",
            "Missing values: UNSET and empty multiple/non-single-nargs tuples are missing; scalar None follows Click's value_is_missing behavior and is documented.",
            "Lifecycle: validation occurs after all parameter callbacks/type conversion and before the command callback; failures have exit code 2 and normal usage/help hints.",
            "Errors: exact messages are stable, display resolved parameter hints, and multiple failures follow constraint declaration order.",
            "Resilient parsing: constraints do not raise while help/completion-style resilient parsing is active.",
            "Nested behavior: command constraints apply to that command context; group constraints apply to the group context; chained commands validate independently.",
            "Regression: commands without constraints preserve parsing, callbacks, output, help, exit codes, parameter sources, feature-switch arbitration, and custom Command subclasses.",
        ],
        "unresolved_blockers": [],
        "approved_decisions": [
            "Include MutuallyExclusive, ExactlyOneOf, and RequiredTogether in the first implementation.",
            "Count DEFAULT_MAP as supplied, including falsy and explicit None values.",
            "Raise ValueError for unknown parameter names during Command construction.",
            "Use the documented deterministic UsageError messages exactly.",
        ],
        "custom_command_safety": {
            "observed_behavior": "Command.params is a mutable public list. Parameters can be replaced or appended after construction, and a Command subclass can override invoke without calling Command.invoke.",
            "binding_rule": "At construction, resolve each constraint name to the exact Parameter object and retain its name/object identity in an internal immutable binding.",
            "execution_recheck": "Before constraint evaluation, verify that each bound Parameter is still present exactly once in Command.params under the same Parameter.name. If removed, replaced, renamed, or duplicated, raise RuntimeError('Command parameters changed after constraints were resolved') rather than skipping validation.",
            "safe_mutation": "Appending unrelated parameters is allowed; changing a constrained parameter's identity or name is a loud execution error. This prevents post-construction mutation from silently bypassing validation.",
            "subclass_contract": "The base parse/invoke path performs the recheck. A custom subclass overriding parse_args or invoke must call super() or the documented private validation hook; an override that intentionally replaces Click's lifecycle can bypass all base behavior and must be treated as unsupported for constrained commands.",
        },
        "custom_command_acceptance": [
            "Unknown names fail at Command construction before invocation.",
            "Removing a constrained parameter after construction raises RuntimeError before the callback.",
            "Replacing a constrained parameter with a different object of the same name raises RuntimeError.",
            "Renaming a bound parameter raises RuntimeError before validation.",
            "Adding a duplicate parameter name raises RuntimeError rather than selecting one silently.",
            "Appending an unrelated parameter does not invalidate existing constraints.",
            "A custom parse/invoke subclass that calls super retains validation; a subclass that replaces the lifecycle is documented as unsupported.",
        ],
    }


def refinement_details() -> dict[str, dict[str, Any]]:
    """Return concrete examples and acceptance tests for each candidate."""
    return {
        "nested-chain-groups": {
            "usage_example": "`@click.group(chain=True, execution=NestedChain())` runs `pipeline ingest validate` as a nested chain and returns results grouped by segment.",
            "edge_cases": "Reject ambiguous nested command boundaries, define result_callback ordering, preserve invoked_subcommand semantics, and report parse failures with the correct command path.",
            "distinctness": "This changes Group composition and result aggregation only; it does not validate parameter relationships, emulate terminals, await callbacks, or expose parser provenance.",
            "acceptance_criteria": [
                "A flat chain continues to behave byte-for-byte as before when the opt-in mode is absent.",
                "One nested chain group parses and invokes commands in declared order.",
                "Nested results preserve segment and command ordering for a documented result callback.",
                "An ambiguous nested command produces a deterministic UsageError with the command path.",
                "Callback exceptions and close callbacks run in documented order across nested contexts.",
                "The opt-in mode rejects unsupported deeper nesting without corrupting parser state.",
            ],
        },
        "pty-cli-runner": {
            "usage_example": "`runner = CliRunner(terminal=True); result = runner.invoke(cli, ['progress'])` supplies a real TTY while retaining Result capture.",
            "edge_cases": "Define Unix-only behavior, Windows failure or fallback, EOF, resize, signals, child-process cleanup, encoding, timeout, and deadlock handling.",
            "distinctness": "This is a testing/terminal-device capability; it does not change production command execution, async scheduling, parameter validation, or parser metadata.",
            "acceptance_criteria": [
                "An opt-in invocation reports isatty() true while existing capture modes remain unchanged.",
                "Interactive redraw output is captured without leaking a PTY file descriptor.",
                "Input EOF and command exit close the PTY and return a Result deterministically.",
                "A timeout terminates or reports a stuck command without hanging the test process.",
                "Terminal width and color settings reach the command through the PTY path.",
                "Unsupported platforms fail clearly or use an explicitly documented fallback.",
            ],
            "original_behavior": "Click 8.5.1 CliRunner runs the command in the current interpreter under isolation, replacing sys.stdin/stdout/stderr. capture='sys' captures Python-level streams; capture='fd' redirects file descriptors on supported POSIX systems. Both modes report isatty() false for ordinary captured streams and do not provide terminal line discipline or a controlling terminal.",
            "api_semantics": "Add an opt-in terminal mode without changing capture='sys' or capture='fd'. A likely shape is CliRunner(terminal=True, terminal_size=(80, 24), timeout=5.0), with invoke returning the existing Result shape plus combined PTY output. The final API must document whether terminal mode is subprocess- or fork-backed.",
            "dependencies": "Linux/POSIX stdlib modules: pty.openpty, fcntl.ioctl with termios.TIOCSWINSZ, select, os, signal, and subprocess. No third-party dependency is required for the feasibility prototype. Windows requires a separate ConPTY/winpty design or explicit unsupported behavior.",
            "cleanup_behavior": "Allocate master/slave PTY descriptors, set terminal size before launch, drain the master until child exit and EOF/EIO, send a bounded kill to the child process group on timeout, wait for reaping, and close every descriptor in finally blocks. Never leave a child process or PTY descriptor after invoke returns.",
            "timeout_behavior": "Use a monotonic deadline. Drain output with select so a child cannot block on a full PTY buffer. On timeout, terminate the process group, reap the child, return a deterministic timeout result or raise the documented runner exception, and preserve captured bytes.",
            "terminal_behavior": "The PTY is the child stdin/stdout/stderr and reports isatty() true. Set rows and columns with TIOCSWINSZ. PTY output combines stdout and stderr according to terminal behavior. Input is encoded with the configured charset; EOF is sent with terminal control-D semantics in the prototype.",
            "encoding_behavior": "Decode captured bytes using CliRunner.charset and errors='backslashreplace', matching Click's existing stderr-oriented loss-avoidance policy. Preserve raw bytes if the final Result API can expose them; do not silently decode with locale defaults.",
            "implementation_plan": [
                "Add an isolated POSIX PTY backend rather than changing existing stream or fd capture.",
                "Define runner configuration for terminal size, charset, input, timeout, and unsupported-platform behavior.",
                "Launch or isolate the command with all three standard descriptors attached to the PTY and drain output non-blockingly.",
                "Implement process-group cleanup, EOF handling, timeout reporting, and descriptor closure before integrating Result construction.",
                "Add Unix-focused tests and an explicit skip or clear error on Windows.",
            ],
            "test_matrix": [
                "isatty and combined stdout/stderr capture.",
                "Input, terminal EOF, prompt echo, and non-UTF-8 decoding.",
                "Terminal width propagation and redraw/progress output.",
                "Normal exit, nonzero exit, signal exit, and child-process cleanup.",
                "Timeout, large output draining, repeated invocation, and file-descriptor leak checks.",
                "Unsupported platform behavior and unchanged sys/fd capture regressions.",
            ],
            "pre_implementation_tests": [
                "test_pty_runner_isatty_and_size: current CliRunner capture modes report isatty() false; the future PTY mode must report true and expose the configured size.",
                "test_pty_runner_input_eof_and_encoding: current CliRunner isolation is not a terminal line discipline; the future PTY mode must complete input and preserve configured decoding.",
                "test_pty_runner_timeout_cleanup: current CliRunner has no PTY child-process timeout contract; the future mode must terminate and reap a stuck child.",
                "test_pty_runner_large_output_and_merged_streams: current sys/fd capture is not a PTY; the future mode must drain output without deadlock and preserve terminal stream ordering.",
            ],
            "regression_tests": [
                "Existing sys and fd capture tests remain unchanged and preserve Result output and exception behavior.",
                "Normal non-terminal CliRunner invocation does not allocate a PTY or alter global interpreter isolation.",
            ],
            "implementation_risks": "PTY behavior depends on Unix terminal semantics; risks include deadlocks, EIO versus EOF differences, process groups, signals, resize timing, encoding, descriptor leaks, child processes that daemonize, and Windows support.",
            "harbor_suitable": True,
            "harbor_assessment": "Suitable only as a Linux/POSIX-scoped task with an explicit platform contract and timeout/cleanup tests. A cross-platform Click-core task is not ready until Windows behavior is decided.",
            "prototype": "prototypes/pty_runner.py",
            "prototype_architectures": {
                "run_pty": "Subprocess architecture: launches an argv command and proves PTY mechanics, but cannot receive an in-memory Click Command object.",
                "run_click_command_pty": "Fork architecture: inherits and invokes the actual in-memory Click object, rebinds Python streams to the PTY, and transfers limited metadata through a pipe.",
            },
            "actual_click_prototype_evidence": "tests/test_pty_prototype.py::test_fork_pty_invokes_an_in_memory_click_command proves tty=True and a pickleable return value; test_fork_pty_reports_click_exception_metadata proves exception type/message transfer. This is not proof of full Click Result compatibility.",
            "result_semantics_assessment": {
                "output": "Preserved as merged PTY bytes decoded with the configured charset; stdout and stderr cannot remain separate because a terminal combines them.",
                "exit_code": "Preservable for normal exit, SystemExit, and a documented timeout, but signal and Click exception mapping must be specified.",
                "exception": "Type and message can be transferred; the original exception object and traceback identity cannot generally cross a fork boundary as a stable public Result value.",
                "return_value": "Pickleable values can be transferred in the prototype; arbitrary or non-pickleable callback return values cannot be guaranteed.",
                "exception_handling": "The child can use standalone_mode=False and report metadata, but reproducing CliRunner's exact exception and exc_info behavior requires a new serialization contract.",
            },
            "architecture_comparison": {
                "fork": "Best for in-memory Command access on Linux; inherits globals and command objects, but requires process-boundary metadata transfer and careful stream rebinding/cleanup.",
                "subprocess": "Portable and isolated for an executable or module entry point; cannot invoke an arbitrary in-memory Command object and cannot preserve callback return objects.",
                "thread_or_same_process": "Can preserve Python objects and Result semantics but cannot safely give the current process a private controlling PTY without global fd and terminal-state interference; it also conflicts with CliRunner's documented single-threaded global isolation.",
            },
            "cannot_preserve": "A PTY mode cannot promise identical stdout/stderr separation, arbitrary return_value identity, original exception object identity, traceback frames, or all same-process global-state behavior. It also cannot be Windows-portable using the Linux stdlib PTY implementation.",
            "go_no_go": "GO only as an explicitly scoped Linux/POSIX terminal mode with documented merged output and process-boundary metadata limits; NO-GO as a drop-in claim that every existing CliRunner.invoke Result field and exception object is preserved.",
        },
        "async-callback-invocation": {
            "usage_example": "`await cli.main_async(['fetch', '--url', url])` awaits an async callback while retaining Click parsing and error handling.",
            "edge_cases": "Define already-running-loop behavior, sync callbacks in async trees, nested invoke_async calls, cancellation, standalone exit behavior, exceptions, and close callbacks.",
            "distinctness": "This changes callback scheduling and loop ownership; it does not alter parameter relationships, group grammar, terminal emulation, or parser metadata.",
            "acceptance_criteria": [
                "An async callback is awaited and its return value is handled without a RuntimeWarning.",
                "A synchronous callback remains valid through the async entry point.",
                "Parameter conversion and Context object injection match synchronous invocation.",
                "Async callback exceptions become Click-compatible failures with the expected exit behavior.",
                "Nested async command invocation and Context close callbacks complete before the async entry point returns.",
                "Running-loop policy and cancellation behavior are explicit and tested.",
            ],
        },
        "raw-argv-provenance": {
            "usage_example": "`ctx.get_parameter_provenance('count')` returns read-only source metadata such as option spelling, token positions, occurrence order, and source kind.",
            "edge_cases": "Redact values, define metadata for envvars/defaults/prompts, short-option clusters, nargs, repeated options, resilient parsing, and missing token positions.",
            "distinctness": "This is parser observability; it does not add validation rules, command execution modes, terminal behavior, or callback scheduling.",
            "acceptance_criteria": [
                "A long option records its spelling and token position without exposing the value by default.",
                "Short-option clusters and repeated options preserve occurrence order.",
                "Envvar, prompt, default_map, and default sources report source kind with no fabricated argv position.",
                "Nargs and composite values expose a documented aggregate provenance shape.",
                "Resilient parsing does not leak partial or secret values through the metadata API.",
                "Existing ParameterSource and parsed values remain backward compatible when provenance is unused.",
            ],
        },
    }


def inspect_opportunities(repo: Path = REPO) -> dict[str, Any]:
    files = load_repository_files(repo)
    opportunities = []
    candidates = []
    details = refinement_details()
    details["declarative-parameter-constraints"] = declarative_constraints_spec()
    rejected = [
        {"idea": "prompt line-editor and choice completion", "reason": "Click documents external interactive input libraries and already exposes shell_complete hooks."},
        {"idea": "machine-readable help schema", "reason": "Context.to_info_dict and formatter_class already expose metadata and extension seams."},
        {"idea": "command aliases and plugin discovery", "reason": "AliasedGroup, custom Group subclasses, entry points, and CommandCollection are documented extension patterns."},
        {"idea": "execution middleware and timeout hooks", "reason": "Wrappers, custom Command classes, call_on_close, and external process supervision already provide the primitives; lifecycle semantics overlap async execution."},
        {"idea": "progress metrics, style themes, and output encoding policy", "reason": "These are observability, cosmetic, or stream/application policy wrappers rather than missing Click capabilities."},
    ]
    for spec in [declarative_constraints_spec(), *opportunity_specs()]:
        refinement = details[spec["id"]]
        spec = {**spec, **refinement}
        evidence = {
            "source_files_and_symbols": spec["source"],
            "tests_inspected": spec["tests"],
            "documentation_inspected": spec["docs"],
        }
        item = {
            **spec,
            "evidence": evidence,
            "ranking": {
                "criteria": spec["score"],
                "score": sum(spec["score"].values()),
            },
            "automated_novelty_verified": False,
            "human_review_required": True,
        }
        item["evidence_validation_missing"] = validate_candidate_evidence(
            {"evidence": evidence}, files
        )
        if item["id"] != "declarative-parameter-constraints":
            opportunities.append(item)
        candidates.append(item)
    opportunities.sort(key=lambda item: (-item["ranking"]["score"], item["id"]))
    for rank, item in enumerate(opportunities, start=1):
        item["ranking"]["rank"] = rank
    candidates.sort(key=lambda item: (-item["ranking"]["score"], item["id"]))
    for rank, item in enumerate(candidates, start=1):
        item["ranking"]["rank"] = rank
    candidate_counts = {
        "keep": sum(item["status"] == "keep" for item in candidates),
        "revise": sum(item["status"] == "revise" for item in candidates),
        "reject": sum(item["status"] == "reject" for item in candidates),
    }
    return {
        "repository": "pallets/click",
        "release": "8.5.1",
        "base_commit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        "method": "manual evidence map checked against loaded source, tests, docs, extension patterns, and local git history",
        "local_issue_references": [],
        "automated_novelty_verification": False,
        "existing_human_candidate": "declarative-parameter-constraints",
        "candidates": candidates,
        "opportunities": opportunities,
        "rejected_ideas": rejected,
        "counts": {
            "credible_for_human_review": len(opportunities),
            "keep": sum(item["status"] == "keep" for item in opportunities),
            "revise": sum(item["status"] == "revise" for item in opportunities),
            "rejected": len(rejected),
        },
        "candidate_counts": candidate_counts,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Click 8.5.1 feature-opportunity investigation",
        "",
        "This is a human-review queue, not an automated novelty decision. "
        "The declarative-parameter-constraints candidate is tracked separately.",
        "",
        f"New opportunities for human review: **{report['counts']['credible_for_human_review']}**  ",
        f"Five-candidate disposition: **{report['candidate_counts']['keep']} KEEP**, "
        f"**{report['candidate_counts']['revise']} REVISE**, **{report['candidate_counts']['reject']} REJECT**",
        "",
    ]
    for item in report["candidates"]:
        lines.extend([
            f"## {item['ranking']['rank']}. {item['title']}", "",
            f"**Disposition:** {item['status']}  ",
            f"**Novelty confidence:** {item['novelty_confidence']}  ",
            f"**Score:** {item['ranking']['score']}  ",
            "**Automated novelty verification:** false  ",
            "**Human review required:** yes", "",
            f"**User problem:** {item['user_problem']}", "",
            f"**Proposed behavior:** {item['proposed_behavior']}", "",
            f"**API design:** {item['api_design']}", "",
            f"**Example usage:** {item['usage_example']}", "",
            f"**Why existing Click is insufficient:** {item['why_existing_is_insufficient']}", "",
            f"**Implementation scope:** {item['scope']}", "",
            f"**Compatibility and platform risks:** {item['risks']}", "",
            f"**Edge cases and error handling:** {item['edge_cases']}", "",
            f"**Why independent:** {item['distinctness']}", "",
            f"**Evidence of absence:** {item['not_implemented_evidence']}", "",
            "### Evidence inspected", "",
        ])
        for source in item["source"]:
            lines.append(f"- `{source['file']}` — `{', '.join(source['symbols'])}`: {source['evidence']}")
        lines.extend(f"- Test: `{path}`" for path in item["tests"])
        lines.extend(f"- Documentation: `{path}`" for path in item["docs"])
        lines.extend(["", f"**Evidence validation missing:** {item['evidence_validation_missing'] or 'none'}", "", "### Human novelty questions", ""])
        lines.extend(f"- {question}" for question in item["human_questions"])
        lines.extend(["", "### Acceptance criteria", ""])
        lines.extend(f"- {criterion}" for criterion in item["acceptance_criteria"])
        if "original_behavior" in item:
            lines.extend(["", "### Finalized task specification", "", f"**Original Click behavior:** {item['original_behavior']}", ""])
            for label, key in (
                ("Exact API semantics", "api_semantics"),
                ("Parameter presence semantics", "parameter_presence_semantics"),
                ("Validation phase", "validation_phase"),
                ("Error format", "error_format"),
                ("Backward compatibility", "backward_compatibility"),
                ("Dependencies", "dependencies"),
                ("Cleanup behavior", "cleanup_behavior"),
                ("Timeout behavior", "timeout_behavior"),
                ("Terminal behavior", "terminal_behavior"),
                ("Encoding behavior", "encoding_behavior"),
                ("Default-map decision", "default_map_decision"),
                ("Source limitations", "source_alone_insufficient"),
                ("Implementation readiness", "implementation_readiness"),
                ("Actual Click prototype evidence", "actual_click_prototype_evidence"),
                ("What cannot be preserved", "cannot_preserve"),
                ("GO / NO-GO recommendation", "go_no_go"),
                ("Implementation risks", "implementation_risks"),
                ("Harbor assessment", "harbor_assessment"),
            ):
                if key in item:
                    value = item[key]
                    lines.extend([f"**{label}:**", ""])
                    if isinstance(value, list):
                        lines.extend(f"- {entry}" for entry in value)
                    elif isinstance(value, dict):
                        lines.extend(f"- **{name}:** {meaning}" for name, meaning in value.items())
                    else:
                        lines.append(str(value))
                    lines.append("")
            for label, key in (
                ("Verified source observations", "verified_source_observations"),
                ("Architecture comparison", "architecture_comparison"),
                ("Result semantics assessment", "result_semantics_assessment"),
                ("Public API", "public_api"),
                ("Exact error messages", "exact_error_messages"),
                ("Custom command safety", "custom_command_safety"),
            ):
                if key in item:
                    lines.extend([f"**{label}:**", ""])
                    value = item[key]
                    if isinstance(value, dict):
                        lines.extend(f"- **{name}:** {meaning}" for name, meaning in value.items())
                    else:
                        lines.extend(f"- {entry}" for entry in value)
                    lines.append("")
            for label, key in (
                ("Source files to modify", "source_files_to_modify"),
                ("Test files to modify", "test_files_to_modify"),
                ("Documentation files to modify", "documentation_files_to_modify"),
                ("Implementation steps", "implementation_steps"),
                ("Complete acceptance matrix", "complete_acceptance_matrix"),
                ("Custom command acceptance", "custom_command_acceptance"),
                ("Approved decisions", "approved_decisions"),
                ("Unresolved blockers", "unresolved_blockers"),
            ):
                if key in item:
                    lines.extend([f"**{label}:**", ""])
                    lines.extend(f"- {entry}" for entry in item[key])
                    lines.append("")
            for label, key in (
                ("Implementation plan", "implementation_plan"),
                ("Test matrix", "test_matrix"),
                ("Pre-implementation tests", "pre_implementation_tests"),
                ("Regression tests", "regression_tests"),
            ):
                if key in item:
                    lines.extend([f"**{label}:**", ""])
                    lines.extend(f"- {entry}" for entry in item[key])
                    lines.append("")
            if "prototype" in item:
                lines.extend([f"**Feasibility prototype:** `{item['prototype']}`", ""])
        lines.append("")
    lines.extend(["## Rejected ideas", ""])
    for item in report["rejected_ideas"]:
        lines.append(f"- **{item['idea']}:** {item['reason']}")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-output", type=Path, default=OUTPUT_JSON)
    parser.add_argument("--markdown-output", type=Path, default=OUTPUT_MD)
    args = parser.parse_args()
    report = inspect_opportunities()
    args.json_output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.markdown_output.write_text(render_markdown(report), encoding="utf-8")
    print(f"Generated {len(report['opportunities'])} feature opportunities")


if __name__ == "__main__":
    main()
