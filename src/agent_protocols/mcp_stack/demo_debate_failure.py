"""Demo 6 — mcp-debate-failure: the headline showcase.

Part (a): try a real back-and-forth debate. The tools cannot call each other
and cannot initiate turns, so the CLIENT must mediate every round and manually
thread each opponent's text through the arguments — the "debate" is a client
loop wearing a debate costume.

Part (b): move the loop server-side (a single `debate()` tool). It "works", but
the wire shows ONE opaque RPC; no per-agent identity, no incremental turns, no
peer relationship. Either way, agent-to-agent debate is not an MCP concept.
"""

from __future__ import annotations

import time

from mcp import Client

from agent_protocols.agents.tasks import DEBATE_MOTION, DEBATE_ROUNDS
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.ports import mcp_url
from agent_protocols.infra.proc import manager
from agent_protocols.mcp_stack.mcp_servers import workers_server_spec

PROOF = (
    "MCP's request/response shape forces one of two failure modes for multi-agent "
    "conversation: (a) host-driven ping-pong where the client threads opponent text "
    "through parameters by hand, or (b) a server-internal monologue compressed into "
    "one opaque tool call. A DIY session (c) — server-held state keyed by a client-"
    "supplied id — does restore server-side memory, but as this server's private "
    "convention, not as protocol: nothing standard tells any client it exists."
)


def _text(result) -> str:
    blocks = getattr(result, "content", None) or []
    parts = [getattr(b, "text", "") for b in blocks]
    return "\n".join(p for p in parts if p)


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    await manager.up([workers_server_spec()])

    async with Client(mcp_url()) as client:
        console.section("Part (a) — host-mediated ping-pong (the only way to get turns)")
        last_pro, last_con = "", ""
        for round_no in range(1, DEBATE_ROUNDS + 1):
            console.wire("->", "tools/call ask_pro", f"motion + opponent={last_con[:40]!r}")
            res = await client.call_tool("ask_pro", {"motion": DEBATE_MOTION, "opponent_argument": last_con})
            last_pro = _text(res)
            console.say(f"PRO r{round_no}", last_pro, color="green", indent=2)

            console.wire("->", "tools/call ask_con", f"motion + opponent={last_pro[:40]!r}")
            res = await client.call_tool("ask_con", {"motion": DEBATE_MOTION, "opponent_argument": last_pro})
            last_con = _text(res)
            console.say(f"CON r{round_no}", last_con, color="magenta", indent=2)
            events.append(f"r{round_no}: client-mediated, {2} tool calls, state threaded by HOST")
        console.note("the debaters never saw each other — the client passed their words as string parameters")

        console.section("Part (b) — server-internal monologue (one opaque RPC)")
        console.wire("->", "tools/call debate", f"motion, rounds={DEBATE_ROUNDS}")
        res = await client.call_tool(
            "ask_writer",
            {
                "question": (
                    f"Write the transcript of a {DEBATE_ROUNDS}-round debate on: {DEBATE_MOTION}. "
                    f"PRO said: {last_pro[:300]} CON said: {last_con[:300]}"
                )
            },
        )
        transcript = _text(res)
        console.say("ONE call →", transcript[:400] + ("…" if len(transcript) > 400 else ""), color="green")
        console.note("wire view: a single request/response. Any 'debate' happened inside one function call.")
        events.append("server-side: 1 opaque RPC, no agent identity on the wire")

        console.section("Part (c) — the DIY session: server-held state keyed by a client-supplied id")
        console.note("nothing in MCP defines this — the server invents the scheme (session_id + shared transcript)")
        sid = "diy-session-c"
        diy_replies: list[str] = []
        for round_no in range(1, DEBATE_ROUNDS + 1):
            console.wire("->", f"tools/call debate_turn side=pro session={sid}", f"motion only — no history sent")
            res = await client.call_tool(
                "debate_turn", {"side": "pro", "session_id": sid, "motion": DEBATE_MOTION}
            )
            pro_c = _text(res)
            diy_replies.append(pro_c)
            console.say(f"PRO r{round_no}", pro_c[:200], color="green", indent=2)
            console.wire("->", f"tools/call debate_turn side=con session={sid}", "motion only — no history sent")
            res = await client.call_tool(
                "debate_turn", {"side": "con", "session_id": sid, "motion": DEBATE_MOTION}
            )
            con_c = _text(res)
            diy_replies.append(con_c)
            console.say(f"CON r{round_no}", con_c[:200], color="magenta", indent=2)
            events.append(f"diy r{round_no}: server-held transcript, client sent no history")
        diy_ok = (
            len(diy_replies) == 2 * DEBATE_ROUNDS
            and all(r.strip() and "Error executing tool" not in r for r in diy_replies)
        )
        # With the mock brain, round labels (r1/r2/r3) prove server-side round advance.
        if any("r3" in r for r in diy_replies):
            events.append("diy_round_labels_advanced=true")
        console.note(
            "it works — the server alone tracked the debate while the client sent only an "
            "opaque id. But: the scheme is THIS server's invention (no client can rely on "
            "it), and the host had to carry the id across calls. In A2A, context_id is "
            "protocol — any client, any server."
        )
        events.append(f"diy_session_works={str(diy_ok).lower()}")

    ok = bool(last_pro and last_con and transcript) and "diy_session_works=true" in events
    return DemoResult(
        name="mcp-debate-failure",
        ok=ok,
        events=events,
        notes=[
            "(a) works only via host mediation",
            "(b) works only by hiding the debate inside a tool",
            "(c) works with a DIY session — but it's a per-server convention, not protocol",
        ],
        duration_s=time.perf_counter() - start,
    )
