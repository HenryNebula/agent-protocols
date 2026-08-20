"""Demo — mcp-longrunning: a long tool call is a blocked HTTP request.

Current MCP (2026-07-28) has no task object to subscribe to, poll, or be pushed
about. The 2025-11-25 interim spec added exactly that (tasks/get, tasks/cancel,
poll_interval) — and the 2026-07-28 spec removed it in favour of stateless,
cacheable, routable calls. What remains for long work:
  - the caller holds the connection open until the tool returns, or
  - the server invents a job-id convention and the client polls a bespoke tool
    (the DIY-session story again), or
  - the host schedules retries around failures — the protocol offers nothing.
"""

from __future__ import annotations

import time

from mcp import Client

from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.ports import mcp_url
from agent_protocols.infra.proc import manager
from agent_protocols.mcp_stack.mcp_servers import workers_server_spec

PROOF = (
    "In current MCP, long-running work has no protocol representation: the call "
    "blocks until the tool returns. The interim 2025-11-25 tasks subsystem "
    "(tasks/get, tasks/cancel, poll_interval) was removed by 2026-07-28. Anything "
    "async is a per-server convention — the DIY-session story again — while A2A "
    "ships subscribe/poll/push as standard task semantics."
)


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    await manager.up([workers_server_spec()])

    async with Client(mcp_url()) as client:
        console.section("One long tool call, one blocked request")
        console.wire("->", "tools/call slow_report", "seconds=5")
        t0 = time.perf_counter()
        result = await client.call_tool("slow_report", {"seconds": 5})
        elapsed = time.perf_counter() - t0
        blocks = getattr(result, "content", None) or []
        text = "\n".join(getattr(b, "text", "") for b in blocks if getattr(b, "text", ""))
        console.wire("<-", f"single response after {elapsed:.1f}s", text[:90])
        console.metric("request held open for", f"{elapsed:.1f}s")
        console.metric("progress updates during the call", "0 on this transport")
        console.metric("tasks/get to poll instead", "removed in 2026-07-28 (was 2025-11-25)")
        console.metric("push on completion", "not part of the protocol")
        console.note(
            "if the caller times out or crashes, the work is orphaned: nothing standard "
            "lets you re-attach, poll, or cancel — the host must invent all of it"
        )
        events.append(f"blocked_seconds={elapsed:.1f}")

    ok = elapsed >= 4.5 and "BLOCKED" in text
    return DemoResult(
        name="mcp-longrunning",
        ok=ok,
        events=events,
        notes=["no task object, no subscription, no polling, no push — by design"],
        duration_s=time.perf_counter() - start,
    )
