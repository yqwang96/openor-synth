# OpenOR-Synth

OpenOR-Synth is a solver-guided, auditable pipeline for synthesizing LP/MILP training data for optimization modelling. It treats a canonical typed intermediate representation (IR) as the only mathematical source of truth: language models may render, reconstruct, diagnose, or repair a model, but deterministic validation and open-source solvers decide whether a record is accepted.

The project is designed for experiments in which data quality, structure generalization, repair ability, and target-token efficiency matter more than answer-only accuracy.

## Why OpenOR-Synth?

Optimization datasets often contain one or more of the following problems: undocumented model assumptions, natural-language paraphrases that change the mathematics, solver-unverified generated examples, and train/test leakage across parameter variants. OpenOR-Synth addresses these risks with:

- a canonical LP/MILP IR instead of executable model code as the semantic truth;
- programmatic templates and registered mutation operators for controlled augmentation;
- HiGHS + CBC dual-solver verification with independent residual checks;
- programmatic error injection paired with verifiable JSON Patch repairs;
- lineage- and template-aware dataset governance;
- optional LLM roles for `IR → text → IR` round-trip validation;
- content-addressed artifacts, SQLite/WAL workflow state, and resumable stages.

## Architecture

```text
Templates / seed registry
        │
        ▼
Canonical Instance IR ──► IR lint ──► HiGHS + CBC certificates
        │                                      │
        │                                      ▼
        │                             accepted / rejected
        ▼
Parameter, structural, and negative mutations
        │
        ▼
Optional LLM semantic layer
  Renderer:       IR → business problem text
  Reconstructor:  text → candidate IR
  Critic/Repair:  error IR + feedback → JSON Patch
        │
        ▼
Round-trip gate ──► accepted / quarantined
        │
        ▼
License filter, deduplication, lineage/template split, export
        │
        ▼
Token-budgeted SFT preparation and strict semantic evaluation
```

## Current implementation

The repository currently implements the core of Phases 0–6 from the project plan.

| Area | Included |
| --- | --- |
| Typed IR and validation | Strict Pydantic IR, canonical hashes, JSON diff, feasibility checks, IR lint |
| Solvers | PuLP-backed HiGHS and CBC adapters, certificates, residual checks, dual-solver gate |
| Template data synthesis | 8 LP/MILP families: production, transportation, assignment, blending, knapsack, network flow, workforce, and capacitated facility location |
| Augmentation | 8 parameter, 6 structural, and 10 negative/error operators |
| Data governance | License allow-list, exact IR/text deduplication, connected lineage/template splits, manifests, audits |
| LLM semantic layer | OpenAI-compatible client, persistent cache, schema retry, Renderer, Reconstructor, Critic/Repair contracts, round-trip quarantine gate |
| Workflow | SQLite/WAL stage attempts, idempotency keys, resumable solver and optional LLM stages |
| Experiment utilities | Target-token sampler, strict semantic evaluator, result summarizer, SFT manifest preparation |

The LLM and LoRA components are tested with mock transports. Running them against a real model server or GPU training environment requires the corresponding local deployment and runtime configuration.

## Installation

Python 3.10+ is required. HiGHS is installed through the development extra.

```bash
python -m pip install -e '.[dev]'
pytest -q
ruff check openor_synth tests scripts
```

## Quick start: verified synthetic IR data

Generate programmatic LP/MILP instances and mutations. The pilot config uses all eight template families and records content-addressed artifacts under `artifacts/`.

```bash
python scripts/generate_dataset.py \
  --config configs/generation_pilot.yaml \
  --run-id pilot_v1 \
  --instances-per-family 1
```

Curate the generation manifest into records that passed the initial acceptance gate:

```bash
python scripts/curate_dataset.py \
  --run-dir runs/generation/pilot_v1 \
  --output artifacts/datasets/pilot_v1
```

Build leakage-safe splits, then audit them:

```bash
python scripts/build_splits.py \
  --dataset artifacts/datasets/pilot_v1/records.jsonl \
  --output-dir artifacts/datasets/pilot_v1_splits \
  --seed 42

python scripts/audit_dataset.py \
  --dataset-dir artifacts/datasets/pilot_v1_splits \
  --require-dual-solver
```

The split builder treats records sharing either a `lineage_id` or `template_id` as one connected split component. This prevents structural children, parameter variants, and alternate views from leaking across train, validation, and heldout sets.

## Optional LLM semantic layer

The pipeline expects OpenAI-compatible services at:

```text
POST <base_url>/chat/completions
```

Add a `models` section to a generation config. Keep secrets in environment variables rather than YAML.

