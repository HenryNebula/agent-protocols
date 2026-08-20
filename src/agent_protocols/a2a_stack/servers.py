"""ServerSpec builders + identity-checking probes for A2A servers."""

from __future__ import annotations

from agent_protocols.agents import ROSTER, SUPERVISOR
from agent_protocols.infra.proc import ServerSpec

_WORKER_KEYS = ["research", "math", "writer"]


def a2a_server_spec(key: str) -> ServerSpec:
    spec = ROSTER.get(key) or SUPERVISOR
    expected_name = spec.name

    async def probe() -> bool:
        from agent_protocols.a2a_stack.client_helper import resolve_card

        card = await resolve_card(f"http://127.0.0.1:{spec.port}")
        return card.name == expected_name

    return ServerSpec(
        name=f"a2a-{key}",
        module="agent_protocols.a2a_stack.serve",
        port=spec.port,
        args=[key],
        probe=probe,
    )
