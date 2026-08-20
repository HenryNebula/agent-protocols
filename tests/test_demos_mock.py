"""Every registered demo runs green with the mock brain (full integration)."""

import pytest

from agent_protocols.demos.base import DemoContext
from agent_protocols.demos.registry import DEMOS, load
from agent_protocols.infra.proc import manager


@pytest.mark.parametrize("name", list(DEMOS))
async def test_demo(name, demo_ctx: DemoContext):
    module = load(name)
    result = await module.run(demo_ctx)
    assert result.ok, f"{name} failed: events={result.events} notes={result.notes}"
    assert result.events


async def test_teardown_clean(demo_ctx):
    """After all demos, the manager holds no child processes."""
    from agent_protocols.a2a_stack import demo_routing

    await demo_routing.run(demo_ctx)
    manager.down_all()
    assert manager._procs == {}
