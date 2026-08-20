"""Brain interface: the pluggable 'mind' behind every agent in every stack."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class Turn:
    """One conversational turn. role is 'user' or 'assistant'."""

    role: str
    text: str


def user(text: str) -> Turn:
    return Turn(role="user", text=text)


def assistant(text: str) -> Turn:
    return Turn(role="assistant", text=text)


class Brain(ABC):
    """A stateless chat primitive: system prompt + turns in, text out.

    All protocol stacks (A2A executors, MCP tools, LangGraph models) call the
    same interface so demo differences come from the protocols, not the brains.
    """

    name: str = "brain"

    @abstractmethod
    async def chat(self, system: str, turns: list[Turn]) -> str:
        """Produce the assistant reply for the given conversation."""
        raise NotImplementedError
