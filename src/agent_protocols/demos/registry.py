"""Demo registry: name → module, in the order run-all executes them."""

from __future__ import annotations

from importlib import import_module

DEMOS: dict[str, str] = {
    "a2a-routing": "agent_protocols.a2a_stack.demo_routing",
    "a2a-supervisor": "agent_protocols.a2a_stack.demo_supervisor",
    "a2a-debate": "agent_protocols.a2a_stack.demo_debate",
    "a2a-streaming": "agent_protocols.a2a_stack.demo_streaming",
    "a2a-longrunning": "agent_protocols.a2a_stack.demo_longrunning",
    "mcp-routing": "agent_protocols.mcp_stack.demo_routing",
    "mcp-debate-failure": "agent_protocols.mcp_stack.demo_debate_failure",
    "mcp-sampling": "agent_protocols.mcp_stack.demo_sampling",
    "mcp-longrunning": "agent_protocols.mcp_stack.demo_longrunning",
    "lg-routing": "agent_protocols.lg_stack.demo_routing",
    "lg-supervisor": "agent_protocols.lg_stack.demo_supervisor",
    "lg-debate": "agent_protocols.lg_stack.demo_debate",
    "compose": "agent_protocols.compose.demo_compose",
}


def load(name: str):
    """Return the demo module (must expose PROOF and async run(ctx))."""
    return import_module(DEMOS[name])
