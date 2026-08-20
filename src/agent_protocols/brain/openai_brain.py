"""OpenAI-compatible brain: talks to the local server (e.g. vLLM/Ollama) at AGENT_PROT_BASE_URL."""

from __future__ import annotations

import re

import httpx
from openai import AsyncOpenAI

from agent_protocols import config
from agent_protocols.brain.base import Brain, Turn

# Preference order for auto-discovered model ids: chat-capable first, OCR models last.
_MODEL_PREFERENCE = re.compile(r"qwen|chat|gpt|llama|instruct|deepseek|mistral", re.IGNORECASE)

async def discover_model(base_url: str, timeout: float = 2.0) -> str | None:
    """Return the best model id advertised by the server, or None if unreachable."""
    try:
        async with httpx.AsyncClient(timeout=timeout) as http:
            resp = await http.get(f"{base_url}/models")
            resp.raise_for_status()
            ids = [m.get("id", "") for m in resp.json().get("data", [])]
    except Exception:
        return None
    preferred = [i for i in ids if _MODEL_PREFERENCE.search(i)]
    pool = preferred or ids
    return sorted(pool)[0] if pool else None


class OpenAIBrain(Brain):
    name = "openai"

    def __init__(self, model: str, base_url: str | None = None, max_tokens: int = 512):
        super().__init__()
        self.model = model
        self._client = AsyncOpenAI(
            base_url=base_url or config.base_url(),
            api_key=os_api_key(),
            timeout=90.0,
            max_retries=2,
        )
        self._max_tokens = max_tokens

    async def chat(self, system: str, turns: list[Turn]) -> str:
        messages = [{"role": "system", "content": system}]
        messages += [{"role": t.role, "content": t.text} for t in turns]
        resp = await self._client.chat.completions.create(
            model=self.model,
            messages=messages,  # type: ignore[arg-type]
            temperature=0.3,
            max_tokens=self._max_tokens,
        )
        return (resp.choices[0].message.content or "").strip()


def os_api_key() -> str:
    import os

    return os.environ.get("AGENT_PROT_API_KEY", os.environ.get("OPENAI_API_KEY", "not-needed"))
