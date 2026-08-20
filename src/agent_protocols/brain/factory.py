"""BrainFactory: picks OpenAIBrain or MockBrain per AGENT_PROT_BRAIN (default: auto)."""

from __future__ import annotations

from agent_protocols import config
from agent_protocols.brain.base import Brain
from agent_protocols.brain.mock_brain import MockBrain
from agent_protocols.brain.openai_brain import OpenAIBrain, discover_model

_discovered: str | None = None
_discovery_done = False


class BrainFactory:
    @staticmethod
    async def create() -> tuple[Brain, str]:
        """Return (brain, mode) where mode is 'openai:<model>' or 'mock'."""
        global _discovered, _discovery_done
        mode = config.brain_mode()

        if mode == "mock":
            return MockBrain(), "mock"

        override = config.model_override()
        if not _discovery_done:
            _discovered = override or await discover_model(config.base_url())
            _discovery_done = True
        model = _discovered

        if mode == "openai":
            if not model:
                raise RuntimeError(
                    f"No model discoverable at {config.base_url()} and AGENT_PROT_MODEL is unset."
                )
            return OpenAIBrain(model), f"openai:{model}"

        # auto
        if model:
            return OpenAIBrain(model), f"openai:{model}"
        return MockBrain(), "mock (auto-fallback: model server unreachable)"

    @staticmethod
    async def model_name() -> str | None:
        global _discovered, _discovery_done
        if not _discovery_done:
            _discovered = config.model_override() or await discover_model(config.base_url())
            _discovery_done = True
        return _discovered
