from __future__ import annotations

from dataclasses import dataclass

from openor_synth.ir import InstanceIR
from openor_synth.llm import SchemaRetriesExhausted
from openor_synth.render.renderer import RenderedProblem, Renderer
from openor_synth.render.roundtrip import Reconstructor, RoundtripReport, verify_roundtrip


@dataclass(frozen=True)
class RoundtripGateResult:
    state: str
    rendered: RenderedProblem | None
    report: RoundtripReport | None
    error_code: str | None
    prompt_hashes: tuple[str, ...]
    schema_repairs: int


class RoundtripGate:
    def __init__(self, renderer: Renderer, reconstructor: Reconstructor, max_schema_repairs: int) -> None:
        self.renderer = renderer
        self.reconstructor = reconstructor
        self.max_schema_repairs = max_schema_repairs

    def evaluate(self, reference: InstanceIR, view_type: str = "prose") -> RoundtripGateResult:
        try:
            rendered_result = self.renderer.render_with_audit(reference, view_type, self.max_schema_repairs)
            rendered = rendered_result.value
            if not isinstance(rendered, RenderedProblem):
                raise TypeError("renderer response schema mismatch")
            reconstructed_result = self.reconstructor.reconstruct_with_audit(rendered.text, self.max_schema_repairs)
            reconstructed = reconstructed_result.value.as_ir()
            report = verify_roundtrip(reference, reconstructed)
            completions = (*rendered_result.completions, *reconstructed_result.completions)
            return RoundtripGateResult(
                state="ACCEPTED" if report.passed else "QUARANTINED",
                rendered=rendered,
                report=report,
                error_code=None if report.passed else "ROUNDTRIP_SEMANTIC_MISMATCH",
                prompt_hashes=tuple(item.prompt_hash for item in completions),
                schema_repairs=rendered_result.schema_repairs + reconstructed_result.schema_repairs,
            )
        except SchemaRetriesExhausted as error:
            return RoundtripGateResult(
                state="QUARANTINED",
                rendered=None,
                report=None,
                error_code="LLM_SCHEMA_RETRIES_EXHAUSTED",
                prompt_hashes=tuple(item.prompt_hash for item in error.completions),
                schema_repairs=self.max_schema_repairs,
            )
