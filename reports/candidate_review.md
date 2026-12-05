# BenchForge candidate feature review

Repository: `pallets/click`
Release: `8.5.1`
Base commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

This report is an evidence-backed audit, not a claim that any candidate is definitely novel. Only `keep` candidates are recommended for an independent task; `revise` candidates remain in the review queue and all candidates require the listed manual verification.

Discovery totals: 27 proposals, 1 keep, 3 revise, 23 reject.
Automated classification: 0 potential features, 29 maintenance suggestions, 0 false positives.

## Ranking criteria

Score = evidence (0–3) + user value (0–3) + distinctness (0–3) + feasibility (0–2) + overlap penalty (0 to −3). Higher scores rank first.

## 1. Declarative option and parameter constraints

**ID:** `declarative-parameter-constraints`
**Score:** 9
**Novelty confidence:** medium (manual review required)
**Audit disposition:** keep

**Proposed behavior:** Add an opt-in constraint API for relationships such as mutually exclusive, required-together, and exactly-one-of parameters, with deterministic parse errors and help/introspection metadata.

**Why useful:** Complex CLIs repeatedly need consistent validation for incompatible or dependent flags without hand-written callbacks.

**Existing overlap:** Callbacks and same-name option groups can implement selected constraints; Cloup is listed as a third-party project that adds constraints.

### Critical audit

1. **Equivalent functionality already exists?** No general constraint engine exists; same-name feature-switch arbitration is narrower and does not express arbitrary relationships.
2. **Existing API or documented extension?** Callbacks can validate values, and Cloup is documented as providing constraints, but Click has no first-party declarative API.
3. **Meaningful new capability?** Yes: a stable constraint model would remove repeated callback boilerplate and make validation/help behavior inspectable.
4. **Edge cases and compatibility risks:** Precedence with prompts/envvars/defaults, eager callbacks, missing versus explicit false values, chained commands, error ordering, and callback side effects.
5. **Recommendation:** keep

### Second-stage novelty and feasibility audit

- **Equivalent or partial behavior:** Callbacks and same-name feature-switch groups provide partial validation, but Click has no general cross-parameter constraint model. Cloup is documented as a third-party package adding constraints.
- **Concrete unmet scenario:** A CLI requiring exactly one of --json/--yaml and requiring --output when --input is absent needs repeated callback/state logic and custom error ordering today.
- **Implementation feasibility:** Medium: constraints can run after parsing, but precedence, prompts, envvars, defaults, eager callbacks, resilient parsing, and help/introspection need explicit rules.
- **Standard-library capability check:** The standard library has no declarative CLI constraint engine; validation would remain a Click-specific parameter-resolution feature.
- **Minimal scope:** Add opt-in mutually-exclusive and required-together constraints with deterministic UsageError messages; defer arbitrary boolean expressions and help redesign.
- **Files to modify:** src/click/core.py, src/click/exceptions.py, tests/test_options.py, tests/test_context.py, docs/options.md, docs/advanced.md
- **Suitable for automated Harbor task:** True
- **Unresolved risks:** Potential overlap with Cloup and compatibility questions around callbacks that mutate ctx.params.

### Evidence inspected

- `src/click/core.py` — `Parameter.handle_parse_result, Parameter.consume_value, Option`: parameter resolution handles individual values and same-name feature-switch arbitration, but has no cross-parameter constraint model.
- Test: `tests/test_options.py::test_bool_flag_group_parameter_source`
- Test: `tests/test_options.py::test_multiple_required`
- Documentation: `docs/options.md::Slot arbitration`
- Documentation: `docs/contrib.md::Third-party projects`

### Manual verification still required

- Define whether constraints run before callbacks and how they interact with prompts, envvars, defaults, and resilient parsing.
- Specify error ownership, help display, nested groups, duplicate parameter names, and introspection shape.
- Compare the public behavior and API design of Cloup before considering core inclusion.

**Ranking detail:** `{'evidence': 3, 'user_value': 3, 'distinctness': 3, 'feasibility': 1, 'overlap_penalty': -1}`

## Candidates requiring revision before task generation

### PTY-backed CliRunner mode

**Novelty confidence:** high
**Decision:** revise
**Why considered:** Add an opt-in pseudo-terminal runner mode that exercises TTY detection, interactive redraw, terminal sizing, signals, and color behavior while retaining Result capture and cleanup guarantees.
**Equivalent functionality:** No PTY mode exists; current capture replaces streams or file descriptors and reports `isatty` based on those streams.
**Existing API or extension:** Users can test through external PTY libraries or subprocess tools, but CliRunner itself has no terminal-device abstraction.
**Meaningful new capability:** Yes for terminal-heavy CLIs, because redraw and TTY branches cannot be faithfully exercised by ordinary StringIO or fd capture.
**Implementation feasibility:** Low for portable core support: Unix pty/os.openpty are available, but Windows, teardown, signals, resize, deadlocks, and optional dependencies are substantial.
**Standard-library capability check:** Unix Python exposes pty.openpty/pty.fork, os.openpty, selectors, and terminal process-group calls; the pty module is unavailable on Windows.
**Minimal scope:** Revise before Harbor: define an optional Unix-only PTY backend with explicit timeout/cleanup semantics, leaving current sys/fd modes unchanged.
**Files to modify:** src/click/testing.py, tests/test_testing.py, docs/testing.md, pyproject.toml
**Suitable for automated Harbor task:** False
**Unresolved risks:** Cross-platform support and test-runner hangs make an unbounded implementation unsafe for an automated task.

