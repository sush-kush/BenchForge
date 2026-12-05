
# Declarative Parameter Constraints

A Harbor benchmark task demonstrating declarative validation constraints for parameters in the Pallets Click Python CLI framework.

## Benchmark Details

- **Framework:** Harbor
- **Target project:** Pallets Click
- **Baseline version:** Click 8.5.1
- **Feature:** Declarative Parameter Constraints
- **Acceptance tests:** 25

## Task Overview

The benchmark evaluates an implementation that introduces declarative constraints for Click parameters.

The task includes:
- Task instructions in `instruction.md`
- Docker environment in `environment/`
- Acceptance and regression tests in `tests/`
- Reference implementation in `solution/`
- Benchmark configuration in `task.toml`

## Validation Results

| Agent | Reward | Feature Tests |
|---|---:|---:|
| Oracle | 1.0 | 25/25 passed |
| NOP | 0.0 | 0/25 passed |

Both final validation runs completed without exceptions.

## Run from the Project Root

```bash
harbor lint generated_tasks/declarative-parameter-constraints
harbor run --agent oracle --path generated_tasks/declarative-parameter-constraints
harbor run --agent nop --path generated_tasks/declarative-parameter-constraints
```

## Source Attribution

This task uses the open-source Pallets Click project. The vendored source includes its license.
