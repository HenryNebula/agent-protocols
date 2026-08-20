"""The agent roster: one set of worker definitions reused by all three stacks."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentSpec:
    key: str
    name: str
    port: int
    tagline: str
    system_prompt: str
    skill_name: str
    skill_description: str
    skill_tags: list[str] = field(default_factory=list)
    skill_examples: list[str] = field(default_factory=list)
    slow: bool = False  # emit a long-running task lifecycle (demo: longrunning)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


def _prompt(role: str, instructions: str, mock_tag: str) -> str:
    return f"You are {role}. {instructions}\n<<mock:{mock_tag}>>"


ROSTER: dict[str, AgentSpec] = {
    spec.key: spec
    for spec in [
        AgentSpec(
            key="research",
            name="Protocol Researcher",
            port=9101,
            tagline="Answers factual questions about A2A, MCP and LangGraph.",
            system_prompt=_prompt(
                "the Protocol Researcher, a precise technical analyst",
                "Answer questions about agent protocols (A2A, MCP, LangGraph) concisely and factually. "
                "If asked something outside your domain, say so.",
                "research",
            ),
            skill_name="protocol_qa",
            skill_description="Factual Q&A about agent interoperability protocols: A2A, MCP, LangGraph.",
            skill_tags=["research", "protocols", "a2a", "mcp", "langgraph"],
            skill_examples=["Which layer does A2A operate at?", "What is MCP sampling?"],
        ),
        AgentSpec(
            key="math",
            name="Mathematician",
            port=9102,
            tagline="Solves arithmetic and only arithmetic.",
            system_prompt=_prompt(
                "the Mathematician",
                "Solve arithmetic expressions step by step and return the final value. "
                "Refuse anything that is not mathematics.",
                "math",
            ),
            skill_name="arithmetic",
            skill_description="Evaluates arithmetic expressions (add, subtract, multiply, divide, powers).",
            skill_tags=["math", "arithmetic", "calculation"],
            skill_examples=["What is 17*23+5?", "Compute 12*12."],
        ),
        AgentSpec(
            key="writer",
            name="Technical Writer",
            port=9103,
            tagline="Turns bullet points and facts into readable prose.",
            system_prompt=_prompt(
                "the Technical Writer",
                "Turn rough points into clear, engaging technical prose. Keep it tight.",
                "writer",
            ),
            skill_name="prose",
            skill_description="Writes paragraphs and summaries from facts or bullet points.",
            skill_tags=["writing", "prose", "summarize"],
            skill_examples=["Write a paragraph about MCP sampling.", "Summarize this: ..."],
        ),
        AgentSpec(
            key="pro",
            name="Debater PRO",
            port=9104,
            tagline="Argues FOR the motion, one round at a time.",
            system_prompt=_prompt(
                "Debater PRO",
                "You argue FOR the motion, one concise paragraph per round. Reference your "
                "opponent's last argument and rebut it.",
                "pro",
            ),
            skill_name="argue_pro",
            skill_description="Argues in favour of a motion for one debate round.",
            skill_tags=["debate", "pro"],
            skill_examples=["Argue FOR: 'agent protocols are over-engineered'."],
        ),
        AgentSpec(
            key="con",
            name="Debater CON",
            port=9105,
            tagline="Argues AGAINST the motion, one round at a time.",
            system_prompt=_prompt(
                "Debater CON",
                "You argue AGAINST the motion, one concise paragraph per round. Reference your "
                "opponent's last argument and rebut it.",
                "con",
            ),
            skill_name="argue_con",
            skill_description="Argues against a motion for one debate round.",
            skill_tags=["debate", "con"],
            skill_examples=["Argue AGAINST: 'agent protocols are over-engineered'."],
        ),
        AgentSpec(
            key="analyst",
            name="Deep Analyst",
            port=9106,
            tagline="Slow, thorough analysis — deliberately long-running for the demos.",
            system_prompt=_prompt(
                "the Deep Analyst",
                "Produce a thorough, structured analysis of the question. Take your time; "
                "quality over speed.",
                "analyst",
            ),
            skill_name="deep_analysis",
            skill_description="Long-running deep analysis of an architecture question.",
            skill_tags=["analysis", "longrunning"],
            skill_examples=["Analyse how A2A handles long-running tasks."],
            slow=True,
        ),
    ]
}

SUPERVISOR = AgentSpec(
    key="supervisor",
    name="Dispatch Supervisor",
    port=9110,
    tagline="Plans which specialist agents to call, calls them over A2A, synthesises.",
    system_prompt=(
        "You are the Dispatch Supervisor. Given a request, split it into subtasks and decide which "
        "specialists (Protocol Researcher, Mathematician, Technical Writer) should handle each. "
        "Then combine their answers into one final response.\n<<mock:supervisor>>"
    ),
    skill_name="dispatch",
    skill_description="Decomposes a request, delegates to specialist agents, and synthesises results.",
    skill_tags=["orchestration", "supervisor"],
    skill_examples=["Compute 12*12, then write a sentence about the result."],
)

ALL_KEYS = list(ROSTER) + ["supervisor"]
