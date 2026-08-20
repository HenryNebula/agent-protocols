"""Demo 5 — mcp-routing: agents-as-tools; the host LLM is the only router."""

from __future__ import annotations

import time

from mcp import Client

from agent_protocols.agents.tasks import ROUTING_QUERIES
from agent_protocols.brain.mock_brain import MockBrain
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.ports import mcp_url
from agent_protocols.infra.proc import manager
from agent_protocols.mcp_stack.host_loop import run_host_loop
from agent_protocols.mcp_stack.mcp_servers import workers_server_spec

PROOF = (
    "MCP has no agent-to-agent anything: our five 'agents' are five functions on one "
    "server, listed by list_tools like any other tool. The host LLM is the only brain "
    "and the only router; workers have no identity on the wire, no history, and no way "
    "to initiate anything. Perfect for agent→tool; nothing here is agent→agent."
)


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    notes: list[str] = []
    start = time.perf_counter()
    await manager.up([workers_server_spec()])

    async with Client(mcp_url()) as client:
        console.section("Step 1 — discovery? No: list_tools is a function catalogue")
        listing = await client.list_tools()
        console.metric("tools on ONE server", str(len(listing.tools)))
        for t in listing.tools:
            console.wire("<-", f"tools/list → {t.name}", (t.description or "")[:90])
        events.append(f"tools_listed={len(listing.tools)}")

        console.section("Step 2 — the host brain routes each question to a tool")
        for question, expected in ROUTING_QUERIES:
            console.say("user", question, color="cyan")
            answer, trace = await run_host_loop(ctx.brain, client, question)
            for call in trace.tool_calls:
                console.wire("->", f"tools/call {call.split('(')[0]}", question[:70])
            console.metric("routing mode", trace.mode)
            console.say("host answer", answer[:300] + ("…" if len(answer) > 300 else ""), color="green")
            chosen_key = trace.tool_calls[0].split("(")[0].replace("ask_", "") if trace.tool_calls else "none"
            events.append(f"q→{chosen_key}")
            if chosen_key != expected:
                notes.append(f"expected {expected}, host chose {chosen_key}")

    ok = len(events) >= 4 and all("→" in e for e in events[1:])
    return DemoResult(
        name="mcp-routing",
        ok=ok,
        events=events,
        notes=notes or ["host-side brain routed every question; servers stayed stateless functions"],
        duration_s=time.perf_counter() - start,
    )
