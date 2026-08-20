"""MCP edge server (:9202) — inverted control: sampling + elicitation.

Two tools that can only work if the CLIENT opts into extra capabilities:
  - summarize_with_client_llm: the server asks the client to run an LLM call
    (sampling). Note: sampling is DEPRECATED in spec 2026-07-28 (SEP-2577) —
    the SDK warns about it, which the demo captures as evidence.
  - collect_preferences: the server elicits structured input from the human
    behind the client (elicitation).
"""

from __future__ import annotations

import asyncio
import warnings

from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context
from mcp.types import SamplingMessage, TextContent
from pydantic import BaseModel

from agent_protocols import config

server = MCPServer("agent-protocols-edge")


class Preferences(BaseModel):
    tone: str
    max_words: int


@server.tool()
def lab_edge_ping() -> str:
    """Identity marker used by health probes."""
    return "agent-protocols-edge"


@server.tool()
async def summarize_with_client_llm(text: str, ctx: Context) -> str:
    """Summarise text using the CLIENT's LLM via sampling (server→client request)."""
    # sampling is deprecated per 2026-07-28; capture the warning as demo evidence
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        session = ctx.request_context.session
        result = await session.create_message(
            [
                SamplingMessage(
                    role="user",
                    content=TextContent(type="text", text=f"Summarise in one sentence:\n\n{text}"),
                )
            ],
            max_tokens=200,
            system_prompt="You are a concise summariser.",
        )
    deprecation = next((str(w.message) for w in caught if "deprecat" in str(w.message).lower()), None)
    summary = getattr(result.content, "text", "") or str(result.content)
    note = f" [SDK deprecation warning: {deprecation}]" if deprecation else ""
    return f"CLIENT-LLM SUMMARY:{note} {summary}"


@server.tool()
async def collect_preferences(topic: str, ctx: Context) -> str:
    """Ask the human behind the client for structured preferences (elicitation)."""
    result = await ctx.elicit(
        f"To personalise the report on {topic!r}, please provide your preferences.",
        schema=Preferences,
    )
    if result.action != "accept" or result.data is None:
        return f"ELICIT result: {result.action} (no data) — the human declined or cancelled."
    data = result.data
    return (
        f"ELICIT result: accept — tone={data.tone!r}, max_words={data.max_words}. "
        "A structured answer produced by the human, mid-tool, over the wire."
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--stdio", action="store_true", help="serve over stdio (session transport, has back-channel)")
    args = parser.parse_args()
    if args.stdio:
        asyncio.run(server.run_stdio_async())
    else:
        async def _run() -> None:
            await server.run_streamable_http_async(
                host=config.host(), port=config.MCP_EDGE_PORT, streamable_http_path="/mcp"
            )

        print(f"[mcp-edge] serving on :{config.MCP_EDGE_PORT}/mcp")
        asyncio.run(_run())


if __name__ == "__main__":
    main()
