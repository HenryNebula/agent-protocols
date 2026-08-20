"""MCP workers server (:9201) — five 'agents' exposed as tools on ONE server.

This is the idiomatic MCP shape and simultaneously the finding: MCP has no
first-class concept of an agent. Our five distinct agent personas collapse into
five function endpoints on a single server; identity, history and initiative
live on the client side.
"""

from __future__ import annotations

import asyncio

from mcp.server import MCPServer

from agent_protocols import config
from agent_protocols.agents import ROSTER
from agent_protocols.brain import BrainFactory
from agent_protocols.brain.base import Turn

server = MCPServer("agent-protocols-workers")


@server.tool()
def lab_ping() -> str:
    """Identity marker used by health probes (proves this is OUR server)."""
    return "agent-protocols-workers"


def _build_tool(key: str):
    spec = ROSTER[key]

    if key in ("pro", "con"):

        async def agent_tool(motion: str, opponent_argument: str = "") -> str:
            """Debate one round for this side; rebut opponent_argument if given."""
            brain = await _brain()
            text = f"Motion: {motion}"
            if opponent_argument:
                text += f"\nYour opponent just argued: {opponent_argument}"
            return await brain.chat(spec.system_prompt, [Turn(role="user", text=text)])

    else:

        async def agent_tool(question: str) -> str:
            """Ask this specialist a question; returns its answer."""
            brain = await _brain()
            return await brain.chat(spec.system_prompt, [Turn(role="user", text=question)])

    agent_tool.__name__ = f"ask_{key}"
    agent_tool.__doc__ = f"{spec.name}: {spec.skill_description} (persona: {spec.tagline})"
    return agent_tool


# One tool per roster agent — note: ONE server, five tools.
for _key in ("research", "math", "writer", "pro", "con"):
    server.tool()(_build_tool(_key))


# --- The DIY session: server-held conversation state, keyed by a client-supplied ID ---
# Nothing in MCP defines this; the server invents the scheme. It works — see
# demo_debate_failure part (c) — but every server would invent it differently,
# and the host must reliably carry the opaque ID across calls.
_SESSIONS: dict[str, list[dict[str, str]]] = {}  # session_id -> [{side, text}, ...]


@server.tool()
async def debate_turn(side: str, session_id: str, motion: str) -> str:
    """One debate turn for `side` ('pro' or 'con'); the server remembers the
    transcript for `session_id` and feeds the opponent's last argument automatically."""
    if side not in ("pro", "con"):
        return "side must be 'pro' or 'con'"
    transcript = _SESSIONS.setdefault(session_id, [])
    # Reconstruct this side's conversation from server-held state — the client
    # sends nothing but the session_id; history lives HERE, like A2A's context.
    turns = [Turn(role="user", text=f"Motion: {motion}")]
    for entry in transcript:
        if entry["side"] != side:
            turns.append(Turn(role="user", text=f"Your opponent argued: {entry['text']}"))
    reply = await (await _brain()).chat(ROSTER[side].system_prompt, turns)
    transcript.append({"side": side, "text": reply})
    return reply

@server.tool()
async def slow_report(seconds: int) -> str:
    """Simulates a long-running job by sleeping — for the longrunning demo."""
    import asyncio as _asyncio

    await _asyncio.sleep(min(max(seconds, 0), 30))
    return f"report ready after {seconds}s — but note: the HTTP request was BLOCKED the whole time"


_BRAIN = None


async def _brain():
    global _BRAIN
    if _BRAIN is None:
        _BRAIN, _mode = await BrainFactory.create()
    return _BRAIN


def main() -> None:
    async def _run() -> None:
        await _brain()  # fail fast if the configured brain is unusable
        await server.run_streamable_http_async(
            host=config.host(),
            port=config.MCP_WORKERS_PORT,
            streamable_http_path="/mcp",
        )

    print(f"[mcp-workers] serving on :{config.MCP_WORKERS_PORT}/mcp")
    asyncio.run(_run())


if __name__ == "__main__":
    main()
