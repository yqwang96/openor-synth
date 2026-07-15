# Contributing

Thanks for contributing to OpenOR-Synth.

## Development setup

```bash
python -m pip install -e '.[dev]'
pytest -q
ruff check openor_synth tests scripts
```

## Contribution guidelines

- Keep the canonical IR and deterministic solver checks as the semantic source of truth.
- Add or update tests for every template, mutation operator, workflow stage, or data-governance rule.
- Do not execute LLM-generated Python as part of validation.
- Preserve lineage, prompt, solver, and artifact provenance in new workflow stages.
- Keep secrets out of source control, YAML configurations, artifacts, and manifests.
- Run the test suite and Ruff before opening a pull request.

## Pull requests

Use a focused branch and describe the problem, design, validation, and any impact on dataset compatibility or reproducibility. Changes to split logic, solver tolerances, prompts, or evaluation rules should include migration notes and regression coverage.
