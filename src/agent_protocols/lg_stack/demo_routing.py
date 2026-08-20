"""Demo 8 — lg-routing: swarm handoffs, trivially in-process.

Same three questions as the A2A/MCP routing demos. Watch what does NOT exist
here: no discovery, no wire, no serialisation — a handoff is a tool call that
returns Command(goto=...) and mutates shared state. That is the point.
"""

from __future__ import annotations

import time

from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from langgraph_swarm import create_handoff_tool, create_swarm

from agent_protocols import config
from agent_protocols.agents import ROSTER
from agent_protocols.agents.tasks import ROUTING_QUERIES
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.lg_stack.common import make_model

PROOF = (
    "In-process handoff is trivial: agents share one state object, a handoff is just "
    "a tool call returning a graph command, and 'routing' costs a dict lookup. Nothing "
    "is discovered, encoded, or negotiated — which is exactly why this is an "
    "orchestration framework, not an interop protocol."
)

_KEYS = ["research", "math", "writer"]


def build_swarm(brain_mode: str):
    agents = []
    for key in _KEYS:
        spec = ROSTER[key]
        others = [create_handoff_tool(
            agent_name=other,
            name=f"transfer_to_{other}",
            description=f"Transfer the conversation to {ROSTER[other].name}.",
        ) for other in _KEYS if other != key]
        agents.append(
            create_agent(
                make_model(brain_mode, f"swarm:{key}", config.base_url()),
                tools=others,
                system_prompt=spec.system_prompt,
                name=key,
            )
        )
    workflow = create_swarm(agents, default_active_agent="research")
    return workflow.compile(checkpointer=InMemorySaver())


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    notes: list[str] = []
    start = time.perf_counter()
    app = build_swarm(ctx.brain_mode)

    console.section("One process, one state object, zero network")
    console.metric("transport", "none — in-memory graph edges")
    console.metric("discovery", "none — python imports")

    config_run = {"configurable": {"thread_id": "lg-routing-demo"}}
    for question, expected in ROUTING_QUERIES:
        console.say("user", question, color="cyan")
        for step in app.stream(
            {"messages": [{"role": "user", "content": question}]},
            config_run,
            stream_mode="updates",
        ):
            for node_name, update in step.items():
                active = update.get("active_agent")
                if active:
                    console.wire("·", f"handoff → active_agent={active}")
                msgs = update.get("messages") or []
                for m in msgs:
                    if getattr(m, "tool_calls", None):
                        for call in m.tool_calls:
                            console.wire("->", f"in-process tool call {call['name']} (no wire)")
        final = app.get_state(config_run)
        active = final.values.get("active_agent")
        last = final.values["messages"][-1]
        console.say(f"{active} (final)", str(last.content)[:300], color="green", indent=2)
        events.append(f"q→{active}")
        if active != expected:
            notes.append(f"expected {expected}, swarm landed on {active}")
        # fresh thread per question so routing starts from scratch
        config_run = {"configurable": {"thread_id": f"lg-routing-demo-{len(events)}"}}

    ok = all("→" in e for e in events)
    return DemoResult(
        name="lg-routing",
        ok=ok,
        events=events,
        notes=notes or ["handoffs were graph-edge state mutations; nothing left the process"],
        duration_s=time.perf_counter() - start,
    )
