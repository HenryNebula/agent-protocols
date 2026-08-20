"""A2A integration: spawn a real server, resolve the card, exchange messages."""

import pytest

from agent_protocols.a2a_stack.client_helper import resolve_card, send_text
from agent_protocols.a2a_stack.servers import a2a_server_spec
from agent_protocols.infra.proc import manager


@pytest.fixture
async def math_server():
    await manager.up([a2a_server_spec("math")])
    yield
    manager.down_all()


async def test_card_discovery(math_server):
    card = await resolve_card("http://127.0.0.1:9102")
    assert card.name == "Mathematician"
    assert any(s.name == "arithmetic" for s in card.skills)


async def test_send_and_reply(math_server):
    reply, ctx, report = await send_text("http://127.0.0.1:9102", "What is 17*23+5?")
    assert reply == "17*23+5 = 396"
    assert ctx  # context id allocated
    assert 3 in report.statuses  # TASK_STATE_COMPLETED


async def test_context_continuation(math_server):
    _r1, ctx, _rep = await send_text("http://127.0.0.1:9102", "What is 2+2?")
    reply, ctx2, _rep2 = await send_text("http://127.0.0.1:9102", "and 3*3?", context_id=ctx)
    assert reply == "3*3 = 9"
    assert ctx2 == ctx
