"""Serve one roster agent over A2A: `python -m agent_protocols.a2a_stack.serve <key>`.

Builds the Agent Card, wires the executor, mounts the well-known card route and
the JSON-RPC route, and serves with uvicorn.
"""

from __future__ import annotations

import argparse
import asyncio

import httpx
import uvicorn
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import (
    BasePushNotificationSender,
    InMemoryPushNotificationConfigStore,
    InMemoryTaskStore,
)
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from starlette.applications import Starlette

from agent_protocols import config
from agent_protocols.agents import ROSTER, SUPERVISOR, AgentSpec
from agent_protocols.brain import BrainFactory
from agent_protocols.a2a_stack.executor import BrainExecutor, SupervisorExecutor


def build_card(spec: AgentSpec, base_url: str) -> AgentCard:
    skill = AgentSkill(
        id=spec.skill_name,
        name=spec.skill_name,
        description=spec.skill_description,
        tags=list(spec.skill_tags),
        examples=list(spec.skill_examples),
        input_modes=["text/plain"],
        output_modes=["text/plain"],
    )
    return AgentCard(
        name=spec.name,
        description=spec.tagline,
        version="1.0.0",
        capabilities=AgentCapabilities(streaming=True, push_notifications=True),
        supported_interfaces=[
            AgentInterface(
                url=base_url,
                protocol_binding="JSONRPC",
                protocol_version="1.0",
            )
        ],
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[skill],
    )


_WORK_SECONDS = {"analyst": 8.0}


def build_app(spec: AgentSpec, brain, worker_urls: dict[str, str] | None = None) -> Starlette:
    base_url = f"http://{config.host()}:{spec.port}"
    card = build_card(spec, base_url)
    executor = (
        SupervisorExecutor(brain, worker_urls or {})
        if spec.key == "supervisor"
        else BrainExecutor(spec, brain, work_seconds=_WORK_SECONDS.get(spec.key, 0.0))
    )
    # Push-notification wiring: store for client-supplied webhook configs +
    # sender that POSTs completed/terminal tasks to that webhook.
    push_store = InMemoryPushNotificationConfigStore()
    push_sender = BasePushNotificationSender(
        httpx_client=httpx.AsyncClient(timeout=30.0), config_store=push_store
    )
    handler = DefaultRequestHandler(
        agent_executor=executor,
        task_store=InMemoryTaskStore(),
        agent_card=card,
        push_config_store=push_store,
        push_sender=push_sender,
    )
    routes = list(create_agent_card_routes(card))
    routes.extend(create_jsonrpc_routes(handler, "/"))
    return Starlette(routes=routes)


async def _build(key: str) -> tuple[Starlette, str]:
    spec = ROSTER.get(key) or (SUPERVISOR if key == "supervisor" else None)
    if spec is None:
        raise SystemExit(f"unknown agent key {key!r}; expected one of {list(ROSTER)} + supervisor")
    brain, mode = await BrainFactory.create()
    worker_urls = (
        {k: f"http://{config.host()}:{s.port}" for k, s in ROSTER.items()}
        if key == "supervisor"
        else None
    )
    return build_app(spec, brain, worker_urls), mode


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve one roster agent over A2A")
    parser.add_argument("key", help="agent key: research|math|writer|pro|con|supervisor")
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    spec = ROSTER.get(args.key) or (SUPERVISOR if args.key == "supervisor" else None)
    port = args.port or (spec.port if spec else 0)
    app, mode = asyncio.run(_build(args.key))
    print(f"[a2a-serve] {spec.name if spec else key} on :{port} (brain={mode})")
    uvicorn.run(app, host=config.host(), port=port, log_level="warning")


if __name__ == "__main__":
    main()
