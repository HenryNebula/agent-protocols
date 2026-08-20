"""LangChain tools that send real A2A messages — the composition seam."""

from __future__ import annotations

from langchain_core.tools import tool

from agent_protocols.agents import ROSTER
from agent_protocols.a2a_stack import client_helper
from agent_protocols.infra import console

CALLS: list[str] = []  # wire-call log for demo assertions


def _make_a2a_tool(key: str):
    spec = ROSTER[key]

    @tool(f"ask_a2a_{key}")
    async def ask_agent(question: str) -> str:
        """Ask the {spec.name} — a separate A2A server agent."""
        CALLS.append(f"a2a:{key}")
        console.wire("->", f"A2A message/send → {spec.name} (: {spec.port})", question[:70], indent=6)
        reply, _ctx, _report = await client_helper.send_text(spec.url, question)
        console.wire("<-", f"A2A reply ← {spec.name}", reply[:70], indent=6)
        return reply

    return ask_agent


ask_a2a_research = _make_a2a_tool("research")
ask_a2a_writer = _make_a2a_tool("writer")
