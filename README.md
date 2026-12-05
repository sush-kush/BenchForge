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

| Validation | Result |
|---|---:|
| Harbor lint | Passed |
| Oracle reward | 1.0 |
| Oracle feature tests | 25/25 passed |
| NOP reward | 0.0 |
| NOP feature tests | 0/25 passed |
| Oracle and NOP exceptions | 0 |

Final evidence is available in `evidence/final-oracle/` and `evidence/final-nop/`.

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
harbor lint generated_tasks/declarative-parameter-constraints
harbor run --agent oracle --path generated_tasks/declarative-parameter-constraints
harbor run --agent nop --path generated_tasks/declarative-parameter-constraints

```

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