**Evidence:**
- `src/click/testing.py` — `CliRunner.invoke, CliRunner.isolation, _NamedTextIOWrapper`: CliRunner patches streams and captures sys/fd output but does not create a real PTY.
- Test: `tests/test_testing.py::test_cli_runner`
- Test: `tests/test_testing.py::test_nested_runner_fd_capture`
- Test: `tests/test_termui.py::test_progressbar_no_tty`
- Documentation: `docs/testing.md::Testing`
- Documentation: `docs/utils.md::Showing Progress Bars`

**Manual verification:**
- Assess platform support and whether a PTY dependency can remain optional, especially on Windows.
- Define timeout, signal, resize, subprocess, and teardown behavior without destabilizing existing capture modes.
- Compare with pytest's capfd/capsys and external PTY tools before committing to Click core.

### Opt-in async callback invocation

**Novelty confidence:** medium
**Decision:** revise
**Why considered:** Add an explicit async entry point, such as an async command runner or Context.invoke_async, that awaits coroutine callbacks while retaining Click's parameter conversion, nested context, error, and exit semantics.
**Equivalent functionality:** No equivalent callback execution path exists in Click 8.5.1; the normal path invokes callbacks synchronously.
**Existing API or extension:** Only an application-level wrapper such as asyncio.run can be used today. The inspected callback documentation and tests describe synchronous invocation.
**Meaningful new capability:** Yes, if deliberately opt-in: Click could preserve its parser/context/error machinery while awaiting user callbacks instead of returning an unawaited coroutine.
**Implementation feasibility:** Low-to-medium: asyncio.run/Runner and inspect.iscoroutinefunction exist, but running-loop ownership, nested commands, mixed sync/async trees, cancellation, exit handling, and cleanup are difficult.
**Standard-library capability check:** asyncio.run/Runner can own a loop, asyncio.get_running_loop detects an existing loop, and inspect.iscoroutinefunction identifies callbacks; none resolves nested Click invocation policy.
**Minimal scope:** Revise before Harbor: an explicit async entry point only, with one event-loop policy, coroutine callbacks, sync callback compatibility, nested Command invocation, and focused cleanup/error tests.
**Files to modify:** src/click/core.py, src/click/testing.py, tests/test_commands.py, tests/test_context.py, tests/test_testing.py, docs/advanced.md, docs/testing.md
**Suitable for automated Harbor task:** False
**Unresolved risks:** Adding an async API can imply broad support guarantees and may conflict with applications that already own an event loop.

**Evidence:**
- `src/click/core.py` — `Command.invoke, Context.invoke`: Command.invoke passes callbacks directly to the synchronous Context.invoke path; no coroutine detection or await path exists.
- Test: `tests/test_commands.py::test_other_command_invoke`
- Test: `tests/test_commands.py::test_other_command_forward`
- Documentation: `docs/advanced.md::Callbacks and Eager Options`
- Documentation: `docs/complex.md::Calling Convention`
- Documentation: `docs/api.md::Commands`

**Manual verification:**
- Confirm that async support belongs in Click core rather than an integration package.
- Define whether the API is async-only, how standalone exit behavior works, and how sync callbacks compose with async groups.
- Test running-loop environments, nested commands, async generators, cancellation, close callbacks, and Python version support.

### Public raw-token provenance for parsed parameters

**Novelty confidence:** medium
**Decision:** revise
**Why considered:** Expose the exact argv token positions and spelling that produced each parsed parameter value.
**Equivalent functionality:** No public token-position API exists, but applications can preserve argv and correlate known option declarations; the need is narrower than a general parser rewrite.
**Existing API or extension:** ParameterSource and ctx.params expose normalized values/source categories; custom parser or wrapper code can inspect argv before invoking Click.
**Meaningful new capability:** Security/audit tooling needs to report whether `--flag=value`, a short cluster, envvar, or default supplied a value.
**Implementation feasibility:** Medium if limited to a read-only ParsedParameter metadata object; aliases, nargs, prompts, envvars, and resilient parsing complicate it.
**Standard-library capability check:** The relevant Python standard-library primitives are available, but they do not define Click's public lifecycle, serialization, terminal, or policy semantics.
**Minimal scope:** Revise: define a stable read-only provenance record without exposing parser internals.
**Files to modify:** src/click/parser.py, src/click/core.py, tests/test_parser.py, tests/test_options.py, docs/options.md
**Suitable for automated Harbor task:** False
**Unresolved risks:** Token positions may be unavailable for envvars/defaults and can expose secrets from argv.

**Evidence:**
- `src/click/parser.py` — `OptionParser, ParsingState`: The parser tracks options and values internally but public parameter sources expose only source categories.
- Test: `tests/test_parser.py`
- Test: `tests/test_options.py`
- Documentation: `docs/options.md`
- Documentation: `docs/commands-and-groups.md`

**Manual verification:**
- Manually compare the proposed scope with Click's documented extension patterns and ecosystem packages.
- Confirm whether the stated user scenario can be supported without changing existing Click semantics.

## Rejected proposals from the initial discovery set

### Opt-in Python-annotation-driven parameter types

