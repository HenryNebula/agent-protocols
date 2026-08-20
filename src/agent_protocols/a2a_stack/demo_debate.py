"""Demo 3 — a2a-debate: multi-turn peer sessions on the task lifecycle.

PRO and CON are independent A2A servers. The orchestrator alternates messages,
continuing each debater's *context* (context_id) so the server-side session
accumulates — that is A2A's multi-turn story. Note what the wire shows: the
peers never dial each other; the pattern is client-orchestrated.
"""

from __future__ import annotations

import time

from agent_protocols.agents import ROSTER
from agent_protocols.agents.tasks import DEBATE_MOTION, DEBATE_ROUNDS
from agent_protocols.a2a_stack import client_helper
from agent_protocols.a2a_stack.servers import a2a_server_spec
from agent_protocols.brain.base import Turn
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.proc import manager

PROOF = (
    "A2A's task/context model carries durable multi-turn sessions: each debater keeps "
    "server-side history keyed by context_id, and every send shows task-state transitions. "
    "But observe the topology — the debaters never talk to each other directly; a client "
    "orchestrates every turn. Peer-to-peer *addressability* ≠ peers initiating dialogue."
)


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    pro, con = ROSTER["pro"], ROSTER["con"]
    await manager.up([a2a_server_spec("pro"), a2a_server_spec("con")])

    pro_ctx: str | None = None
    con_ctx: str | None = None
    last_pro = ""
    last_con = ""

    for round_no in range(1, DEBATE_ROUNDS + 1):
        # PRO argues, continuing its server-side context.
        if round_no == 1:
            pro_input = DEBATE_MOTION
        else:
            pro_input = f"Motion: {DEBATE_MOTION}\nYour opponent (CON) just argued: {last_con}"
        console.wire("->", f"round {round_no} · message/send → PRO (context {short(pro_ctx)})", pro_input[:70])
        last_pro, pro_ctx, r_pro = await client_helper.send_text(
            pro.url, pro_input, context_id=pro_ctx
        )
        console.say(f"PRO r{round_no}", last_pro, color="green", indent=2)
        console.wire("<-", f"task states {r_pro.statuses}")

        # CON rebuts, continuing its own context.
        con_input = (
            f"Motion: {DEBATE_MOTION}\nYour opponent (PRO) just argued: {last_pro}"
        )
        console.wire("->", f"round {round_no} · message/send → CON (context {short(con_ctx)})", con_input[:70])
        last_con_reply, con_ctx, r_con = await client_helper.send_text(
            con.url, con_input, context_id=con_ctx
        )
        console.say(f"CON r{round_no}", last_con_reply, color="magenta", indent=2)
        console.wire("<-", f"task states {r_con.statuses}")

        events.append(
            f"r{round_no}: pro_states={r_pro.statuses} con_states={r_con.statuses} "
            f"ctx_kept={bool(pro_ctx) and bool(con_ctx)}"
        )

    console.section("Judgement — orchestrator-side brain")
    verdict = await ctx.brain.chat(
        "You are a debate judge. In three sentences, weigh both sides and declare a winner.",
        [
            Turn(role="user", text=f"Motion: {DEBATE_MOTION}"),
            Turn(role="assistant", text=f"PRO final: {last_pro}"),
            Turn(role="user", text=f"CON final: {last_con_reply}"),
        ],
    )
    console.say("JUDGE", verdict, color="yellow")
    events.append("judge_verdict=true")

    ok = all("ctx_kept=True" in e for e in events if e.startswith("r")) and bool(verdict.strip())
    return DemoResult(
        name="a2a-debate",
        ok=ok,
        events=events,
        notes=["contexts persisted server-side across rounds (context_id continuation)"],
        duration_s=time.perf_counter() - start,
    )


def short(ctx: str | None) -> str:
    return (ctx or "new")[:8]
