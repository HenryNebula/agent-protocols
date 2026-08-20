"""Demo contract: every demo is a module with `PROOF` and `async run(ctx)`."""

from __future__ import annotations

from dataclasses import dataclass, field

from agent_protocols.brain import Brain


@dataclass
class DemoContext:
    brain: Brain
    brain_mode: str  # e.g. 'openai:qwen3.5-4b' or 'mock'
    keep_servers: bool = False


@dataclass
class DemoResult:
    name: str
    ok: bool
    events: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    duration_s: float = 0.0