```yaml
models:
  renderer:
    base_url: http://model-host:8001/v1
    model: your-renderer-model
    revision: immutable-model-revision
    temperature: 0.8
    timeout_seconds: 120
  reconstructor:
    base_url: http://model-host:8002/v1
    model: your-reconstructor-model
    revision: immutable-model-revision
    temperature: 0.1
    timeout_seconds: 120
  critic:
    base_url: http://model-host:8003/v1
    model: your-critic-model
    revision: immutable-model-revision
    api_key_env: OPENOR_CRITIC_API_KEY
    temperature: 0.1
    timeout_seconds: 120
```

When `models` is configured, the recoverable workflow adds:

```text
CROSS_SOLVER_VERIFIED
  → TEXT_RENDERED
  → ROUNDTRIP_VERIFIED
  → ACCEPTED | QUARANTINED
```

Schema failures receive bounded schema-only retries. A failed retry budget or a semantic mismatch is quarantined with its model-output artifacts; it is never exported as SFT data.

## Recoverable workflow

Submit JSONL records containing `record_id`, `lineage_id`, and `ir` (or `repaired_ir`) to the workflow:

```bash
python scripts/run_workflow.py \
  --config configs/generation_pilot.yaml \
  --records artifacts/datasets/pilot_v1_splits/train.jsonl
```

Resume unfinished stages after an interruption:

```bash
python scripts/resume_generation.py \
  --config configs/generation_pilot.yaml
```

Each stage uses an idempotency key derived from the stage name, input hash, config hash, and code revision. Successful stages are not executed twice.

## Training and evaluation

Export SFT data after records contain verified natural-language questions:

```bash
python scripts/export_training_data.py \
  --dataset-dir artifacts/datasets/pilot_v1_splits \
  --split train \
  --format nl_to_ir \
  --output data/train/openor_synth_nl_to_ir.jsonl
```

Prepare a target-token-budgeted LoRA run:

```bash
python scripts/train_sft.py \
  --dataset data/train/openor_synth_nl_to_ir.jsonl \
  --output-dir runs/training/m1_seed42 \
  --base-model your-open-weight-model \
  --max-target-tokens 2000000 \
  --target-tokens-per-batch 65536 \
  --dry-run
```

`train_sft.py` currently creates a reproducible training manifest and selected token-budgeted dataset. Launching distributed LoRA requires a project-specific Transformers/PEFT/Accelerate runtime on the training server.

Evaluate candidate IR predictions using strict semantic pass@1:

```bash
python scripts/evaluate_model.py \
  --predictions predictions.jsonl \
  --output runs/evaluation/m1.jsonl

python scripts/report_experiments.py \
  --results runs/evaluation/combined_results.jsonl \
  --output runs/evaluation/summary.json
```

Strict pass requires valid IR structure, dual-solver optimality for both candidate and reference, and exact semantic agreement. Matching only the final objective value is insufficient.

## Planned experiment matrix

All methods should use the same student model, LoRA recipe, evaluation protocol, and actual assistant target-token budget.

| ID | Training data |
| --- | --- |
| B0 | Base model without training |
| B1 | Original public training seeds |
| B2 | Seeds plus ordinary LLM paraphrases |
| B3 | Unverified LLM-generated candidates |
| M1 | Full OpenOR-Synth data |

Key ablations remove structural mutations, round-trip checking, repair data, the second solver, or the independent critic.

## Project layout

```text
openor_synth/
  ir/           # Canonical LP/MILP representation and deterministic checks
  templates/    # Programmatic problem families
  mutations/    # Parameter, structural, and negative operators
  solvers/      # HiGHS/CBC compilation and verification
  llm/          # OpenAI-compatible client, retry, critic contracts
  render/       # Renderer, reconstructor, and round-trip gate
  workflow/     # SQLite-backed resumable state machine
  curation/     # License, deduplication, split, and manifest logic
  training/     # Target-token sampling
  evaluation/   # Strict semantic evaluation
scripts/        # Generation, curation, split, workflow, export, and experiment CLIs
configs/        # Reproducible YAML configurations
tests/          # Unit and integration-style smoke tests
```

## Reproducibility and safety

- Do not execute LLM-generated Python as a validation mechanism.
- Treat all LLM output as a candidate until deterministic gates accept it.
- Store secrets only in environment variables; do not write them to config or manifests.
- Lock model revisions, solver versions, configurations, and dataset hashes for publication runs.
- Keep heldout splits locked until model, prompt, tolerance, and checkpoint-selection rules are frozen.

## Status

This is an active research-engineering implementation. The deterministic IR, solver, augmentation, governance, workflow, and evaluation foundations are implemented and tested. The remaining operational work is to connect real model-serving endpoints, generate language-grounded records at scale, run GPU LoRA training, and execute the full multi-seed experiment matrix.