**Why considered:** Offer an opt-in decorator or helper that derives Click parameter types from function annotations, including supported unions, enums, literals, and container shapes, while leaving current inference unchanged by default.
**Equivalent functionality:** No annotation inspection occurs in the Click decorator/type pipeline; existing inference uses explicit type and default values.
**Existing API or extension:** Users can write a custom decorator that reads annotations or pass explicit ParamType/Choice values, but no first-party opt-in exists.
**Meaningful new capability:** Yes if kept opt-in and bounded: it would connect modern typing metadata to Click's existing conversion and completion system.
**Risks:** Forward references, postponed annotations, `Annotated`, unions, enums, literals, container arity, default conflicts, and Python-version typing behavior.
**Second-stage feasibility:** Medium-to-low: typing forms and decorator ordering are manageable, but unions, Annotated, forward references, containers, defaults, completion, and Python-version differences make the scope large.
**Second-stage scope:** Reject for Harbor as proposed. A future experiment would need to support only a documented subset, such as scalar int/float/bool/str annotations, behind an opt-in decorator.
**Second-stage unresolved risks:** This is primarily a convenience wrapper over existing APIs and could become a competing annotation framework rather than a core Click capability.
**Decision:** reject

**Evidence:**
- `src/click/types.py` — `_guess_type, convert_type`: type inference uses explicit type/default values and does not inspect callback annotations.
- `src/click/decorators.py` — `option, argument, _param_memo`: decorators construct parameters from declarations and kwargs rather than annotations.
- Test: `tests/test_types/test_convert_type.py`
- Test: `tests/test_basic.py::test_enum_choice`
- Documentation: `docs/parameter-types.md::How Click Infers a Type`
- Documentation: `docs/parameter-types.md::How to Implement Custom Types`

### Opt-in command execution middleware hooks

**Why considered:** Provide an explicit before/after/error hook layer around command and group execution, with access to Context and the resolved result, while preserving nested command ordering and cleanup semantics.
**Equivalent functionality:** No first-class middleware lifecycle exists; call_on_close is cleanup-only and callbacks wrap individual application functions.
**Existing API or extension:** Users can subclass Command/Group or write decorators, but those approaches do not provide one consistent nested execution lifecycle.
**Meaningful new capability:** Yes, if narrowly scoped to observation and deterministic lifecycle ordering rather than arbitrary callback replacement.
**Risks:** Nested groups, chain mode, exceptions, `ctx.invoke` forwarding, cleanup order, reentrancy, and interaction with the proposed async path.
**Second-stage feasibility:** Low-to-medium: the call path is centralized, but hook ordering across groups, chain mode, forwarded commands, errors, exits, and async execution is a major semantic design problem.
**Second-stage scope:** Reject for Harbor as currently framed. A defensible future scope would be observation-only hooks on one explicit Command/Context object, with no result replacement or global middleware.
**Second-stage unresolved risks:** The proposed hooks may duplicate decorators/subclassing and create surprising double invocation or cleanup behavior.
**Decision:** reject

**Evidence:**
- `src/click/core.py` — `Context.invoke, Command.invoke, Context.call_on_close`: execution and cleanup are centralized, but no public lifecycle hook surrounds callback invocation.
- Test: `tests/test_context.py::test_context_call_on_close`
- Test: `tests/test_commands.py::test_other_command_invoke`
- Documentation: `docs/advanced.md::Managing Resources`
- Documentation: `docs/extending-click.md::Custom Groups`

### Indeterminate progress mode for unknown-length iterables

**Why considered:** Add an explicit indeterminate mode to progressbar/ProgressBar that renders elapsed time and processed-item count without treating an unknown length as a one-item percentage bar.
**Equivalent functionality:** Partly yes: format_bar already renders an animated indeterminate bar when length is None, and show_pos can expose the processed count. It intentionally suppresses ETA without a total.
**Existing API or extension:** Users can pass show_pos=True and show_percent=False, or use update() with a known length. The docs recommend tqdm when requirements exceed Click's simple bar.
**Meaningful new capability:** Only a narrower explicit API for elapsed-time/rate reporting without a total would be new; the original broad indeterminate-mode proposal overlaps existing behavior.
**Risks:** Must preserve current animated rendering, non-TTY label-only output, update_min_steps, terminal resize, finish semantics, and custom bar_template behavior.
**Second-stage feasibility:** Medium, but the behavior is already substantially present and the remaining addition is incremental.
**Second-stage scope:** Reject; do not create a Harbor task from the broad proposal.
**Second-stage unresolved risks:** Would duplicate or alter existing animation, non-TTY behavior, update thresholds, and custom templates.
**Decision:** reject

**Evidence:**
- `src/click/_termui_impl.py` — `ProgressBar.__init__, ProgressBar.pct, ProgressBar.eta`: length can remain None; pct currently uses a one-item denominator and eta returns 0.
- `src/click/termui.py` — `progressbar`: public API exposes show_eta/show_percent/show_pos but no explicit indeterminate policy.
- Test: `tests/test_termui.py::test_progressbar_yields_all_items`
- Test: `tests/test_termui.py::test_progressbar_update`
- Documentation: `docs/utils.md::Showing Progress Bars`
- Documentation: `docs/api.md::Utilities/progressbar`

### Separate completion display text from inserted value

