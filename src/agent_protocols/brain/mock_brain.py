"""Deterministic brain: makes every demo runnable offline and reproducible.

Strategy (documented on purpose — this is a demo oracle, not intelligence):
  1. arithmetic in the last user turn  -> safe evaluation, stated as math
  2. protocol keywords                  -> curated fact sheet
  3. writing verbs                      -> templated prose around the topic
  4. persona markers in system prompt   -> debate personas (PRO/CON/JUDGE)
  5. otherwise                          -> generic acknowledgement

Persona tags like ``<<mock:pro>>`` are appended to system prompts by the roster
so this brain can act as different agents without any network.
"""

from __future__ import annotations

import re

from agent_protocols.brain.base import Brain, Turn

# --- Fact sheet: the research agent's world knowledge (on-theme by design). ---
FACTS: dict[str, str] = {
    "a2a": (
        "A2A (Agent2Agent, now a Linux Foundation project, spec 1.0) is an open protocol for "
        "agent-to-agent communication: each agent advertises an Agent Card (name, skills, "
        "endpoint), and peers exchange messages over HTTP JSON-RPC with a task lifecycle "
        "(submitted/working/completed), multi-turn contexts, and SSE streaming."
    ),
    "agent card": (
        "The A2A Agent Card is a machine-readable capability manifest served at a well-known "
        "URL. Clients use it for discovery: read the card, see the skills, decide who to talk "
        "to. MCP has no equivalent — tool lists exist, but 'who is this agent' does not."
    ),
    "mcp": (
        "MCP (Model Context Protocol, current spec 2026-07-28) connects LLM applications to "
        "tools and data. A client (host agent) calls tools on a server; the server cannot "
        "initiate turns. It is an extension layer, not a federation layer."
    ),
    "sampling": (
        "MCP sampling is inverted control: an MCP server asks the *client* to run an LLM "
        "completion on its behalf. It lets a tool-rich server borrow the host's model, but it "
        "is a client-host relationship, not peer agents negotiating."
    ),
    "langgraph": (
        "LangGraph is an in-process orchestration framework: agents are nodes in a state graph "
        "sharing Python objects. Supervisor, swarm, and debate patterns are graph edges — "
        "there is no wire protocol and no cross-process interoperability story."
    ),
    "supervisor": (
        "The supervisor pattern routes work from one orchestrating agent to specialised worker "
        "agents and synthesises their results. In A2A the supervisor is itself an A2A client; "
        "in MCP the host LLM plays supervisor over tools; in LangGraph it is just a node."
    ),
}

PRO_ARGS = [
    "Standards beat ad-hoc glue: a published contract means teams can swap implementations without re-plumbing.",
    "Discovery pays for itself: capability manifests let orchestrators find the right agent at runtime instead of hardcoding endpoints.",
    "Auditability: task lifecycles and message boundaries give ops teams something to trace when (not if) agents misbehave.",
]

CON_ARGS = [
    "Most teams have three agents in one repo; a federation protocol is bureaucracy for a party of one.",
    "Every protocol hop is a serialisation boundary — you trade shared-memory speed for JSON on localhost.",
    "The hard part of multi-agent systems is context and errors, not transport; none of these specs solve that.",
]

_ARITH_RE = re.compile(r"\d+(?:\.\d+)?(?:\s*[-+*/^]\s*\d+(?:\.\d+)?)+")
_SAFE_EXPR_RE = re.compile(r"^[\d\s+\-*/().^%]+$")
_WRITE_LEAD_RE = re.compile(r"^(write|draft|summarize|rewrite|polish)\b", re.IGNORECASE)
_WRITE_RE = re.compile(r"\b(write|draft|paragraph|sentence|summar|polish|prose)\b", re.IGNORECASE)
_TOPIC_RE = re.compile(r"(?:about|explaining|on)\s+([^.?!\n]{3,60})", re.IGNORECASE)


def _safe_eval(expr: str) -> str:
    expr = expr.replace("^", "**").replace("x", "*")
    if not _SAFE_EXPR_RE.match(expr):
        return ""
    try:
        value = eval(expr, {"__builtins__": {}}, {})  # noqa: S307 — validated charset above
    except Exception:
        return ""
    return str(int(value)) if float(value).is_integer() else str(value)


def last_user_text(turns: list[Turn]) -> str:
    return next((t.text for t in reversed(turns) if t.role == "user"), "")


