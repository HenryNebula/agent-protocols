"""Demo 10 — lg-debate: a debate is a graph cycle on shared state.

Contrast with A2A demo 3 and MCP demo 6: nothing here *communicates*. PRO and
CON are function nodes mutating a shared transcript list; the "conversation"
is a for-loop drawn as graph edges. Powerful, simple — and orthogonal to
interoperability.
"""

from __future__ import annotations

import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agent_protocols.agents import ROSTER
from agent_protocols.agents.tasks import DEBATE_MOTION, DEBATE_ROUNDS
from agent_protocols.brain.base import Turn
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console


class DebateState(TypedDict):
    motion: str
    round_no: int
    transcript: list[str]  # alternating pro/con paragraphs
    verdict: str


PROOF = (
    "A debate in LangGraph is a cyclic graph over one state dict: pro→con→pro…→judge. "
    "No messages cross a boundary; there is no boundary. This is the cleanest "
    "demonstration that LangGraph solves orchestration, not communication."
)


def _persona_node(key: str):
    spec = ROSTER[key]

    async def node(state: DebateState) -> dict:
        history = [Turn(role="user", text=state["motion"])]
        for i, line in enumerate(state["transcript"]):
            speaker = "pro" if i % 2 == 0 else "con"
            if speaker == key:
                continue
            history.append(Turn(role="user", text=f"Your opponent argued: {line}"))
        reply = await _brain().chat(spec.system_prompt, history)
        return {"transcript": state["transcript"] + [reply]}

    return node


_BRAIN_INSTANCE = None


def _brain():
    global _BRAIN_INSTANCE
    if _BRAIN_INSTANCE is None:
        from agent_protocols.brain import BrainFactory
        import asyncio

        _BRAIN_INSTANCE, _mode = asyncio.run(BrainFactory.create())
    return _BRAIN_INSTANCE


def set_brain(brain) -> None:
    global _BRAIN_INSTANCE
    _BRAIN_INSTANCE = brain


def build_debate_graph():
    graph = StateGraph(DebateState)

    async def pro(state: DebateState) -> dict:
        return await _persona_node("pro")(state)

    async def con(state: DebateState) -> dict:
        return await _persona_node("con")(state)

    async def judge(state: DebateState) -> dict:
        history = [
            Turn(role="user", text=f"Motion: {state['motion']}"),
        ]
        for i, line in enumerate(state["transcript"]):
            history.append(Turn(role="assistant" if i % 2 == 0 else "user", text=line))
        verdict = await _brain().chat(
            "You are a debate judge. Weigh both sides and declare a winner in two sentences. <<mock:judge>>",
            history,
        )
        return {"verdict": verdict}

    def more_rounds(state: DebateState) -> str:
        rounds_done = len(state["transcript"]) // 2
        if rounds_done >= DEBATE_ROUNDS:
            return "judge"
        # even count → pro's turn next; odd count → con rebuts
        return "pro" if len(state["transcript"]) % 2 == 0 else "con"

    graph.add_node("pro", pro)
    graph.add_node("con", con)
    graph.add_node("judge", judge)
    graph.add_edge(START, "pro")
    graph.add_conditional_edges("pro", more_rounds, {"pro": "pro", "con": "con", "judge": "judge"})
    graph.add_conditional_edges("con", more_rounds, {"pro": "pro", "con": "con", "judge": "judge"})
    graph.add_edge("judge", END)
    return graph.compile()


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    set_brain(ctx.brain)
    app = build_debate_graph()

    console.section(f"{DEBATE_ROUNDS} rounds of pro→con as graph edges (shared list, no messages)")
    state: DebateState = {"motion": DEBATE_MOTION, "round_no": 0, "transcript": [], "verdict": ""}
    result_state = await app.ainvoke(state, {"recursion_limit": 60})
    for i, line in enumerate(result_state["transcript"]):
        side = "PRO" if i % 2 == 0 else "CON"
        console.wire("·", f"graph edge → {'pro' if i % 2 == 0 else 'con'} (state mutation)")
        console.say(f"{side} r{i // 2 + 1}", line[:280], color="green" if i % 2 == 0 else "magenta", indent=2)
    console.wire("·", "graph edge → judge")
    console.say("JUDGE", result_state["verdict"], color="yellow")

    rounds = len(result_state["transcript"]) // 2
    events.append(f"rounds={rounds}")
    events.append("transcript_in_shared_state=true")
    ok = rounds >= DEBATE_ROUNDS and bool(result_state["verdict"])
    return DemoResult(
        name="lg-debate",
        ok=ok,
        events=events,
        notes=["nodes mutated a shared dict — no protocol was used or needed"],
        duration_s=time.perf_counter() - start,
    )
