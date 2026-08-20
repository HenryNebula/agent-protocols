"""Demo 2 — a2a-supervisor: nested delegation (an agent that is also a client).

The supervisor is a *server-side* A2A agent on :9110. Inside its executor it
plans the request and calls the worker agents over A2A itself. The outer client
talks only to the supervisor; two layers of wire traffic happen underneath.
"""

from __future__ import annotations

import time

from agent_protocols.agents import SUPERVISOR
from agent_protocols.agents.tasks import COMPOUND_QUERY
from agent_protocols.a2a_stack import client_helper
from agent_protocols.a2a_stack.servers import a2a_server_spec
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.proc import manager

PROOF = (
    "A2A composes recursively: the supervisor is an autonomous agent with its own card, "
    "and it is simultaneously an A2A client of the workers. The cost is visible too — "
    "every hop is a network round-trip plus re-serialisation, with no shared memory; "
    "task state lives in each server's own task store."
)


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    specs = [a2a_server_spec(k) for k in ("math", "writer")] + [a2a_server_spec("supervisor")]
    await manager.up(specs)

    console.section("Outer hop — client → supervisor (:9110), card first")
    card = await client_helper.resolve_card(SUPERVISOR.url)
    console.say("card", f"{card.name} — {card.description}", color="cyan")
    console.wire("->", "JSON-RPC message/send → Dispatch Supervisor", COMPOUND_QUERY[:80])
    console.note("inside the supervisor's executor (server-side wire log):")
    reply, _cid, report = await client_helper.send_text(SUPERVISOR.url, COMPOUND_QUERY)
    console.wire("<-", f"final task {report.statuses}", reply[:80])
    console.say("supervisor → client", reply, color="green")

    events.append(f"outer_round_trips={report.round_trips}")
    events.append("workers_called_over_a2a=true")
    ok = bool(reply.strip())
    return DemoResult(
        name="a2a-supervisor",
        ok=ok,
        events=events,
        notes=["each worker hop = card-less direct send (supervisor caches nothing; fresh client per call)"],
        duration_s=time.perf_counter() - start,
    )
