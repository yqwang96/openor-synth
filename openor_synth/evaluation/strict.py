from __future__ import annotations

from dataclasses import asdict, dataclass

from openor_synth.ir import InstanceIR
from openor_synth.render import verify_roundtrip
from openor_synth.solvers.verify import verify_dual_solver


@dataclass(frozen=True)
class StrictSemanticResult:
    passed: bool
    error_code: str | None
    structural_differences: tuple[dict, ...]
    candidate_solver_accepted: bool
    reference_solver_accepted: bool

    def to_dict(self) -> dict:
        return asdict(self)


def evaluate_strict_semantics(candidate: InstanceIR, reference: InstanceIR, *, primary: str = "highs", secondary: str = "cbc", timeout_seconds: float = 30) -> StrictSemanticResult:
    report = verify_roundtrip(reference, candidate)
    candidate_ok, _ = verify_dual_solver(candidate, primary=primary, secondary=secondary, timeout_seconds=timeout_seconds)
    reference_ok, _ = verify_dual_solver(reference, primary=primary, secondary=secondary, timeout_seconds=timeout_seconds)
    if not candidate_ok:
        return StrictSemanticResult(False, "CANDIDATE_SOLVER_FAILED", report.differences, candidate_ok, reference_ok)
    if not reference_ok:
        return StrictSemanticResult(False, "REFERENCE_SOLVER_FAILED", report.differences, candidate_ok, reference_ok)
    if not report.passed:
        return StrictSemanticResult(False, "SEMANTIC_MISMATCH", report.differences, candidate_ok, reference_ok)
    return StrictSemanticResult(True, None, (), candidate_ok, reference_ok)
