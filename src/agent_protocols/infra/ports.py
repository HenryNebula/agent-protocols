"""Port registry and URL helpers."""

from __future__ import annotations

from agent_protocols import config
from agent_protocols.agents.roster import ROSTER, SUPERVISOR

PORTS: dict[str, int] = {key: spec.port for key, spec in ROSTER.items()}
PORTS["supervisor"] = SUPERVISOR.port
PORTS["mcp_workers"] = config.MCP_WORKERS_PORT
PORTS["mcp_edge"] = config.MCP_EDGE_PORT


def a2a_base_url(key_or_port: str | int) -> str:
    port = key_or_port if isinstance(key_or_port, int) else PORTS[key_or_port]
    return f"http://{config.host()}:{port}"


def mcp_url(key_or_port: str | int = "mcp_workers") -> str:
    port = key_or_port if isinstance(key_or_port, int) else PORTS[key_or_port]
    return f"http://{config.host()}:{port}/mcp"
