"""Force the mock brain for the whole test session (hermetic, offline)."""

import os

os.environ["AGENT_PROT_BRAIN"] = "mock"

import pytest

from agent_protocols.brain.mock_brain import MockBrain
from agent_protocols.demos.base import DemoContext


@pytest.fixture
def mock_brain() -> MockBrain:
    return MockBrain()


@pytest.fixture
def demo_ctx(mock_brain) -> DemoContext:
    return DemoContext(brain=mock_brain, brain_mode="mock")
