"""Thin model adapter: structured output in, typed object + usage out.

``AnthropicLLM`` calls the Messages API through the official SDK. The SDK emits
its own OpenTelemetry span per request (``anthropic.messages.create``) carrying
GenAI semantic-convention attributes (``gen_ai.request.model``,
``gen_ai.usage.input_tokens`` / ``output_tokens`` / cache reads and writes), and
that span nests under whichever agent stage span is current.

``chat`` is the tool-use entry point for the ReAct agent: it sends tool
definitions and returns the raw content blocks (text, thinking, tool_use) so the
caller can replay them unchanged on the next turn.

``ScriptedLLM`` and ``ScriptedToolLLM`` replay canned outputs so every test runs offline.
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


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class ChatResponse:
    content: list[Any]  # raw blocks, replayed unchanged as the assistant turn
    tool_calls: list[ToolCall]
    text: str
    model: str
    stop_reason: str | None
    usage: Usage = field(default_factory=Usage)


def _block_get(block: Any, key: str) -> Any:
    return block.get(key) if isinstance(block, dict) else getattr(block, key, None)


def split_blocks(content: list[Any]) -> tuple[list[ToolCall], str]:
    calls, texts = [], []
    for b in content:
        kind = _block_get(b, "type")
        if kind == "tool_use":
            calls.append(
                ToolCall(_block_get(b, "id"), _block_get(b, "name"), _block_get(b, "input") or {})
            )
        elif kind == "text":
            texts.append(_block_get(b, "text") or "")
    return calls, "\n".join(texts)


class RefusalError(RuntimeError):
    """The model declined the request (stop_reason == 'refusal')."""


class TruncatedError(RuntimeError):
    """The response hit ``max_tokens``: not scored as a wrong answer (eval audit)."""


# Seconds before one API request is abandoned (the SDK retries transient errors
# with backoff first); a timeout is recorded as an infrastructure error, not a miss.
REQUEST_TIMEOUT_S = 300.0


class LLM(Protocol):
    model: str

    def parse(
        self, *, system: str, messages: list[dict[str, Any]], output_type: type[T]
    ) -> LLMResponse[T]: ...


class ToolLLM(Protocol):
    model: str

    def chat(
        self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ChatResponse: ...


def _usage(u: Any) -> Usage:
    return Usage(
        input_tokens=u.input_tokens or 0,
        output_tokens=u.output_tokens or 0,
        cache_read_input_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
        cache_creation_input_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
    )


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
        self.client = client or anthropic.Anthropic(timeout=REQUEST_TIMEOUT_S, max_retries=4)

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

        usage = _usage(resp.usage)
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

    def chat(
        self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ChatResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            # Tools + system are the stable prefix; the top-level marker also caches
            # the growing conversation up to its last block on every turn.
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "tools": tools,
            "messages": messages,
            "cache_control": {"type": "ephemeral"},
            "output_config": {"effort": self.effort},
        }
        if self.refusal_fallback:
            resp = self.client.beta.messages.create(
                betas=[_FALLBACK_BETA], fallbacks="default", **kwargs
            )
        else:
            resp = self.client.messages.create(**kwargs)
        if resp.stop_reason == "refusal":
            details = getattr(resp, "stop_details", None)
            raise RefusalError(f"model declined: {getattr(details, 'category', None)}")
        calls, text = split_blocks(resp.content)
        return ChatResponse(
            content=list(resp.content),
            tool_calls=calls,
            text=text,
            model=resp.model,
            stop_reason=resp.stop_reason,
            usage=_usage(resp.usage),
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


class ScriptedToolLLM:
    """Offline stand-in for ``chat``: each script entry is one assistant turn.

    An entry is a list of content blocks as dicts, e.g.
    ``[{"type": "tool_use", "id": "t1", "name": "run_sql", "input": {"sql": "..."}}]``.
    """

    def __init__(self, script: list[list[dict[str, Any]]], model: str = "scripted") -> None:
        self.model = model
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []

    def chat(
        self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ChatResponse:
        self.calls.append({"system": system, "messages": list(messages), "tools": tools})
        if not self.script:
            raise AssertionError("ScriptedToolLLM ran out of turns")
        content = self.script.pop(0)
        calls, text = split_blocks(content)
        return ChatResponse(
            content=content,
            tool_calls=calls,
            text=text,
            model=self.model,
            stop_reason="tool_use" if calls else "end_turn",
            usage=Usage(input_tokens=100, output_tokens=20),
        )