**Why considered:** Extend CompletionItem with an optional display field so a shell can show a short label or description while inserting the full value returned by the completer.
**Equivalent functionality:** Partly yes: CompletionItem already has help metadata, and built-in shells can display it. Path/File completion also delegates display to the shell.
**Existing API or extension:** Yes: custom ShellComplete subclasses can define a shell-specific protocol, and the FAQ explicitly directs display changes to the shell side.
**Meaningful new capability:** Potentially, but only for shells whose protocol supports distinct insertion and display text; it is not portable across Click's existing built-ins.
**Risks:** All four shell wire formats, escaping, custom completion classes, fallback to value, shell sorting, and the meaning of help must remain backward compatible.
**Second-stage feasibility:** Low-to-medium because all four wire formats and custom shell implementations would need a compatible contract.
**Second-stage scope:** Reject; the proposal is protocol/cosmetic work and relies on shell capabilities rather than a Click-wide capability.
**Second-stage unresolved risks:** Could duplicate help metadata and break custom completion formatters.
**Decision:** reject

**Evidence:**
- `src/click/shell_completion.py` — `CompletionItem, ShellComplete.format_completion`: CompletionItem has value/help metadata, but built-in formats receive no separate display value.
- `src/click/core.py` — `Command.shell_complete, Parameter.shell_complete`: command and parameter completion both produce CompletionItem values.
- Test: `tests/test_shell_completion.py::test_completion_item_data`
- Test: `tests/test_shell_completion.py::test_fish_format_completion_escapes_help`
- Test: `tests/test_shell_completion.py::test_powershell_format_completion_escapes_help`
- Documentation: `docs/shell-completion.md::Custom Type Completion`
- Documentation: `docs/faqs.md::Custom completions show the full value`

### Explicit configuration-file source for parameter defaults

**Why considered:** Provide an opt-in configuration-file loading hook that maps values into default_map, records a CONFIG_FILE parameter source, and preserves the documented precedence of command line, prompt, environment, and defaults.
**Equivalent functionality:** Yes at the value-loading level: default_map is already a first-class source, and the documentation explicitly says it can read values from a configuration file.
**Existing API or extension:** Yes: applications parse a file themselves and pass the resulting mapping through Context.default_map; no file-format dependency is required.
**Meaningful new capability:** A core file loader would add convenience, but a new ParameterSource alone would not add loading behavior and would create an API/precedence burden.
**Risks:** Format dependencies, missing or malformed files, nested groups, repeated values, type conversion, secrets, precedence, and the ordering guarantees of ParameterSource.
**Second-stage feasibility:** Low for core because format, dependency, security, and precedence policy are product choices outside Click's current scope.
**Second-stage scope:** Reject; no core Harbor task.
**Second-stage unresolved risks:** A new ParameterSource would add API complexity without solving file loading.
**Decision:** reject

**Evidence:**
- `src/click/core.py` — `Context.default_map, ParameterSource, Context.get_parameter_source`: default_map is a mapping-based source and ParameterSource has no configuration-file member.
- `src/click/types.py` — `Parameter.to_info_dict`: parameter metadata already exposes defaults and could document the new source.
- Test: `tests/test_defaults.py::test_parameter_source`
- Test: `tests/test_context.py::test_parameter_source`
- Documentation: `docs/commands-and-groups.md::Parameter Source Priority`
- Documentation: `docs/prompts.md::Dynamic Defaults for Prompts`

### First-class command aliases on Group

**Why considered:** Allow Group to declare exact aliases, and optionally unique prefix aliases, while keeping canonical command names in help, context metadata, and errors.
**Equivalent functionality:** No built-in aliases mapping exists, but the documented AliasedGroup example already implements prefix aliases and canonical names.
**Existing API or extension:** Yes: subclass Group.get_command and resolve_command, or use the repository's aliases example.
**Meaningful new capability:** A core API would reduce boilerplate, but it would mostly package an established extension pattern rather than add new semantics.
**Risks:** Exact versus prefix collisions, ambiguous aliases, help and completion visibility, lazy groups, CommandCollection, chained groups, and canonical context names.
**Second-stage feasibility:** Medium, but exact/prefix collisions, help, completion, lazy loading, CommandCollection, and canonical names require policy.
**Second-stage scope:** Reject; this is packaging an established extension pattern.
**Second-stage unresolved risks:** Core behavior could conflict with custom Group subclasses and existing aliases.
**Decision:** reject

**Evidence:**
- `src/click/core.py` — `Group.get_command, Group.resolve_command, Group.list_commands`: command lookup is centralized in Group and alias resolution currently requires subclass overrides.
- Test: `tests/test_commands.py::test_aliased_command_canonical_name`
- Test: `tests/typing/typing_aliased_group.py`
- Documentation: `docs/extending-click.md::Command Aliases`
- Documentation: `docs/api.md::Commands`

### Atomic output-file parameter mode

**Why considered:** Add an opt-in File/Path mode that writes to a temporary sibling and atomically replaces the destination on successful command completion.
**Equivalent functionality:** The required filesystem operations are available through Python and Click's custom type/context APIs; the proposed mode would be a policy wrapper.
**Existing API or extension:** A custom ParamType, callback, or application context manager can already create a temporary file and replace it.
**Meaningful new capability:** Safe writes are useful, but ownership of commit timing, permissions, symlinks, and multiple outputs is application-specific.
**Risks:** Changing when files become visible and how handles close could surprise existing commands.
**Second-stage feasibility:** Low-to-medium because Windows replacement, permissions, cancellation, and command failure cleanup are subtle.
**Second-stage scope:** Reject as a general File-mode feature; consider a separate focused library if demand is demonstrated.
**Second-stage unresolved risks:** Changing when files become visible and how handles close could surprise existing commands.
**Decision:** reject