class MockBrain(Brain):
    name = "mock"

    async def chat(self, system: str, turns: list[Turn]) -> str:
        question = last_user_text(turns)
        persona = _persona(system)
        prior = next((t.text for t in reversed(turns) if t.role == "assistant"), "")

        # Debate personas are handled before generic domains.
        if persona in ("pro", "con"):
            return self._debate(persona, question, prior, turns)
        if persona == "judge":
            return self._judge(prior, question)
        if persona == "supervisor" and "RESULTS[" in question:
            return self._synthesis(question)

        # 1. Arithmetic wins: it is unambiguous and checkable. The math persona
        #    always computes; other personas only compute when no writing intent
        #    is present (the writer persona folds the number INTO its prose).
        match = _ARITH_RE.search(question)
        wants_prose = bool(_WRITE_RE.search(question)) and persona in ("writer", "")
        if match and (persona == "math" or not _WRITE_RE.search(question)):
            value = _safe_eval(match.group(0))
            if value:
                return f"{match.group(0).replace(' ', '')} = {value}"

        # 2. Explicit writing requests outrank fact lookup so the writer agent's
        #    transcript is visually distinct from research's.
        if _WRITE_LEAD_RE.match(question.strip()) or (match and wants_prose):
            return self._prose(question)

        # 3. Fact sheet lookup by keyword salience (longest match wins).
        hit = max(
            (k for k in FACTS if k in question.lower()),
            key=len,
            default=None,
        )
        if hit:
            return FACTS[hit]

        # 4. Writing requests phrased as questions mid-sentence.
        if _WRITE_RE.search(question):
            return self._prose(question)

        return (
            f"[mock:{persona or 'agent'}] Acknowledged: {question.strip()[:120]!r}. "
            "No deterministic rule matched; a real model would answer here."
        )

    def _debate(self, persona: str, motion: str, prior_opponent: str, turns: list[Turn]) -> str:
        args = PRO_ARGS if persona == "pro" else CON_ARGS
        # Round number is stateless: each round beyond the first arrives as an
        # extra user turn (the orchestrator feeds back the opponent's argument).
        user_turns = sum(1 for t in turns if t.role == "user")
        round_no = min(max(user_turns - 1, 0), len(args) - 1)
        quote = f' Your opponent argued "{_tail(prior_opponent, 10)}" — ' if prior_opponent else " "
        rebut = "which confuses plumbing standards with product value." if prior_opponent else ""
        return (
            f"[mock:{persona} r{round_no + 1}] {args[round_no]}.{quote}{rebut} "
            f"(motion: {motion.strip()[:60]!r})"
        )

    def _synthesis(self, question: str) -> str:
        block = question.split("RESULTS[", 1)[-1].rsplit("]", 1)[0]
        findings = [line.strip() for line in block.splitlines() if line.strip()]
        digest = "; ".join(f[:70] for f in findings)
        return (
            f"[mock:supervisor] Delegation complete — {len(findings)} specialist(s) consulted. "
            f"Consolidated answer: {digest}. Original request satisfied end-to-end."
        )

    def _judge(self, prior: str, motion: str) -> str:
        return (
            "[mock:judge] Weighing three rounds each: PRO wins on interoperability and audit "
            f"trail; CON wins on honest scoping. Verdict: adopt A2A/MCP at service boundaries, "
            f"keep LangGraph inside the process. Motion ({motion.strip()[:50]!r}) — split decision, PRO on points."
        )

    def _prose(self, question: str) -> str:
        topic = ""
        m = _TOPIC_RE.search(question)
        if m:
            topic = m.group(1).strip()
        topic = topic or question.strip()[:60]
        arith = _ARITH_RE.search(question)
        number = _safe_eval(arith.group(0)) if arith else None
        anchor = f"the number {number}" if number else topic
        return (
            f"[mock:writer] In practice, {anchor} looks less like magic and more like good "
            f"plumbing. Teams start with one capable agent, then add a second, and suddenly "
            f"the question of who talks to whom — and in what format — becomes real. That is "
            f"the seam {topic if topic != anchor else 'such a system'} addresses: agree on the "
            "contract, keep the internals opaque, and let each side evolve behind a stable interface."
        )


def _tail(text: str, words: int) -> str:
    parts = text.split()
    return " ".join(parts[-words:])


def _persona(system: str) -> str:
    m = re.search(r"<<mock:(\w+)>>", system)
    if m:
        return m.group(1)
    # Fallback for prompts without a mock tag (e.g. an ad-hoc judge prompt).
    lowered = system.lower()
    if "debate judge" in lowered or "judge" in lowered and "weigh" in lowered:
        return "judge"
    return ""
