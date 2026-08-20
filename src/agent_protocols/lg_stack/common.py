"""LangGraph shared plumbing: real ChatOpenAI or a deterministic fake model.

The fake model makes every LangGraph demo runnable offline and reproducible:
routing decisions come from the shared rule-based planner (same logic as the
A2A supervisor and the MCP fallback router), worker replies from MockBrain.
Real mode points ChatOpenAI at the local OpenAI-compatible server.
"""

from __future__ import annotations

from typing import Any, Optional

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agent_protocols.agents import ROSTER, SUPERVISOR
from agent_protocols.agents.planner import plan_agents
from agent_protocols.brain.mock_brain import MockBrain

_mock = MockBrain()


def _last_human(messages: list[BaseMessage]) -> str:
    for m in reversed(messages):
        if m.type == "human":
            return str(m.content)
    return ""


def _tool_results(messages: list[BaseMessage]) -> list[str]:
    # Only actual work tools — skip supervisor handoff bookkeeping messages.
    return [
        str(m.content)
        for m in messages
        if isinstance(m, ToolMessage) and not str(getattr(m, "name", "")).startswith("transfer")
    ]


def _called_agents(messages: list[BaseMessage]) -> set[str]:
    called: set[str] = set()
    for m in messages:
        if isinstance(m, AIMessage):
            for call in m.tool_calls or []:
                name = call.get("name", "")
                if name.startswith("transfer_to_"):
                    called.add(name.removeprefix("transfer_to_"))
    return called


class FakeAgentChatModel(BaseChatModel):
    """Deterministic stand-in used when no model server is reachable.

    role:
      - "swarm:<key>"  — this agent answers if the planner picks it, else hands off
      - "supervisor"   — calls transfer_to_<key> per plan, then synthesises
      - "worker:<key>" — always answers with its MockBrain persona
    """

    role: str = "worker:research"
    tool_map: dict[str, str] = {}  # agent key → wire tool name (compose demo)
    call_counter: int = 0

    @property
    def _llm_type(self) -> str:
        return "fake-agent"

    def bind_tools(self, tools, **kwargs):  # noqa: ANN001 — langchain signature
        """The fake decides tool calls itself; binding is a no-op."""
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: Optional[list[str]] = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._reply(messages))])

    def _reply(self, messages: list[BaseMessage]) -> AIMessage:
        self.call_counter += 1
        call_id = f"call_{self.role.replace(':', '_')}_{self.call_counter}"
        question = _last_human(messages)

        if self.role.startswith("worker:"):
            key = self.role.split(":", 1)[1]
            answer = _mock_reply(ROSTER[key].system_prompt, question)
            return AIMessage(content=answer)

        if self.role.startswith("wire_worker:"):
            # Compose demo: the worker's only job is to call its WIRE tool
            # (an A2A send or an MCP call), then relay the result upward.
            # Careful: supervisor handoffs also leave ToolMessages ("Successfully
            # transferred...") — only relay when OUR tool actually answered.
            key = self.role.split(":", 1)[1]
            tool_name = self.tool_map.get(key, f"ask_{key}")
            last = messages[-1] if messages else None
            if isinstance(last, ToolMessage) and getattr(last, "name", "") == tool_name:
                return AIMessage(content=str(last.content)[:600])
            return AIMessage(
                content="",
                tool_calls=[{"name": tool_name, "args": {"question": question}, "id": call_id}],
            )

        if self.role.startswith("swarm:"):
            my_key = self.role.split(":", 1)[1]
            target = plan_agents(question)[0]
            if target == my_key:
                answer = _mock_reply(ROSTER[my_key].system_prompt, question)
                return AIMessage(content=answer)
            return AIMessage(
                content="",
                tool_calls=[{"name": f"transfer_to_{target}", "args": {}, "id": call_id}],
            )

        if self.role == "supervisor":
            plan = plan_agents(question)
            called = _called_agents(messages)
            if self.tool_map:
                # Compose mode: wire tools are called directly by name.
                called |= {
                    k
                    for k, tool in self.tool_map.items()
                    if any(isinstance(m, ToolMessage) and getattr(m, "name", "") == tool for m in messages)
                }
            remaining = [k for k in plan if k not in called]
            if remaining:
                tool_name = self.tool_map.get(remaining[0], f"transfer_to_{remaining[0]}")
                args = {"question": question} if self.tool_map else {}
                return AIMessage(
                    content="",
                    tool_calls=[{"name": tool_name, "args": args, "id": call_id}],
                )
            # Worker replies arrive as plain AIMessages (their internal tool
            # loops live inside the worker subgraph), handoffs as ToolMessages.
            results = _tool_results(messages) + [
                str(m.content)
                for m in messages
                if isinstance(m, AIMessage) and str(m.content).strip() and not (m.tool_calls or [])
            ]
            digest = "RESULTS[\n" + "\n".join(f"{r}" for r in results) + "\n]"
            synthesis = _mock_reply(SUPERVISOR.system_prompt, f"request {question} {digest}")
            return AIMessage(content=synthesis)

        return AIMessage(content=f"[fake:{self.role}] no rule matched")


def _mock_reply(system_prompt: str, question: str) -> str:
    # MockBrain is async-only; run it through a tiny sync bridge.
    import asyncio

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop is None:
        return asyncio.run(_mock.chat(system_prompt, [_mk_turn(question)]))
    # Already inside a loop (langgraph nodes are sync-in-async): use a thread.
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(
            asyncio.run, _mock.chat(system_prompt, [_mk_turn(question)])
        ).result()


def _mk_turn(question: str):
    from agent_protocols.brain.base import Turn

    return Turn(role="user", text=question)


def make_model(brain_mode: str, role: str, base_url: str):
    """Return a LangChain model for the given role.

    brain_mode 'openai:<model>' → ChatOpenAI against base_url; anything else → fake.
    """
    if brain_mode.startswith("openai:"):
        from langchain_openai import ChatOpenAI

        model = brain_mode.split(":", 1)[1]
        return ChatOpenAI(
            model=model,
            base_url=base_url,
            api_key="not-needed",
            temperature=0.2,
            max_tokens=512,
        )
    return FakeAgentChatModel(role=role)