**Evidence:**
- `src/click/types.py` — `File, Path`: File opens streams and Path validates filesystem values but neither owns commit semantics.
- Test: `tests/test_types/test_File.py`
- Test: `tests/test_types/test_Path.py`
- Documentation: `docs/handling-files.md`
- Documentation: `docs/parameter-types.md`

### Versioned machine-readable command schema export

**Why considered:** Export a stable JSON schema for commands, parameters, types, defaults, and completion metadata.
**Equivalent functionality:** The public info-dictionary traversal already exposes command and parameter metadata; a JSON wrapper would not add runtime capability.
**Existing API or extension:** to_info_dict is the existing introspection API and applications can serialize or normalize it.
**Meaningful new capability:** Consumers want a stable schema contract, but that is an API/versioning request around existing data.
**Risks:** Freezing internal metadata and exposing defaults or callbacks could create compatibility obligations.
**Second-stage feasibility:** Medium, with schema versioning and custom object serialization as the hard parts.
**Second-stage scope:** Reject as a serialization/documentation layer over to_info_dict.
**Second-stage unresolved risks:** Freezing internal metadata and exposing defaults or callbacks could create compatibility obligations.
**Decision:** reject

**Evidence:**
- `src/click/core.py` — `Context.to_info_dict, Command.to_info_dict`: Click already traverses command metadata into dictionaries.
- Test: `tests/test_info_dict.py`
- Documentation: `docs/complex.md`
- Documentation: `docs/api.md`

### Timeout-aware command invocation

**Why considered:** Provide an opt-in runner that aborts a command after a deadline and reports a Click-managed timeout error.
**Equivalent functionality:** A safe timeout requires an external process or cooperative async code, neither of which can be transparently added around arbitrary Click callbacks.
**Existing API or extension:** Applications can enforce subprocess or async timeouts; Python cannot safely interrupt arbitrary synchronous callbacks in a thread.
**Meaningful new capability:** The use case is legitimate but belongs in the hosting runtime or test harness rather than Click's command semantics.
**Risks:** Interrupted callbacks could corrupt files, locks, or application state.
**Second-stage feasibility:** Low because timeout, cleanup, signals, threads, and exit behavior cannot be made safe generically.
**Second-stage scope:** Reject; document subprocess/cooperative cancellation patterns if needed.
**Second-stage unresolved risks:** Interrupted callbacks could corrupt files, locks, or application state.
**Decision:** reject

**Evidence:**
- `src/click/core.py` — `Command.main, Context.invoke`: Command callbacks execute in the caller thread without deadline management.
- Test: `tests/test_commands.py`
- Test: `tests/test_testing.py`
- Documentation: `docs/commands-and-groups.md`
- Documentation: `docs/testing.md`

### Structured deprecation replacement metadata

**Why considered:** Allow commands and parameters to declare structured replacement metadata that can be rendered consistently in help, warnings, and introspection, rather than embedding free-form replacement text in deprecated strings.
**Equivalent functionality:** The core deprecation mechanism already supports a custom string and exposes it in help, warnings, and info dictionaries.
**Existing API or extension:** Yes: applications can put a replacement message in deprecated= and external tooling can establish its own convention.
**Meaningful new capability:** Probably not enough for core inclusion; it is mostly structured metadata around an existing message channel.
**Risks:** String/bool compatibility, localization, command aliases, parameter replacement syntax, and serialization of richer metadata.
**Second-stage feasibility:** Medium technically, low product value for core.
**Second-stage scope:** Reject as a minor metadata variation rather than a meaningful capability.
**Second-stage unresolved risks:** Localization and compatibility with existing free-form strings would complicate the API.
**Decision:** reject

**Evidence:**
- `src/click/core.py` — `Command.deprecated, Parameter.deprecated, _format_deprecated_suffix`: deprecation accepts bool or free-form str and appends/renders that text; no structured replacement field exists.
- Test: `tests/test_commands.py::test_deprecated_in_help_messages`
- Test: `tests/test_commands.py::test_deprecated_in_invocation`
- Test: `tests/test_options.py::test_deprecated_warning`
- Documentation: `docs/commands-and-groups.md::Deprecating Commands`
- Documentation: `docs/options.md::Value sources`

### Create-missing-directories Path option

**Why considered:** Add an opt-in Path/File flag that creates missing parent directories before opening an output path.
**Equivalent functionality:** A documented callback or custom type can perform the operation, so this is convenience rather than a new Click capability.
**Existing API or extension:** Callbacks and a custom ParamType can call pathlib.Path.mkdir before opening; Click intentionally separates validation from side effects.
**Meaningful new capability:** The desired behavior differs for input versus output, existing files, permissions, and dry-run modes.
**Risks:** Parsing would mutate the filesystem before callbacks or validation complete.
**Second-stage feasibility:** Medium, but side effects during parsing and race conditions make the API risky.
**Second-stage scope:** Reject; do not add filesystem mutation to generic parameter conversion.
**Second-stage unresolved risks:** Parsing would mutate the filesystem before callbacks or validation complete.
**Decision:** reject

**Evidence:**
- `src/click/types.py` — `Path.convert, File.convert`: Path validates and resolves paths while File handles opening.
- Test: `tests/test_types/test_Path.py`
- Test: `tests/test_types/test_File.py`
- Documentation: `docs/handling-files.md`
- Documentation: `docs/parameter-types.md`

