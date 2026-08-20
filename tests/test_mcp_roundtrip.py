"""MCP integration: spawn the workers server, list tools, call them."""

import pytest
from mcp import Client

from agent_protocols.infra.ports import mcp_url
from agent_protocols.infra.proc import manager
from agent_protocols.mcp_stack.mcp_servers import workers_server_spec


@pytest.fixture
async def workers_server():
    await manager.up([workers_server_spec()])
    yield
    manager.down_all()


def _text(result) -> str:
    blocks = getattr(result, "content", None) or []
    return "\n".join(getattr(b, "text", "") for b in blocks if getattr(b, "text", ""))


async def test_tools_catalogued(workers_server):
    async with Client(mcp_url()) as client:
        listing = await client.list_tools()
    names = [t.name for t in listing.tools]
    assert {"lab_ping", "ask_math", "ask_research", "ask_writer", "ask_pro", "ask_con"} <= set(names)


async def test_call_agent_tool(workers_server):
    async with Client(mcp_url()) as client:
        result = await client.call_tool("ask_math", {"question": "What is 17*23+5?"})
    assert "396" in _text(result)


async def test_tools_are_stateless(workers_server):
    """Same debater tool, same args → identical output: no session memory in MCP."""
    async with Client(mcp_url()) as client:
        a = _text(await client.call_tool("ask_pro", {"motion": "M"}))
        b = _text(await client.call_tool("ask_pro", {"motion": "M", "opponent_argument": a}))
    assert a.split("]")[0] == b.split("]")[0]  # both labelled r1 — round only advances if the HOST threads state
