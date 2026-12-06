# BenchForge

**Automated Benchmark Generation and Validation Pipeline**

BenchForge is a prototype pipeline for generating and validating software engineering benchmarks from real-world open-source repositories.

Built for **Track 1** of the Innodata AI Hackathon, BenchForge uses Harbor and the Pallets Click repository.

## Project Workflow

1. Repository analysis
2. Gap discovery
3. Candidate generation
4. Human review
5. Opportunity investigation
6. Harbor task packaging
7. Oracle and NOP validation

## Demonstrated Benchmark

- **Task:** Declarative Parameter Constraints
- **Target repository:** Pallets Click
- **Baseline version:** Click 8.5.1
- **Baseline commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

## Validation Results

Fresh Harbor validation was completed for the current 27-test package.

| Validation | NOP | Oracle |
|---|---:|---:|
| Feature tests | Failed (expected) | Passed |
| Regression tests | Passed | Passed |
| Reward | 0.0 | 1.0 |
| Exceptions | 0 | 0 |

Additional checks:
- Harbor task lint: Passed
- Local pipeline tests: 16 passed
- Local Click regression suite: 2458 passed, 24 skipped, 1 xfailed

The local Click regression count above is separate from the expected summary recorded
for the benchmark's containerized regression command in
`generated_tasks/declarative-parameter-constraints/pass_to_pass.json`.

Historical 25-test validation snapshots are preserved in
`evidence/final-oracle/` and `evidence/final-nop/`.

## Pipeline Components

- `pipeline/analyze_repo.py`
- `pipeline/discover_gaps.py`
- `pipeline/generate_candidates.py`
- `pipeline/investigate_opportunities.py`

## Technology Stack

Python, Harbor, Docker, Pytest, CTRF, JSON, TOML, Git and GitHub.

## Run the Benchmark

From the project root, with Harbor and Docker configured:

```bash
.venv/bin/harbor lint generated_tasks/declarative-parameter-constraints
.venv/bin/harbor run --agent oracle --path generated_tasks/declarative-parameter-constraints
.venv/bin/harbor run --agent nop --path generated_tasks/declarative-parameter-constraints
```

Run the BenchForge tests with `pytest tests`, not bare `pytest`; the task
contains a vendored Click test tree whose duplicate test module names conflict
with the implementation checkout during repository-wide collection.

## Repository Structure

- `pipeline/` – Benchmark-generation pipeline
- `prototypes/` – Experimental prototypes
- `generated_tasks/` – Harbor benchmark task
- `evidence/` – Final validation evidence
- `reports/` – Analysis and review reports
- `tests/` – Pipeline tests

The benchmark includes a vendored copy of Click for reproducible task execution. Its license is included with the source.

## Attribution

This project uses the open-source Pallets Click repository.