### Completion provider timeout and cancellation policy

**Why considered:** Give shell completion a bounded timeout and standard cancellation result for slow custom providers.
**Equivalent functionality:** The call boundary is extensible but Python cannot safely preempt arbitrary provider code in-process; a timeout would require subprocess or async policy.
**Existing API or extension:** Providers can implement their own cache/timeout, and shells impose their own process lifecycle; no Click API can safely stop arbitrary Python code.
**Meaningful new capability:** The need is valid, but a generic timeout cannot guarantee cancellation or preserve provider state.
**Risks:** Partial results, leaked resources, and inconsistent shell behavior.
**Second-stage feasibility:** Low and coupled to the rejected async completion proposal.
**Second-stage scope:** Reject; leave timeout ownership to provider/application or shell integration.
**Second-stage unresolved risks:** Partial results, leaked resources, and inconsistent shell behavior.
**Decision:** reject

**Evidence:**
- `src/click/shell_completion.py` — `ShellComplete.get_completions, ShellComplete.complete`: Providers are called without a timeout policy.
- Test: `tests/test_shell_completion.py`
- Documentation: `docs/shell-completion.md`
- Documentation: `docs/faqs.md`

### Declarative help-section registration API

**Why considered:** Let extensions add named help sections and entries without replacing HelpFormatter or overriding format_help.
**Equivalent functionality:** The documented formatter extension seam can add sections; a registration API would duplicate it and risk ordering ambiguity.
**Existing API or extension:** formatter_class, HelpFormatter subclassing, command.format_help, and custom decorators already provide registration points.
**Meaningful new capability:** The request is API ergonomics for a formatting customization, not a missing command behavior.
**Risks:** Third-party formatters could receive duplicate sections or incompatible metadata.
**Second-stage feasibility:** Medium but inheritance and ordering would be difficult to standardize.
**Second-stage scope:** Reject as an extension wrapper/cosmetic change.
**Second-stage unresolved risks:** Third-party formatters could receive duplicate sections or incompatible metadata.
**Decision:** reject

**Evidence:**
- `src/click/formatting.py` — `HelpFormatter, HelpFormatter.section`: HelpFormatter already provides section and definition-list primitives.
- Test: `tests/test_formatting.py`
- Test: `tests/test_commands.py`
- Documentation: `docs/documentation.md`
- Documentation: `docs/extending-click.md`

### Per-command output encoding and error policy

**Why considered:** Configure output encoding and decoding-error handling as command or Context policy rather than relying on the process streams.
**Equivalent functionality:** The public stream and testing hooks already allow replacement/wrapping, so a command policy would mostly be a wrapper.
**Existing API or extension:** Applications can wrap streams or set environment/locale policy; CliRunner already controls isolated streams and charset behavior.
**Meaningful new capability:** Encoding is process/stream state and changing it per nested command risks corrupting shared output.
**Risks:** Nested commands could fight over stream wrappers and error handling.
**Second-stage feasibility:** Low-to-medium because stdout/stderr, pager, subprocess, and Windows console paths differ.
**Second-stage scope:** Reject; retain stream-level configuration.
**Second-stage unresolved risks:** Nested commands could fight over stream wrappers and error handling.
**Decision:** reject

**Evidence:**
- `src/click/_compat.py` — `get_text_stream, _NonClosingTextIOWrapper`: Click normalizes text streams but does not expose command-level encoding policy.
- Test: `tests/test_utils/test_echo.py`
- Test: `tests/test_testing.py`
- Documentation: `docs/unicode-support.md`
- Documentation: `docs/testing.md`

### First-class entry-point command discovery

**Why considered:** Discover and register Group commands from installed package entry points with deterministic names and load errors.
**Equivalent functionality:** The documented entry-point pattern and CommandCollection already cover composition; core discovery would mainly package application bootstrap code.
**Existing API or extension:** Entry-point loading and CommandCollection can be implemented by applications, and extending Group is documented.
**Meaningful new capability:** The missing convenience is automatic packaging integration, not command execution capability.
**Risks:** Import-time side effects and nondeterministic plugin failures would become core behavior.
**Second-stage feasibility:** Medium, but entry-point group naming, import failures, packaging tools, and lazy loading require policy outside Click.
**Second-stage scope:** Reject; retain the documented entry-point and CommandCollection extension pattern.
**Second-stage unresolved risks:** Import-time side effects and nondeterministic plugin failures would become core behavior.
**Decision:** reject

**Evidence:**
- `src/click/core.py` — `CommandCollection, Group`: Click can merge explicit sources but does not own package discovery.
- Test: `tests/test_commands.py`
- Test: `tests/test_custom_classes.py`
- Documentation: `docs/entry-points.md`
- Documentation: `docs/extending-click.md`

### Progress-bar cancellation protocol

**Why considered:** Allow a progress bar to stop iteration through a documented cancellation predicate or token.
**Equivalent functionality:** Cancellation belongs to the iterable or application control flow; the progress display does not own the work source.
**Existing API or extension:** The iterable can already stop itself or raise an application-defined exception; signal and timeout policy are external concerns.
**Meaningful new capability:** A progress bar cannot safely decide whether stopping is valid or how resources should close.
**Risks:** Silent partial completion could be mistaken for success.
**Second-stage feasibility:** Medium but semantically ambiguous for context-manager cleanup and partial results.
**Second-stage scope:** Reject; keep cancellation in the producer/application.
**Second-stage unresolved risks:** Silent partial completion could be mistaken for success.
**Decision:** reject

