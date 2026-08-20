"""Rule-based planner shared by every stack.

The SAME deterministic routing logic is used by the A2A supervisor agent, the
MCP host-loop fallback, and the LangGraph mock model. Deliberate: it makes the
three stacks directly comparable — differences in the transcripts come from the
protocol mechanics, never from the routing brain.
"""

from __future__ import annotations

import re

from agent_protocols.agents.roster import ROSTER

_ARITH_RE = re.compile(r"\d+(?:\.\d+)?(?:\s*[-+*/^]\s*\d+(?:\.\d+)?)+")
_RESEARCH_RE = re.compile(r"\b(a2a|mcp|model context|langgraph|protocol|agent card|sampling)\b", re.IGNORECASE)
_WRITE_RE = re.compile(r"\b(write|draft|paragraph|sentence|summar|polish)\b", re.IGNORECASE)
_WRITE_LEAD_RE = re.compile(r"^(write|draft|summarize|rewrite|polish)\b", re.IGNORECASE)


def plan_agents(query: str) -> list[str]:
    """Return ordered agent keys that should handle this query (deduplicated)."""
    wants_math = bool(_ARITH_RE.search(query))
    wants_research = bool(_RESEARCH_RE.search(query))
    wants_write = bool(_WRITE_RE.search(query))
    writes_first = wants_write and bool(_WRITE_LEAD_RE.match(query.strip()))

    plan: list[str] = []
    if wants_math:
        plan.append("math")
    if wants_research and not writes_first:
        plan.append("research")
    if wants_write:
        plan.append("writer")
    if wants_research and writes_first:
        plan.append("research")
    return plan or ["research"]


def agent_display(key: str) -> str:
    return ROSTER[key].name if key in ROSTER else key
