"""Wire an agent from the environment (.env, data dir, tracing, model)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from analytics_agent_evals import datagen, telemetry
from analytics_agent_evals.agent import AgentConfig, AnalyticsAgent, ContextMode
from analytics_agent_evals.context import CONTEXT_DIR, load_metrics, load_schema
from analytics_agent_evals.llm import LLM, AnthropicLLM
from analytics_agent_evals.warehouse import connect

DEFAULT_MODEL = "claude-sonnet-5-5"


def ensure_data(data_dir: Path) -> Path:
    if not (data_dir / "orders.parquet").exists():
        datagen.write(datagen.generate(), data_dir)
    return data_dir


def build_agent(
    *,
    model: str | None = None,
    context_mode: str | None = None,
    data_dir: Path | None = None,
    llm: LLM | None = None,
    refusal_fallback: bool = False,
    agent_kind: str = "workflow",
    notes_path: Path | None = None,
) -> AnalyticsAgent:
    load_dotenv()  # ANTHROPIC_API_KEY and AAE_* / OTEL_* settings from a local .env
    telemetry.setup_tracing()
    data_dir = ensure_data(Path(data_dir or os.environ.get("AAE_DATA_DIR", "data/warehouse")))
    mode = ContextMode(context_mode or os.environ.get("AAE_CONTEXT_MODE", "full"))
    if llm is None:
        if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
            raise RuntimeError(
                "No Claude API credentials. Put ANTHROPIC_API_KEY in .env (see .env.example)."
            )
        llm = AnthropicLLM(
            model or os.environ.get("AAE_MODEL", DEFAULT_MODEL),
            effort=os.environ.get("AAE_EFFORT", "medium"),
            refusal_fallback=refusal_fallback,
        )
    if agent_kind in ("react", "react_gated"):
        from analytics_agent_evals.react import GatedReactAgent, ReactAgent, ReactConfig

        cls = GatedReactAgent if agent_kind == "react_gated" else ReactAgent
        return cls(
            llm,  # type: ignore[arg-type]
            connect(data_dir),
            load_schema(),
            load_metrics(),
            ReactConfig(context_mode=mode),
        )
    if agent_kind != "workflow":
        raise ValueError(f"agent_kind must be workflow, react or react_gated; got {agent_kind!r}")
    notes = notes_path or (Path(os.environ["AAE_NOTES"]) if os.environ.get("AAE_NOTES") else None)
    if mode is ContextMode.SCHEMA_NOTES and notes is None:
        notes = CONTEXT_DIR / "notes.md"
    return AnalyticsAgent(
        llm,
        connect(data_dir),
        load_schema(),
        load_metrics(),
        AgentConfig(context_mode=mode, notes_path=notes),
    )