**Evidence:**
- `src/click/_termui_impl.py` — `ProgressBar.__iter__, ProgressBar.update`: Iteration owns the source loop and currently yields until the iterable ends.
- Test: `tests/test_termui.py`
- Documentation: `docs/utils.md`

### Progress-bar rate callback

**Why considered:** Expose a documented callback or metric object for processed count, elapsed time, rate, and ETA updates.
**Equivalent functionality:** Subclassing or wrapping ProgressBar already exposes update points, so a callback would be an observability convenience.
**Existing API or extension:** ProgressBar is subclassable and users can wrap iteration or use a separate metrics library; this does not add terminal capability.
**Meaningful new capability:** Structured progress metrics are useful but are not a missing user-facing Click behavior.
**Risks:** Callbacks could slow rendering or fail commands unexpectedly.
**Second-stage feasibility:** Medium, with callback frequency and exception semantics to define.
**Second-stage scope:** Reject as an observability wrapper rather than a core feature.
**Second-stage unresolved risks:** Callbacks could slow rendering or fail commands unexpectedly.
**Decision:** reject

**Evidence:**
- `src/click/_termui_impl.py` — `ProgressBar.update, ProgressBar.eta`: The implementation computes timing and ETA internally but does not publish metrics.
- Test: `tests/test_termui.py`
- Documentation: `docs/utils.md`
- Documentation: `docs/api.md`

### Prompt history and persistent default provider

**Why considered:** Add a first-class history-backed prompt provider that supplies prior values and persists them across invocations.
**Equivalent functionality:** The prompt API already accepts a dynamic default and conversion callback; persistent history is an application policy.
**Existing API or extension:** prompt default, value_proc, and application-managed readline/history can implement this; persistence format and privacy are outside Click.
**Meaningful new capability:** The feature would need storage, redaction, locking, and terminal backend policy rather than Click parsing.
**Risks:** Secrets could be persisted accidentally and concurrent processes could corrupt history.
**Second-stage feasibility:** Low-to-medium with security and platform-specific readline behavior.
**Second-stage scope:** Reject; do not make prompt persistence a Click core responsibility.
**Second-stage unresolved risks:** Secrets could be persisted accidentally and concurrent processes could corrupt history.
**Decision:** reject

**Evidence:**
- `src/click/termui.py` — `prompt, confirm`: Prompt reads a value and applies conversion but has no history store.
- Test: `tests/test_utils/test_prompt.py`
- Documentation: `docs/prompts.md`
- Documentation: `docs/utils.md`

### Built-in structured CLI error output

**Why considered:** Offer an opt-in JSON error renderer preserving exception class, parameter, command path, usage, and exit code.
**Equivalent functionality:** Exception subclasses, show(), and standalone_mode=False already provide the data and interception points needed for an application renderer.
**Existing API or extension:** Applications can subclass ClickException or intercept standalone_mode and serialize exception attributes.
**Meaningful new capability:** The missing part is a standardized wire contract, not an inability to obtain error information.
**Risks:** A JSON contract would constrain future exception fields and break custom exception renderers.
**Second-stage feasibility:** Medium, but every exception and localization path would need a schema.
**Second-stage scope:** Reject; keep rendering policy in the application or an integration package.
**Second-stage unresolved risks:** A JSON contract would constrain future exception fields and break custom exception renderers.
**Decision:** reject

**Evidence:**
- `src/click/exceptions.py` — `ClickException, UsageError, BadParameter`: Errors already retain context and render through show().
- Test: `tests/test_basic.py`
- Test: `tests/test_exceptions/test_FileError.py`
- Documentation: `docs/exceptions.md`
- Documentation: `docs/advanced.md`

### Async shell-completion providers

**Why considered:** Allow a completion provider to await network or filesystem work under an explicit completion event-loop policy.
**Equivalent functionality:** An application can wrap a synchronous provider with asyncio.run, and the proposal shares event-loop policy with async command execution.
**Existing API or extension:** Custom ShellComplete or shell_complete methods can call an application-owned asyncio adapter; this also overlaps the async callback candidate.
**Meaningful new capability:** The gap is real for network completion, but shell completion processes have strict latency and protocol constraints.
**Risks:** Completion hangs or leaked loops would affect every shell invocation.
**Second-stage feasibility:** Low due to loop ownership, cancellation, timeouts, shell latency, and sync/async provider mixing.
**Second-stage scope:** Reject as overlapping async infrastructure; do not split it from async callback support.
**Second-stage unresolved risks:** Completion hangs or leaked loops would affect every shell invocation.
**Decision:** reject

**Evidence:**
- `src/click/shell_completion.py` — `ShellComplete.get_completions, shell_complete`: Completion dispatch is synchronous and invokes ParamType/command completion methods directly.
- Test: `tests/test_shell_completion.py`
- Documentation: `docs/shell-completion.md`
- Documentation: `docs/extending-click.md`

### Explicit post-parse validation phase hook

