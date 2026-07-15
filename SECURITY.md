# Security Policy

## Reporting a vulnerability

Please do not disclose security vulnerabilities through public issues. Report them privately to the repository owner with a minimal reproduction, affected version, and impact assessment.

## Scope

Particular care is required around model-serving credentials, untrusted model output, artifact paths, and solver execution. OpenOR-Synth intentionally validates structured IR and does not execute LLM-generated Python.
