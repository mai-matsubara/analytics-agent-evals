"""AnthropicLLM request shape, offline (fake SDK client)."""

from types import SimpleNamespace

import pytest

from analytics_agent_evals.agent import FinalAnswer
from analytics_agent_evals.llm import AnthropicLLM, RefusalError, Usage


class FakeMessages:
    def __init__(self, stop_reason="end_turn"):
        self.kwargs = None
        self.stop_reason = stop_reason

    def parse(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            parsed_output=FinalAnswer(answer="hi"),
            model=kwargs["model"],
            stop_reason=self.stop_reason,
            stop_details=SimpleNamespace(category="cyber"),
            usage=SimpleNamespace(
                input_tokens=10,
                output_tokens=5,
                cache_read_input_tokens=1000,
                cache_creation_input_tokens=0,
            ),
            _request_id="req_1",
        )


def fake_client(stop_reason="end_turn"):
    return SimpleNamespace(
        messages=FakeMessages(stop_reason), beta=SimpleNamespace(messages=FakeMessages())
    )


def call(llm):
    return llm.parse(
        system="SYS", messages=[{"role": "user", "content": "q"}], output_type=FinalAnswer
    )


def test_request_shape_caches_system_and_sets_effort():
    client = fake_client()
    resp = call(AnthropicLLM("claude-haiku-5-5", effort="low", client=client))
    kw = client.messages.kwargs
    assert kw["system"] == [{"type": "text", "text": "SYS", "cache_control": {"type": "ephemeral"}}]
    assert kw["output_format"] is FinalAnswer
    assert kw["output_config"] == {"effort": "low"}
    assert resp.parsed.answer == "hi" and resp.usage.cache_read_input_tokens == 1000


def test_refusal_raises():
    with pytest.raises(RefusalError, match="cyber"):
        call(AnthropicLLM("claude-haiku-5-5", client=fake_client("refusal")))


def test_fallback_only_where_supported():
    client = fake_client()
    call(AnthropicLLM("claude-sonnet-5-5", refusal_fallback=True, client=client))
    assert client.beta.messages.kwargs["fallbacks"] == "default"
    assert client.messages.kwargs is None

    client = fake_client()
    call(AnthropicLLM("claude-haiku-5-5", refusal_fallback=True, client=client))
    assert client.messages.kwargs is not None and client.beta.messages.kwargs is None


def test_cost_estimate():
    u = Usage(input_tokens=1_000_000, output_tokens=100_000)
    assert u.cost_usd("claude-sonnet-5-5") == pytest.approx(2.0 + 1.0)
    assert u.cost_usd("unknown-model") is None


def test_real_sdk_over_mock_http_emits_genai_span(spans):
    """Full SDK path offline: request body on the wire and the SDK's own GenAI span."""
    import json

    import anthropic
    import httpx2

    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": seen["body"]["model"],
                "content": [{"type": "text", "text": json.dumps({"answer": "hi"})}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {
                    "input_tokens": 12,
                    "output_tokens": 3,
                    "cache_read_input_tokens": 2000,
                    "cache_creation_input_tokens": 0,
                },
            },
        )

    client = anthropic.Anthropic(
        api_key="test", http_client=httpx2.Client(transport=httpx2.MockTransport(handler))
    )
    resp = call(AnthropicLLM("claude-haiku-5-5", client=client))

    assert resp.parsed.answer == "hi"
    body = seen["body"]
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"

    (span,) = [s for s in spans.get_finished_spans() if s.name == "anthropic.messages.create"]
    attrs = span.attributes
    assert attrs["gen_ai.provider.name"] == "anthropic"
    assert attrs["gen_ai.request.model"] == "claude-haiku-5-5"
    assert attrs["gen_ai.usage.output_tokens"] == 3
    assert attrs["gen_ai.usage.cache_read.input_tokens"] == 2000