**Why considered:** Run a command-level validation hook after all parameter values are available but before the callback executes.
**Equivalent functionality:** This is a wrapper around command callbacks and directly overlaps declarative parameter constraints.
**Existing API or extension:** A callback or the declarative constraints candidate can already validate after parsing; a hook is a narrower duplicate of that feature.
**Meaningful new capability:** No independent capability remains once constraints have a defined validation phase.
**Risks:** Duplicate validation and callback side effects could change error ordering.
**Second-stage feasibility:** Medium technically, but it would create competing validation order semantics.
**Second-stage scope:** Reject and incorporate phase ordering into the constraints design only.
**Second-stage unresolved risks:** Duplicate validation and callback side effects could change error ordering.
**Decision:** reject

**Evidence:**
- `src/click/core.py` — `Command.invoke, Context.params`: Values are parsed before callback invocation but no dedicated validation phase exists.
- Test: `tests/test_commands.py`
- Test: `tests/test_options.py`
- Documentation: `docs/advanced.md`
- Documentation: `docs/options.md`

### Scoped signal lifecycle hooks for commands

**Why considered:** Install opt-in pre-callback and cancellation hooks that translate selected OS signals into Click cleanup and exit behavior.
**Equivalent functionality:** The standard signal module plus Click's cleanup hooks provide the primitives; Click cannot choose application-wide signal ownership safely.
**Existing API or extension:** Applications can use signal.signal, Context.call_on_close, and Abort; middleware and async proposals also overlap lifecycle ownership.
**Meaningful new capability:** The desired composition is useful but conflicts with existing signal handlers, threads, and nested invocations.
**Risks:** Overwriting handlers or handling signals in non-main threads would be breaking and unsafe.
**Second-stage feasibility:** Low due to process-global signal state and platform differences.
**Second-stage scope:** Reject as an application lifecycle concern.
**Second-stage unresolved risks:** Overwriting handlers or handling signals in non-main threads would be breaking and unsafe.
**Decision:** reject

**Evidence:**
- `src/click/core.py` — `Context.call_on_close, Command.main`: Click has cleanup and abort handling but no command-scoped signal registration API.
- Test: `tests/test_abort_interrupt.py`
- Test: `tests/test_context.py`
- Documentation: `docs/exceptions.md`
- Documentation: `docs/advanced.md`

### Named terminal style theme registry

**Why considered:** Register reusable named color/style themes and select them consistently for echo, prompts, help, and progress output.
**Equivalent functionality:** A small application helper already supplies named styles, and output APIs accept explicit styling.
**Existing API or extension:** Applications can define style helper functions or use custom HelpFormatter; this is presentation configuration rather than command capability.
**Meaningful new capability:** The benefit is consistency/convenience, not functionality unavailable through Click APIs.
**Risks:** Theme globals could leak across commands and break existing explicit colors.
**Second-stage feasibility:** Medium but would need color capability, inheritance, and precedence rules.
**Second-stage scope:** Reject as cosmetic/configuration work.
**Second-stage unresolved risks:** Theme globals could leak across commands and break existing explicit colors.
**Decision:** reject

**Evidence:**
- `src/click/utils.py` — `style, echo`: Style is a direct formatting helper with explicit keyword attributes.
- Test: `tests/test_utils/test_style.py`
- Test: `tests/test_utils/test_echo.py`
- Documentation: `docs/utils.md`
- Documentation: `docs/documentation.md`

## Automated repository-derived observations

The following observations are derived from measured public-symbol coverage gaps. They are classified separately from feature hypotheses and are excluded from task generation. Automated novelty verification remains false.

### Repository observation: undocumented_public_api in src/click/_compat.py

**Rank:** 1
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/_termui_impl.py

**Rank:** 2
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/_winconsole.py

**Rank:** 3
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/core.py

**Rank:** 4
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/exceptions.py

**Rank:** 5
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/formatting.py

**Rank:** 6
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/globals.py

**Rank:** 7
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/parser.py

**Rank:** 8
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/shell_completion.py

**Rank:** 9
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/termui.py

**Rank:** 10
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/testing.py

**Rank:** 11
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/types.py

**Rank:** 12
**Score:** 7
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/_compat.py

**Rank:** 13
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/_termui_impl.py

**Rank:** 14
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/_winconsole.py

**Rank:** 15
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/core.py

**Rank:** 16
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/decorators.py

**Rank:** 17
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/exceptions.py

**Rank:** 18
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/formatting.py

**Rank:** 19
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/globals.py

**Rank:** 20
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/parser.py

**Rank:** 21
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/shell_completion.py

**Rank:** 22
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/testing.py

**Rank:** 23
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/types.py

**Rank:** 24
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/utils.py

**Rank:** 25
**Score:** 7
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/_textwrap.py

**Rank:** 26
**Score:** 6
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: undocumented_public_api in src/click/utils.py

**Rank:** 27
**Score:** 6
**Classification:** Documentation improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Document the uncovered public API and its supported usage.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/_textwrap.py

**Rank:** 28
**Score:** 6
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

### Repository observation: untested_public_api in src/click/termui.py

**Rank:** 29
**Score:** 6
**Classification:** Missing test / test coverage improvement
**Feature candidate:** False
**Novelty verified automatically:** False
**Behavior hypothesis:** Add targeted tests for the uncovered public API.
**Evidence validation missing:** none

## Explicit exclusions

- `Context.to_info_dict` and parameter metadata export: already implemented and tested.
- Environment variables, `default_map`, prompts, and parameter-source inspection: already implemented.
- Built-in Bash, Zsh, Fish, and PowerShell completion: already implemented.
- AST-only unmatched names, bug fixes, duplicates, and vague requests: excluded without concrete source/documentation evidence.
