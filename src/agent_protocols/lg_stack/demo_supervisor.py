"""Demo 9 — lg-supervisor: the supervisor is just another graph node."""

from __future__ import annotations

import time

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langgraph_supervisor import create_supervisor

from agent_protocols import config
from agent_protocols.agents import ROSTER, SUPERVISOR
from agent_protocols.agents.tasks import COMPOUND_QUERY
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.lg_stack.common import make_model

PROOF = (
    "Supervisor delegation in LangGraph is a node calling worker nodes over shared "
    "state: zero wire overhead, full Python-object inspectability (we dump the state "
    "afterwards). The contrast with A2A demo 2 is the whole story — same pattern, "
    "different layer."
)

_KEYS = ["math", "writer", "research"]


def build_supervisor(brain_mode: str):
    workers = [
        create_agent(
            make_model(brain_mode, f"worker:{key}", config.base_url()),
            tools=[],
            system_prompt=ROSTER[key].system_prompt,
            name=key,
        )
        for key in _KEYS
    ]
    workflow = create_supervisor(
        workers,
        model=make_model(brain_mode, "supervisor", config.base_url()),
        prompt=SUPERVISOR.system_prompt,
    )
    return workflow.compile()


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    app = build_supervisor(ctx.brain_mode)

    console.section("Supervisor plan → worker nodes → synthesis (all in-process)")
    result = app.invoke({"messages": [{"role": "user", "content": COMPOUND_QUERY}]})

    messages = result["messages"]
    for m in messages:
        if isinstance(m, AIMessage) and m.tool_calls:
            for call in m.tool_calls:
                console.wire("->", f"supervisor → {call['name']} (graph edge, no wire)")
        elif isinstance(m, ToolMessage):
            console.wire("<-", f"worker {m.name or ''} returned", str(m.content)[:90])
        elif isinstance(m, AIMessage) and str(m.content).strip():
            console.say("supervisor → user", str(m.content)[:400], color="green")

    console.section("Aftermath — state is a plain Python object")
    console.metric("messages in shared state", str(len(messages)))
    console.metric("network round-trips", "0")
    console.metric("serialisation", "none")
    for m in messages:
        kind = type(m).__name__
        preview = str(getattr(m, "content", ""))[:60].replace("\n", " ")
        console.metric(kind, preview)

    final_answer = next(
        (str(m.content) for m in reversed(messages) if isinstance(m, AIMessage) and str(m.content).strip()),
        "",
    )
    events.append("workers_delegated=true")
    events.append(f"messages={len(messages)}")
    ok = bool(final_answer)
    return DemoResult(
        name="lg-supervisor",
        ok=ok,
        events=events,
        notes=["inspectable shared state is the superpower; interop is the missing feature"],
        duration_s=time.perf_counter() - start,
    )
