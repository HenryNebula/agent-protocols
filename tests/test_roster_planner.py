"""Roster + planner invariants."""

from agent_protocols.agents import ROSTER, SUPERVISOR
from agent_protocols.agents.planner import plan_agents
from agent_protocols.agents.tasks import ROUTING_QUERIES


def test_unique_ports():
    ports = [s.port for s in ROSTER.values()] + [SUPERVISOR.port]
    assert len(ports) == len(set(ports))
    assert 8000 not in ports  # never collide with the model server


def test_prompts_carry_mock_tags():
    for spec in list(ROSTER.values()) + [SUPERVISOR]:
        assert "<<mock:" in spec.system_prompt, spec.key


def test_planner_matches_corpus():
    for question, expected in ROUTING_QUERIES:
        assert plan_agents(question)[0] == expected, question


def test_planner_compound():
    assert plan_agents("Compute 12*12, then write one sentence about it.") == ["math", "writer"]
