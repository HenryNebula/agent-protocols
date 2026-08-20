"""Demo 1 — a2a-routing: Agent Card discovery drives dispatch.

The client knows nothing but base URLs. It resolves each agent's card from the
well-known endpoint, lets the orchestrator-side brain pick a card per question
(mock mode: the shared rule-based planner), then talks peer-to-peer.
"""

from __future__ import annotations

import time

from agent_protocols.agents import ROSTER
from agent_protocols.agents.planner import plan_agents
from agent_protocols.agents.tasks import ROUTING_QUERIES
from agent_protocols.a2a_stack import client_helper
from agent_protocols.a2a_stack.servers import a2a_server_spec
from agent_protocols.brain.base import Turn
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.proc import manager

PROOF = (
    "Discovery is a protocol feature: the Agent Card is a machine-readable capability "
    "manifest fetched from a well-known URL, and dispatch is peer-to-peer over JSON-RPC. "
    "No central registry, no shared process — each agent owns its identity and endpoint."
)


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    notes: list[str] = []
    start = time.perf_counter()
    keys = ["research", "math", "writer"]
    await manager.up([a2a_server_spec(k) for k in keys])

    console.section("Step 1 — discover: resolve every Agent Card")
    cards = {}
    for key in keys:
        spec = ROSTER[key]
        console.wire("<-", f"GET {spec.url}/.well-known/agent-card.json")
        card = await client_helper.resolve_card(spec.url)
        cards[key] = card
        console.say(
            f"card[{key}]",
            f"{card.name} — skills={[s.name for s in card.skills]} "
            f"streaming={card.capabilities.streaming}",
            color="cyan",
        )
        events.append(f"resolved card {card.name}")

    console.section("Step 2 — dispatch: pick a card per question, send peer-to-peer")
    for question, expected in ROUTING_QUERIES:
        if ctx.brain.name == "mock":
            chosen = plan_agents(question)[0]
            console.note(f"router brain=mock → shared rule-based planner picked '{chosen}'")
        else:
            skill_blurbs = "\n".join(
                f"- {k}: {ROSTER[k].name} — {ROSTER[k].skill_description}" for k in keys
            )
            answer = await ctx.brain.chat(
                "You are a router. Reply with EXACTLY one word from: research, math, writer. "
                "No punctuation.",
                [Turn(role="user", text=f"Agents:\n{skill_blurbs}\n\nQuestion: {question}")],
            )
            chosen = answer.strip().lower().strip(".")
            chosen = chosen if chosen in keys else plan_agents(question)[0]
            console.say("router brain", f"picked '{chosen}' (raw: {answer.strip()!r})", "cyan")
        console.wire("->", f"JSON-RPC message/send → {ROSTER[chosen].name}", question[:80])
        reply, _cid, report = await client_helper.send_text(ROSTER[chosen].url, question)
        console.wire("<-", f"final task {report.statuses}", reply[:80])
        console.say(ROSTER[chosen].name, reply, color="green", indent=2)
        events.append(f"q→{chosen} reply_ok={bool(reply)}")
        if chosen != expected:
            notes.append(f"routing: expected {expected}, chose {chosen}")

    dispatched = [e for e in events if e.startswith("q→")]
    ok = bool(dispatched) and all("reply_ok=True" in e for e in dispatched)
    return DemoResult(
        name="a2a-routing",
        ok=ok,
        events=events,
        notes=notes,
        duration_s=time.perf_counter() - start,
    )
