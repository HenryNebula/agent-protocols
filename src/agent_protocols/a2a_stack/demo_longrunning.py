"""Demo — a2a-longrunning: three ways to wait for an 8-second agent.

A2A treats long-running work as a first-class TASK, and gives the caller three
standard completion styles:
  Act 1 — subscribe: stream status updates while the work runs
  Act 2 — poll:      fire the message with return_immediately, then tasks/get
  Act 3 — push:      hand the server a webhook; it POSTs the finished task

Contrast (see mcp-longrunning): in current MCP a long tool call is a blocked
HTTP request — the 2025-11-25 spec had tasks/get and tasks/cancel; the
2026-07-28 spec removed them.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time

import uvicorn
from a2a.types import (
    GetTaskRequest,
    Role,
    SendMessageConfiguration,
    SendMessageRequest,
    TaskPushNotificationConfig,
    TaskState,
)
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from agent_protocols.agents import ROSTER
from agent_protocols.a2a_stack import client_helper
from agent_protocols.a2a_stack.client_helper import make_client, resolve_card
from agent_protocols.a2a_stack.servers import a2a_server_spec
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.proc import manager

PROOF = (
    "Long-running work is a first-class protocol concept in A2A: the task has a "
    "lifecycle the caller can subscribe to (SSE status updates), poll (tasks/get "
    "against a task id), or be pushed about (server→client webhook on completion). "
    "None of these are server-private conventions — they are the same for every "
    "A2A agent. MCP's 2025-11-25 interim spec grew exactly this (tasks/get, "
    "tasks/cancel, poll_interval) and the 2026-07-28 spec removed it."
)

QUESTION = "Analyse how A2A handles long-running tasks."
WEBHOOK_PORT = 9199


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    analyst = ROSTER["analyst"]
    await manager.up([a2a_server_spec("analyst")])

    # ---- Act 1: subscribe (streaming status updates) ----
    console.section("Act 1 — subscribe: watch the task work via SSE")
    t0 = time.perf_counter()
    statuses_seen: list[str] = []

    def on_chunk(chunk, report):
        label = _label_chunk(chunk)
        if label == "status_update":
            text = _status_text(chunk)
            statuses_seen.append(text)
            console.wire("<-", f"SSE status_update: {text}")
        else:
            console.wire("<-", f"SSE {label}")

    reply, _ctx_id, report = await client_helper.send_text(
        analyst.url, QUESTION, streaming=True, on_chunk=on_chunk
    )
    console.metric("wall time", f"{time.perf_counter() - t0:.1f}s")
    console.metric("progress updates received", str(len(statuses_seen)))
    console.metric("final task states", str(report.statuses))
    console.say(analyst.name, reply[:220] + ("…" if len(reply) > 220 else ""), color="green", indent=2)
    events.append(f"subscribe_updates={len(statuses_seen)}")

    # ---- Act 2: poll (return_immediately + tasks/get) ----
    console.section("Act 2 — poll: return_immediately, then tasks/get")
    card = await resolve_card(analyst.url)
    client = await make_client(card, streaming=False)
    t0 = time.perf_counter()
    request = SendMessageRequest(
        message=client_helper.new_text_message(text=QUESTION, role=Role.ROLE_USER),
        configuration=SendMessageConfiguration(return_immediately=True),
    )
    task_id = None
    async for chunk in client.send_message(request):
        if _has(chunk, "task"):
            task_id = chunk.task.id
            console.wire("<-", f"immediate return: task {task_id[:8]} state={chunk.task.status.state}")
    if task_id is None:
        await client.close()
        raise RuntimeError("no task id returned with return_immediately=True")
    states_seen: list[int] = []
    while True:
        await asyncio.sleep(1.0)
        task = await client.get_task(GetTaskRequest(id=task_id))
        state = task.status.state if task.status else None
        if state is not None and (not states_seen or states_seen[-1] != state):
            states_seen.append(state)
            console.wire("<-", f"tasks/get: state={_state_name(state)} ({time.perf_counter()-t0:.1f}s)")
        if state == TaskState.TASK_STATE_COMPLETED or state == TaskState.TASK_STATE_FAILED:
            break
    artifacts = "\n".join(
        client_helper.get_artifact_text(a) for a in (task.artifacts or [])
    )
    console.metric("states observed by polling", " → ".join(_state_name(s) for s in states_seen))
    console.say(analyst.name, "(polled artifact) " + artifacts[:200] + "…", color="green", indent=2)
    events.append("poll_states=" + ",".join(_state_name(s) for s in states_seen))
    await client.close()

    # ---- Act 3: push notification (server calls OUR webhook) ----
    console.section("Act 3 — push: give the server a webhook; it calls back")
    received: list[dict] = []

    async def webhook(request: Request) -> JSONResponse:
        received.append(json.loads(await request.body()))
        return JSONResponse({"ok": True})

    hook_app = Starlette(routes=[Route("/webhook", webhook, methods=["POST"])])
    hook_server = uvicorn.Server(
        uvicorn.Config(hook_app, host="127.0.0.1", port=WEBHOOK_PORT, log_level="error")
    )
    threading.Thread(target=hook_server.run, daemon=True).start()
    await asyncio.sleep(1.0)  # let the listener bind

    config = SendMessageConfiguration(
        return_immediately=True,
        task_push_notification_config=TaskPushNotificationConfig(
            url=f"http://127.0.0.1:{WEBHOOK_PORT}/webhook",
            token="demo-token",
        ),
    )
    t0 = time.perf_counter()
    await client_helper.send_text(analyst.url, QUESTION, configuration=config)
    # The server pushes on lifecycle events — collect until the terminal one.
    # Payloads are event-shaped: {"statusUpdate": {"status": {"state": ...}}}
    # (proto JSON may name or number the enum).
    def _payload_state(payload: dict):
        if "task" in payload:
            return payload["task"].get("status", {}).get("state")
        update = payload.get("statusUpdate") or payload.get("status_update") or {}
        return (update.get("status") or {}).get("state")

    def _is_terminal(payload: dict) -> bool:
        s = str(_payload_state(payload)).upper()
        return "COMPLETED" in s or s == "3"

    deadline = time.perf_counter() + 75  # generous: staged work + local-model generation
    terminal = None
    while time.perf_counter() < deadline:
        terminal = next((p for p in received if _is_terminal(p)), None)
        if terminal is not None:
            break
        await asyncio.sleep(0.5)
    if terminal is not None:
        console.wire(
            "<-",
            f"WEBHOOK received terminal POST (after {time.perf_counter()-t0:.1f}s)",
            f"{len(received)} pushes total",
        )
        console.say("push payload", json.dumps(terminal)[:260] + "…", color="green", indent=2)
        events.append(f"push_delivered=true ({len(received)} pushes)")
    elif received:
        console.note(f"{len(received)} pushes arrived but none terminal within window")
        events.append("push_delivered=partial")
    else:
        console.note("no webhook delivery observed within 75s — reported honestly")
        events.append("push_delivered=false")
    hook_server.should_exit = True

    subscribe_ok = "subscribe_updates=" in events[0] and int(events[0].split("=")[1]) >= 3
    poll_ok = "poll_states=" in events[1] and "completed" in events[1]
    push_ok = any(e.startswith("push_delivered=true") for e in events)
    ok = subscribe_ok and poll_ok and push_ok
    return DemoResult(
        name="a2a-longrunning",
        ok=ok,
        events=events,
        notes=["same task object, three standard completion styles — none server-specific"],
        duration_s=time.perf_counter() - start,
    )


def _has(chunk, field: str) -> bool:
    try:
        return chunk.HasField(field)
    except ValueError:
        return False


def _label_chunk(chunk) -> str:
    for name in ("task", "message", "status_update", "artifact_update"):
        if _has(chunk, name):
            return name
    return "unknown"


def _status_text(chunk) -> str:
    status = getattr(chunk.status_update, "status", None)
    if status is None:
        return "?"
    msg = getattr(status, "message", None)
    if msg is not None:
        from a2a.helpers import get_message_text

        return get_message_text(msg) or _state_name(status.state)
    return _state_name(status.state)


def _state_name(state) -> str:
    names = {
        1: "submitted",
        2: "working",
        3: "completed",
        4: "failed",
        5: "canceled",
        6: "input-required",
    }
    return names.get(int(state), str(state))
