"""LangChain tools that make real MCP calls — the composition seam."""

from __future__ import annotations

from langchain_core.tools import tool
from mcp import Client

from agent_protocols.infra import console
from agent_protocols.infra.ports import mcp_url

CALLS: list[str] = []  # wire-call log for demo assertions


@tool("ask_mcp_math")
async def ask_mcp_math(question: str) -> str:
    """Ask the Mathematician — exposed as an MCP tool on the workers server."""
    CALLS.append("mcp:math")
    console.wire("->", "MCP tools/call ask_math (: 9201)", question[:70], indent=6)
    async with Client(mcp_url()) as client:
        result = await client.call_tool("ask_math", {"question": question})
    blocks = getattr(result, "content", None) or []
    text = "\n".join(getattr(b, "text", "") for b in blocks if getattr(b, "text", ""))
    console.wire("<-", "MCP result ← ask_math", text[:70], indent=6)
    return text
