"""MockBrain unit tests: determinism, safety, personas."""

import pytest

from agent_protocols.agents import ROSTER, SUPERVISOR
from agent_protocols.brain.base import Turn, user
from agent_protocols.brain.mock_brain import MockBrain


async def test_arithmetic(mock_brain):
    reply = await mock_brain.chat(ROSTER["math"].system_prompt, [user("What is 17*23+5?")])
    assert reply == "17*23+5 = 396"


async def test_arithmetic_is_deterministic(mock_brain):
    a = await mock_brain.chat(ROSTER["math"].system_prompt, [user("2+2")])
    b = await mock_brain.chat(ROSTER["math"].system_prompt, [user("2+2")])
    assert a == b == "2+2 = 4"


async def test_arithmetic_rejects_garbage(mock_brain):
    # No code execution should happen for non-arithmetic payloads.
    reply = await mock_brain.chat(
        ROSTER["math"].system_prompt, [user("__import__('os').system('true') 1+1")]
    )
    assert "396" not in reply


async def test_research_fact_sheet(mock_brain):
    reply = await mock_brain.chat(ROSTER["research"].system_prompt, [user("What is MCP sampling?")])
    assert "sampling" in reply.lower()


async def test_writer_prose_mentions_number(mock_brain):
    reply = await mock_brain.chat(
        ROSTER["writer"].system_prompt, [user("Compute 12*12, then write one sentence about why the result is famous.")]
    )
    assert "144" in reply


async def test_debate_personas_advance_rounds(mock_brain):
    r1 = await mock_brain.chat(ROSTER["pro"].system_prompt, [user("Motion: X")])
    r2 = await mock_brain.chat(
        ROSTER["pro"].system_prompt,
        [user("Motion: X"), user("Your opponent argued: Y")],
    )
    assert "r1" in r1 and "r2" in r2 and r1 != r2


async def test_supervisor_synthesis(mock_brain):
    reply = await mock_brain.chat(
        SUPERVISOR.system_prompt, [user("req RESULTS[\nMathematician: 2+2 = 4\n]")]
    )
    assert "specialist" in reply and "2+2 = 4" in reply


async def test_judge_persona_via_keyword():
    from agent_protocols.brain.mock_brain import MockBrain

    reply = await MockBrain().chat(
        "You are a debate judge. Weigh both sides.", [user("anything")]
    )
    assert "Verdict" in reply or "mock:judge" in reply
