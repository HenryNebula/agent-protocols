"""A2A executors: turn an AgentSpec + Brain into a spec-1.0 A2A server executor.

BrainExecutor is the worker: it keeps per-context conversation history (the
multi-turn feature demos rely on this) and publishes the standard task
lifecycle: task → working → artifact (chunked) → completed.

SupervisorExecutor is the nested-agent showcase: a server-side agent that is
itself an A2A *client* of the worker agents.
"""

from __future__ import annotations

import asyncio

from a2a.helpers import (
    get_message_text,
    new_task_from_user_message,
    new_text_message,
    new_text_part,
)
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import TaskState

from agent_protocols.agents import ROSTER, SUPERVISOR, AgentSpec
from agent_protocols.agents.planner import plan_agents
from agent_protocols.brain import Brain
from agent_protocols.brain.base import Turn
from agent_protocols.infra import console

_CHUNK_DELAY_S = 0.08
_STREAM_CHUNKS = 6


class BrainExecutor(AgentExecutor):
    """Serves one worker agent (research / math / writer / pro / con / analyst).

    With work_seconds > 0 it models a LONG-RUNNING task: periodic WORKING
    status updates while "thinking", then the artifact and completion. This is
    the lifecycle long-running A2A demos subscribe to, poll, or get pushed.
    """

    def __init__(self, spec: AgentSpec, brain: Brain, work_seconds: float = 0.0) -> None:
        self._spec = spec
        self._brain = brain
        self._work_seconds = work_seconds
        self._history: dict[str, list[Turn]] = {}

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task
        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.context_id)
        await updater.start_work()

        query = get_message_text(context.message) or "(no text input)"
        turns = self._history.setdefault(context.context_id or task.context_id, [])
        turns.append(Turn(role="user", text=query))

        if self._work_seconds > 0:
            # Long-running phase: emit progress while the brain works.
            steps = 4
            for i in range(steps):
                pct = int(100 * (i + 1) / steps)
                await updater.update_status(
                    TaskState.TASK_STATE_WORKING,
                    message=new_text_message(
                        text=f"analysing… {pct}% (step {i + 1}/{steps})",
                        task_id=task.id,
                        context_id=task.context_id,
                    ),
                )
                await asyncio.sleep(self._work_seconds / steps)

        try:
            reply = await self._brain.chat(self._spec.system_prompt, list(turns))
        except Exception as exc:  # brain down → fail the task explicitly
            await updater.failed()
            raise RuntimeError(f"brain error in {self._spec.key}: {exc}") from exc
        turns.append(Turn(role="assistant", text=reply))

        # Publish the artifact in chunks so streaming clients see incremental
        # artifact updates (mock brains complete first; real token streaming
        # would use stream=True — noted in the demo). A stable artifact_id is
        # required: each add_artifact must append to the SAME artifact.
        pieces = _split(reply, _STREAM_CHUNKS)
        artifact_id = f"{task.id}-reply"
        for i, piece in enumerate(pieces):
            await updater.add_artifact(
                parts=[new_text_part(text=piece, media_type="text/plain")],
                artifact_id=artifact_id,
                name="reply",
                append=i > 0,
                last_chunk=i == len(pieces) - 1,
            )
            if i < len(pieces) - 1:
                await asyncio.sleep(_CHUNK_DELAY_S)
        await updater.complete()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("Cancel is not supported by this demo agent.")


class SupervisorExecutor(AgentExecutor):
    """The dispatch supervisor: plans, then calls workers over A2A itself."""

    def __init__(self, brain: Brain, worker_urls: dict[str, str]) -> None:
        self._brain = brain
        self._worker_urls = worker_urls  # key -> base url, e.g. {"math": "http://127.0.0.1:9102"}
        self._history: dict[str, list[Turn]] = {}

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        # Imported here to avoid a circular import with client_helper.
        from agent_protocols.a2a_stack.client_helper import send_text

        task = context.current_task
        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)
        await updater.start_work()

        query = get_message_text(context.message) or "(no text input)"
        plan = plan_agents(query)
        console.wire("->", "supervisor.plan", f"{query[:60]} → {plan}", indent=4)

        results: list[str] = []
        for key in plan:
            base = self._worker_urls[key]
            console.wire("->", f"A2A send → {ROSTER[key].name}", query[:70], indent=6)
            reply, _ctx, _events = await send_text(base, query)
            console.wire("<-", f"A2A reply ← {ROSTER[key].name}", reply[:70], indent=6)
            results.append(f"{ROSTER[key].name}: {reply}")

        turns = self._history.setdefault(context.context_id or task.context_id, [])
        turns.append(Turn(role="user", text=query))
        synthesis_prompt = (
            f"Original request: {query}\n\nRESULTS[\n" + "\n".join(results) + "\n]"
        )
        synthesis = await self._brain.chat(
            SUPERVISOR.system_prompt,
            list(turns) + [Turn(role="user", text=synthesis_prompt)],
        )
        turns.append(Turn(role="assistant", text=synthesis))

        await updater.add_artifact(
            parts=[new_text_part(text=synthesis, media_type="text/plain")], name="reply"
        )
        await updater.complete()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("Cancel is not supported by this demo agent.")


def _split(text: str, pieces: int) -> list[str]:
    words = text.split()
    if len(words) <= pieces:
        return [text] if text else [" "]
    size = max(1, len(words) // pieces)
    chunks = [" ".join(words[i : i + size]) for i in range(0, len(words), size)]
    return chunks or [text]
