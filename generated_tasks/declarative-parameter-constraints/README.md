
# Declarative Parameter Constraints

A Harbor benchmark task demonstrating declarative validation constraints for parameters in the Pallets Click Python CLI framework.

## Benchmark Details

- **Framework:** Harbor
- **Target project:** Pallets Click
- **Baseline version:** Click 8.5.1
- **Feature:** Declarative Parameter Constraints
- **Acceptance tests:** 27

## Task Overview

The benchmark evaluates an implementation that introduces declarative constraints for Click parameters.

The task includes:
- Task instructions in `instruction.md`
- Docker environment in `environment/`
- Acceptance and regression tests in `tests/`
- Reference implementation in `solution/`
- Benchmark configuration in `task.toml`

## Validation Results

| Agent | Reward | Feature Tests | Regression Tests |
|---|---:|---:|---:|
| Oracle | 1.0 | Passed | Passed |
| NOP | 0.0 | Failed (expected) | Passed |

Both current validation runs completed without exceptions.
The package contains 27 acceptance tests.

## Run from the Project Root

```bash
.venv/bin/harbor lint generated_tasks/declarative-parameter-constraints
.venv/bin/harbor run --agent oracle --path generated_tasks/declarative-parameter-constraints
.venv/bin/harbor run --agent nop --path generated_tasks/declarative-parameter-constraints
```

## Source Attribution

This task uses the open-source Pallets Click project. The vendored source includes its license.
