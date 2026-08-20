"""Demo 11 — compose: LangGraph orchestrator + A2A workers + MCP tool.

The punchline. A LangGraph supervisor (in-process orchestration layer) drives
workers that live behind the OTHER two protocols: research and writing hop over
A2A wire protocol; arithmetic hops over MCP. Three layers, one request, each
doing the job it is actually good at.
"""

from __future__ import annotations

import time

from langchain_core.messages import AIMessage, ToolMessage
from langgraph_supervisor import create_supervisor

from agent_protocols import config
from agent_protocols.agents import SUPERVISOR
from agent_protocols.agents.tasks import COMPOSE_QUERY
from agent_protocols.a2a_stack.servers import a2a_server_spec
from agent_protocols.compose import a2a_tools, mcp_tools
from agent_protocols.compose.a2a_tools import ask_a2a_research, ask_a2a_writer
from agent_protocols.compose.mcp_tools import ask_mcp_math
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.proc import manager
from agent_protocols.lg_stack.common import make_model
from agent_protocols.mcp_stack.mcp_servers import workers_server_spec

PROOF = (
    "The three stacks are layers, not competitors: LangGraph orchestrates the plan "
    "(in-process graph), A2A carries agent-to-agent delegation (autonomous server-side "
    "agents with cards and task state), MCP extends the orchestrator with tools. "
    "Interoperability is exactly the seam where LangGraph alone cannot help — and "
    "where A2A/MCP slot in cleanly."
)

_WIRE_TOOLS = {"research": ask_a2a_research, "writer": ask_a2a_writer, "math": ask_mcp_math}
_TOOL_NAMES = {"research": "ask_a2a_research", "writer": "ask_a2a_writer", "math": "ask_mcp_math"}


def _supervisor_model(brain_mode: str):
    if brain_mode.startswith("openai:"):
        return make_model(brain_mode, "supervisor", config.base_url())
    from agent_protocols.lg_stack.common import FakeAgentChatModel

    return FakeAgentChatModel(role="supervisor", tool_map=_TOOL_NAMES)


def build_composed_app(brain_mode: str):
    """Two-layer composition: the supervisor calls cross-protocol wire tools directly.

    The tools ARE the workers — ask_mcp_math hops to the MCP server, ask_a2a_* hop
    to A2A server agents. (An earlier variant routed through nested worker agents;
    with small models the supervisor under-delegated to one worker, so the direct
    tool form is used — same protocol seams, more reliable planning.)
    """
    workflow = create_supervisor(
        [],
        model=_supervisor_model(brain_mode),
        tools=[_WIRE_TOOLS[key] for key in ("math", "research", "writer")],
        prompt=(
            SUPERVISOR.system_prompt
            + " Call the tool that matches EACH subtask: arithmetic → ask_mcp_math, "
            "protocol facts → ask_a2a_research, writing → ask_a2a_writer. Never answer a "
            "subtask yourself."
        ),
    )
    return workflow.compile()


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    await manager.up(
        [a2a_server_spec("research"), a2a_server_spec("writer"), workers_server_spec()]
    )

    console.section("One graph, three protocols")
    console.metric("orchestration", "LangGraph supervisor (in-process)")
    console.metric("research + writing", "A2A servers :9101/:9103 (agent↔agent)")
    console.metric("arithmetic", "MCP server :9201 (agent→tool)")

    app = build_composed_app(ctx.brain_mode)
    console.say("user", COMPOSE_QUERY, color="cyan")
    console.note("supervisor delegates; each worker's tool crosses a real protocol boundary:")
    result = await app.ainvoke({"messages": [{"role": "user", "content": COMPOSE_QUERY}]})

    messages = result["messages"]
    for m in messages:
        if isinstance(m, AIMessage) and m.tool_calls:
            for call in m.tool_calls:
                label = call["name"]
                proto = "A2A" if "a2a" in label else ("MCP" if "mcp" in label else "graph edge")
                console.wire("->", f"{proto}: {label}", str(call.get("args", {}))[:70], indent=4)
        elif isinstance(m, ToolMessage):
            console.wire("<-", f"result ← {m.name}", str(m.content)[:70], indent=4)

    final_answer = next(
        (str(m.content) for m in reversed(messages) if isinstance(m, AIMessage) and str(m.content).strip()),
        "",
    )
    console.section("Synthesis")
    console.say("supervisor → user", final_answer[:400], color="green")
    events.append(f"a2a_hops={sum(1 for c in a2a_tools.CALLS if c.startswith('a2a:'))}")
    events.append(f"mcp_hops={sum(1 for c in mcp_tools.CALLS if c.startswith('mcp:'))}")
    a2a_tools.CALLS.clear()
    mcp_tools.CALLS.clear()
    ok = bool(final_answer)
    return DemoResult(
        name="compose",
        ok=ok,
        events=events,
        notes=["LangGraph chose the plan; A2A/MCP carried the work across process boundaries"],
        duration_s=time.perf_counter() - start,
    )
