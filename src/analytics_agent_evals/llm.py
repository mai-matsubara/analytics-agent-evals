"""Thin model adapter: structured output in, typed object + usage out.

``AnthropicLLM`` calls the Messages API through the official SDK. The SDK emits
its own OpenTelemetry span per request (``anthropic.messages.create``) carrying
GenAI semantic-convention attributes (``gen_ai.request.model``,
``gen_ai.usage.input_tokens`` / ``output_tokens`` / cache reads and writes), and
that span nests under whichever agent stage span is current.

``ScriptedLLM`` replays canned outputs so every test runs offline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, Self, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

# USD per million tokens (list prices, Nov 2026). Used only for cost estimates
# in eval reports; measured token counts are the source of truth.
PRICES_PER_MTOK = {
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10, "cache_write": 2.50},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01, "cache_write": 0.125},
}

# Models that accept the server-side refusal fallback (beta). Haiku 5.5 does not.
_FALLBACK_MODELS = {"claude-sonnet-5-5"}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class Usage:
    input_tokens: int = 0  # uncached input
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0

    def __iadd__(self, other: Usage) -> Self:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cache_read_input_tokens += other.cache_read_input_tokens
        self.cache_creation_input_tokens += other.cache_creation_input_tokens
        return self

    def cost_usd(self, model: str) -> float | None:
        p = PRICES_PER_MTOK.get(model)
        if p is None:
            return None
        return (
            self.input_tokens * p["input"]
            + self.output_tokens * p["output"]
            + self.cache_read_input_tokens * p["cache_read"]
            + self.cache_creation_input_tokens * p["cache_write"]
        ) / 1_000_000


@dataclass
class LLMResponse[T]:
    parsed: T | None
    model: str  # model that served the request (may differ if a fallback ran)
    stop_reason: str | None
    usage: Usage = field(default_factory=Usage)
    request_id: str | None = None


class RefusalError(RuntimeError):
    """The model declined the request (stop_reason == 'refusal')."""


class LLM(Protocol):
    model: str

    def parse(
        self, *, system: str, messages: list[dict[str, Any]], output_type: type[T]
    ) -> LLMResponse[T]: ...


class AnthropicLLM:
    def __init__(
        self,
        model: str = "claude-sonnet-5-5",
        *,
        effort: str = "medium",
        max_tokens: int = 16_000,
        refusal_fallback: bool = False,
        client: Any = None,
    ) -> None:
        import anthropic

        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self.refusal_fallback = refusal_fallback and model in _FALLBACK_MODELS
        self.client = client or anthropic.Anthropic()

    def parse(
        self, *, system: str, messages: list[dict[str, Any]], output_type: type[T]
    ) -> LLMResponse[T]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            # The system prompt (instructions + context) is the stable prefix: cache it.
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": messages,
            "output_format": output_type,
            "output_config": {"effort": self.effort},
        }
        if self.refusal_fallback:
            resp = self.client.beta.messages.parse(
                betas=[_FALLBACK_BETA], fallbacks="default", **kwargs
            )
        else:
            resp = self.client.messages.parse(**kwargs)

        u = resp.usage
        usage = Usage(
            input_tokens=u.input_tokens or 0,
            output_tokens=u.output_tokens or 0,
            cache_read_input_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_creation_input_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
        )
        if resp.stop_reason == "refusal":
            details = getattr(resp, "stop_details", None)
            raise RefusalError(f"model declined: {getattr(details, 'category', None)}")
        return LLMResponse(
            parsed=resp.parsed_output,
            model=resp.model,
            stop_reason=resp.stop_reason,
            usage=usage,
            request_id=getattr(resp, "_request_id", None),
        )


class ScriptedLLM:
    """Offline stand-in: returns queued outputs per output type, records prompts."""

    def __init__(self, script: list[BaseModel], model: str = "scripted") -> None:
        self.model = model
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []

    def parse(
        self, *, system: str, messages: list[dict[str, Any]], output_type: type[T]
    ) -> LLMResponse[T]:
        self.calls.append({"system": system, "messages": messages, "output_type": output_type})
        if not self.script:
            raise AssertionError(f"ScriptedLLM ran out of outputs (wanted {output_type.__name__})")
        out = self.script.pop(0)
        if not isinstance(out, output_type):
            raise TypeError(f"expected {output_type.__name__}, script has {type(out).__name__}")
        return LLMResponse(
            parsed=out,
            model=self.model,
            stop_reason="end_turn",
            usage=Usage(input_tokens=100, output_tokens=20),
        )
