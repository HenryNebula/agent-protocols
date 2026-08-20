"""Host loop: the client-side agent that drives MCP tools.

This is the only place MCP has a "brain": the host LLM. Two modes:
  - openai   — real tool-calling loop against the configured model
  - fallback — deterministic router (shared rule-based planner), used when the
    model rejects `tools=` or returns no tool calls. The degradation itself is
    logged: it is a finding about relying on host-LLM routing.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from mcp import Client

from agent_protocols.agents.planner import plan_agents
from agent_protocols.brain import Brain
from agent_protocols.brain.base import Turn
from agent_protocols.brain.openai_brain import OpenAIBrain

_TOOL_KEY_BY_NAME = {
    "ask_research": "research",
    "ask_math": "math",
    "ask_writer": "writer",
    "ask_pro": "pro",
    "ask_con": "con",
}


@dataclass
class LoopTrace:
    tool_calls: list[str] = field(default_factory=list)
    mode: str = "openai"  # or "fallback-router"
    raw_outputs: list[str] = field(default_factory=list)


async def run_host_loop(brain: Brain, client: Client, question: str, max_steps: int = 4) -> tuple[str, LoopTrace]:
    """Ask the brain to answer `question` using the client's tools. Returns (answer, trace)."""
    trace = LoopTrace()
    listing = await client.list_tools()
    tool_specs = [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": getattr(t, "input_schema", None) or {"type": "object", "properties": {}},
            },
        }
        for t in listing.tools
        if t.name.startswith("ask_")
    ]

    if not isinstance(brain, OpenAIBrain):
        # Mock brain has no tool-calling; use the deterministic router directly.
        return await _fallback_loop(brain, client, question, trace)

    messages: list[dict] = [
        {"role": "system", "content": "You route questions to specialist tools. Use them, then answer."},
        {"role": "user", "content": question},
    ]
    raw = brain._client  # AsyncOpenAI
    for _step in range(max_steps):
        try:
            resp = await raw.chat.completions.create(
                model=brain.model,
                messages=messages,  # type: ignore[arg-type]
                tools=tool_specs,  # type: ignore[arg-type]
                temperature=0.2,
                max_tokens=400,
            )
        except Exception:
            return await _fallback_loop(brain, client, question, trace, reason="model rejected tools=")

        msg = resp.choices[0].message
        calls = list(msg.tool_calls or [])
        if not calls:
            return (msg.content or "").strip(), trace
        messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in calls
        ]})
        for call in calls:
            args = json.loads(call.function.arguments or "{}")
            trace.tool_calls.append(f"{call.function.name}({', '.join(f'{k}={v!r}' for k, v in args.items())})")
            result = await client.call_tool(call.function.name, args)
            text = _result_text(result)
            trace.raw_outputs.append(text)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": text[:2000]})

    return "max steps reached", trace


async def _fallback_loop(
    brain: Brain, client: Client, question: str, trace: LoopTrace, reason: str = "mock brain (no tool-calling)"
) -> tuple[str, LoopTrace]:
    trace.mode = f"fallback-router ({reason})"
    plan = plan_agents(question)
    outputs: list[str] = []
    for key in plan:
        name = f"ask_{key}"
        trace.tool_calls.append(f"{name}(question={question!r:.60})")
        result = await client.call_tool(name, {"question": question})
        text = _result_text(result)
        trace.raw_outputs.append(text)
        outputs.append(text)
    answer = "\n".join(outputs)
    return answer, trace


def _result_text(result) -> str:
    for attr in ("content",):
        blocks = getattr(result, attr, None) or []
        texts = [getattr(b, "text", None) for b in blocks]
        texts = [t for t in texts if t]
        if texts:
            return "\n".join(texts)
    return str(result)
