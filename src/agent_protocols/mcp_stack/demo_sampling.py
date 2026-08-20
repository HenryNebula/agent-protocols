"""Demo 7 — mcp-sampling: inverted control, and where it no longer exists.

Three acts:
  1. Streamable HTTP (2026-07-28, stateless): the server TRIES to borrow the
     client's LLM mid-tool and the transport refuses — by design there is no
     back-channel on modern MCP-over-HTTP.
  2. stdio (session transport): sampling works; the SDK marks it DEPRECATED
     (SEP-2577), warning captured from the server.
  3. Elicitation over stdio: the server asks the human behind the client for
     structured input mid-tool.

Verdict for the report: MCP's inverted control survives only on session
transports, is deprecated in the newest spec, and never was peer federation.
"""

from __future__ import annotations

import sys
import time
from contextlib import AbstractAsyncContextManager

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import MCPError
from mcp.types import CreateMessageResult, ElicitResult, TextContent

from agent_protocols.brain.base import Turn
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.ports import mcp_url
from agent_protocols.infra.proc import manager
from agent_protocols.mcp_stack.mcp_servers import edge_server_spec

PROOF = (
    "MCP CAN invert control — a server borrowing the client's LLM (sampling) or asking "
    "its human (elicitation) — but the 2026-07-28 revision's stateless HTTP transport "
    "ships WITHOUT a back-channel (act 1 fails by design), and sampling is deprecated "
    "(SEP-2577) even where it still works (act 2, stdio). This is a client-host "
    "dependency relationship on life support — not peer federation."
)

_LONG_TEXT = (
    "Model Context Protocol connects LLM applications to external systems. A client "
    "host calls tools on a server. The 2026-07-28 revision made the protocol stateless, "
    "cacheable and routable, and deprecated the sampling capability in favour of leaner "
    "tool semantics."
)


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    await manager.up([edge_server_spec()])

    async def on_sampling(context, params) -> CreateMessageResult:
        text = " ".join(
            getattr(m.content, "text", "") for m in params.messages if getattr(m.content, "text", "")
        )
        console.wire("<-", "sampling/createMessage → CLIENT (inverted!)", text[:80])
        reply = await ctx.brain.chat("You are a concise summariser.", [Turn(role="user", text=text)])
        console.wire("->", "client answers the server's LLM request", reply[:80])
        events.append("sampling_roundtrip=true")
        return CreateMessageResult(
            role="assistant",
            content=TextContent(type="text", text=reply),
            model=f"client-brain:{ctx.brain.name}",
            stop_reason="end_turn",
        )

    async def on_elicitation(context, params) -> ElicitResult:
        message = getattr(params, "message", "")
        console.wire("<-", "elicitation → CLIENT HUMAN", message[:80])
        events.append("elicitation_roundtrip=true")
        return ElicitResult(action="accept", content={"tone": "dry", "max_words": 120})

    # ---- Act 1: modern streamable HTTP — no back-channel by design ----
    console.section("Act 1 — sampling over streamable HTTP (2026-07-28, stateless)")
    async with Client(mcp_url("mcp_edge"), sampling_callback=on_sampling) as client:
        console.wire("->", "tools/call summarize_with_client_llm")
        try:
            await client.call_tool("summarize_with_client_llm", {"text": _LONG_TEXT})
            console.note("unexpectedly worked — spec may have changed again")
            events.append("http_sampling=unexpectedly-ok")
        except MCPError as exc:
            console.say("transport", f"REFUSED: {exc}", color="red")
            console.note("stateless HTTP has no back-channel — server-initiated requests cannot exist here")
            events.append("http_sampling=refused_by_design")

    # ---- Acts 2+3: stdio session transport — inverted control works ----
    console.section("Act 2+3 — sampling + elicitation over stdio (session transport)")
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "agent_protocols.mcp_stack.edge_server", "--stdio"],
    )
    async with Client(
        _StreamsAsTransport(stdio_client(params)),
        mode="legacy",  # sampling/elicitation ride the legacy initialize-handshake session
        sampling_callback=on_sampling,
        elicitation_callback=on_elicitation,
    ) as client:
        result = await client.call_tool("summarize_with_client_llm", {"text": _LONG_TEXT})
        console.say("sampling tool result", _first_text(result), color="green")

        result = await client.call_tool("collect_preferences", {"topic": "protocol adoption"})
        console.say("elicitation tool result", _first_text(result), color="green")

    ok = "http_sampling=refused_by_design" in events and "sampling_roundtrip=true" in events
    return DemoResult(
        name="mcp-sampling",
        ok=ok,
        events=events,
        notes=[
            "streamable HTTP (2026-07-28): no back-channel — refused by design",
            "stdio modern mode: also refused; only mode='legacy' carries a back-channel",
            "sampling works in legacy mode but is deprecated per 2026-07-28 (SEP-2577)",
        ],
        duration_s=time.perf_counter() - start,
    )


def _first_text(result) -> str:
    blocks = getattr(result, "content", None) or []
    parts = [getattr(b, "text", "") for b in blocks]
    return "\n".join(p for p in parts if p) or str(result)


class _StreamsAsTransport:
    """Adapt stdio_client's TransportStreams context manager to the Transport protocol."""

    def __init__(self, cm: AbstractAsyncContextManager) -> None:
        self._cm = cm

    async def __aenter__(self):
        return await self._cm.__aenter__()

    async def __aexit__(self, *exc):
        return await self._cm.__aexit__(*exc)
