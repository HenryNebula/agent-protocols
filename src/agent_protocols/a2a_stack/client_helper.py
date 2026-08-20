"""Shared A2A client plumbing: card resolution + message send/collect."""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx
from a2a.client import A2ACardResolver, Client, ClientConfig, create_client
from a2a.helpers import get_artifact_text, get_message_text, new_text_message
from a2a.types import AgentCard, Role, SendMessageRequest, StreamResponse


@dataclass
class SendReport:
    text: str = ""
    context_id: str | None = None
    task_id: str | None = None
    statuses: list[str] = field(default_factory=list)
    artifact_chunks: int = 0
    round_trips: int = 0


async def resolve_card(base_url: str, timeout: float = 5.0) -> AgentCard:
    async with httpx.AsyncClient(timeout=timeout) as httpx_client:
        resolver = A2ACardResolver(httpx_client=httpx_client, base_url=base_url)
        return await resolver.get_agent_card()


async def make_client(card: AgentCard, streaming: bool = False) -> Client:
    # Local models can be slow; the SDK default timeout is too tight for them.
    http = httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=10.0))
    return await create_client(
        agent=card,
        client_config=ClientConfig(streaming=streaming, httpx_client=http),
    )


async def send_text(
    base_url: str,
    text: str,
    context_id: str | None = None,
    streaming: bool = False,
    on_chunk=None,
    configuration=None,
) -> tuple[str, str | None, SendReport]:
    """Send one message; return (reply_text, context_id, report).

    Works for both streaming and non-streaming configs: the SDK surfaces
    everything as StreamResponse chunks either way. `configuration` is an
    optional a2a.types.SendMessageConfiguration (e.g. return_immediately +
    push notification config for long-running tasks).
    """
    card = await resolve_card(base_url)
    client = await make_client(card, streaming=streaming)
    report = SendReport()
    collected: list[str] = []
    try:
        message = new_text_message(text=text, role=Role.ROLE_USER, context_id=context_id)
        request = SendMessageRequest(message=message, configuration=configuration)
        async for chunk in client.send_message(request):
            report.round_trips += 1
            _consume(chunk, collected, report)
            if on_chunk is not None:
                on_chunk(chunk, report)
    finally:
        await client.close()
    return "\n".join(p for p in collected if p).strip(), report.context_id, report


def _consume(chunk: StreamResponse, collected: list[str], report: SendReport) -> None:
    for field_name in ("task", "message", "status_update", "artifact_update"):
        try:
            present = chunk.HasField(field_name)
        except ValueError:
            present = False
        if not present:
            continue
        part = getattr(chunk, field_name)
        if field_name == "task":
            report.task_id = part.id
            report.context_id = report.context_id or part.context_id
            if part.status and part.status.state is not None:
                report.statuses.append(part.status.state)
            for artifact in part.artifacts:
                collected.append(get_artifact_text(artifact))
                report.artifact_chunks += 1
        elif field_name == "message":
            text = get_message_text(part)
            if text:
                collected.append(text)
            report.context_id = report.context_id or (part.context_id or None)
            report.task_id = report.task_id or (part.task_id or None)
        elif field_name == "status_update":
            if part.status and part.status.state is not None:
                report.statuses.append(part.status.state)
            report.task_id = report.task_id or part.task_id
            report.context_id = report.context_id or part.context_id
        elif field_name == "artifact_update":
            artifact = getattr(part, "artifact", None)
            if artifact is not None:
                collected.append(get_artifact_text(artifact))
                report.artifact_chunks += 1
