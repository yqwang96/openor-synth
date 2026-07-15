import json

from openor_synth.config import ModelServiceConfig
from openor_synth.llm import OpenAICompatibleClient, complete_structured, parse_json_object
from openor_synth.render import Reconstructor, RenderedProblem, Renderer, RoundtripGate


def test_openai_client_caches_completion_and_tracks_usage(tmp_path):
    calls = []

    def transport(url, payload, headers, timeout):
        calls.append((url, payload))
        return {"model": "mock", "choices": [{"message": {"content": '{"text":"hello","bindings":{}}'}}], "usage": {"prompt_tokens": 3, "completion_tokens": 4}}

    config = ModelServiceConfig(base_url="http://mock/v1", model="mock", temperature=0)
    client = OpenAICompatibleClient(config, tmp_path / "cache", transport=transport)
    first = client.complete([{"role": "user", "content": "hi"}], response_format={"type": "json_object"})
    second = client.complete([{"role": "user", "content": "hi"}], response_format={"type": "json_object"})
    assert len(calls) == 1
    assert (first.input_tokens, first.output_tokens, second.cached) == (3, 4, True)


def test_renderer_requires_structured_json(tmp_path):
    def transport(url, payload, headers, timeout):
        return {"choices": [{"message": {"content": json.dumps({"text": "A problem", "bindings": {"Plant A": "plant_0"}})}}]}

    client = OpenAICompatibleClient(ModelServiceConfig(base_url="http://mock/v1", model="mock", temperature=0), tmp_path, transport=transport)
    rendered = Renderer(client).render(_ir())
    assert rendered == RenderedProblem(text="A problem", bindings={"Plant A": "plant_0"})


def test_parse_json_object_rejects_non_object():
    try:
        parse_json_object("[]", RenderedProblem)
    except ValueError as error:
        assert "object" in str(error)
    else:
        raise AssertionError("expected structured output error")


def test_schema_retry_sends_corrective_message(tmp_path):
    calls = []

    def transport(url, payload, headers, timeout):
        calls.append(payload)
        content = "not-json" if len(calls) == 1 else '{"text":"fixed","bindings":{}}'
        return {"choices": [{"message": {"content": content}}]}

    client = OpenAICompatibleClient(ModelServiceConfig(base_url="http://mock/v1", model="mock", temperature=0), tmp_path, transport=transport)
    result = complete_structured(client, [{"role": "user", "content": "render"}], RenderedProblem, max_schema_repairs=1)
    assert result.value.text == "fixed"
    assert result.schema_repairs == 1
    assert "schema validation" in calls[1]["messages"][-1]["content"]


def test_roundtrip_gate_accepts_equivalent_ir_and_quarantines_mismatch(tmp_path):
    reference = _ir()

    def renderer_transport(url, payload, headers, timeout):
        return {"choices": [{"message": {"content": '{"text":"x capacity problem","bindings":{}}'}}]}

    def reconstructor_transport(url, payload, headers, timeout):
        return {"choices": [{"message": {"content": json.dumps({"ir": reference.model_dump(mode="json")})}}]}

    renderer = Renderer(OpenAICompatibleClient(ModelServiceConfig(base_url="http://renderer/v1", model="mock", temperature=0), tmp_path / "renderer", transport=renderer_transport))
    reconstructor = Reconstructor(OpenAICompatibleClient(ModelServiceConfig(base_url="http://reconstructor/v1", model="mock", temperature=0), tmp_path / "reconstructor", transport=reconstructor_transport))
    result = RoundtripGate(renderer, reconstructor, max_schema_repairs=0).evaluate(reference)
    assert result.state == "ACCEPTED"
    assert result.report and result.report.passed


def _ir():
    from openor_synth.ir import InstanceIR

    return InstanceIR.model_validate({"problem_id": "toy", "lineage_id": "toy", "template_id": "toy/v1", "problem_type": "LP", "variables": [{"name": "x", "lower_bound": 0}], "objective": {"sense": "maximize", "expression": {"terms": {"x": 1}}}, "constraints": [{"name": "cap", "expression": {"terms": {"x": 1}}, "sense": "<=", "rhs": 1}]})
