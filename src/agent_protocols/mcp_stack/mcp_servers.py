"""ServerSpec builders + probes for the MCP servers."""

from __future__ import annotations

from agent_protocols import config
from agent_protocols.infra.proc import ServerSpec


def _mcp_probe(url: str, marker_tool: str, marker_result: str):
    async def probe() -> bool:
        from mcp import Client

        async with Client(url) as client:
            result = await client.call_tool(marker_tool, {})
            return marker_result in str(result)

    return probe


def workers_server_spec() -> ServerSpec:
    return ServerSpec(
        name="mcp-workers",
        module="agent_protocols.mcp_stack.workers_server",
        port=config.MCP_WORKERS_PORT,
        probe=_mcp_probe(
            f"http://{config.host()}:{config.MCP_WORKERS_PORT}/mcp", "lab_ping", "agent-protocols-workers"
        ),
    )


def edge_server_spec() -> ServerSpec:
    return ServerSpec(
        name="mcp-edge",
        module="agent_protocols.mcp_stack.edge_server",
        port=config.MCP_EDGE_PORT,
        probe=_mcp_probe(
            f"http://{config.host()}:{config.MCP_EDGE_PORT}/mcp", "lab_edge_ping", "agent-protocols-edge"
        ),
    )
