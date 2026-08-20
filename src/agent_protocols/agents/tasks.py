"""Demo input corpus: identical questions for every stack so transcripts compare cleanly."""

ROUTING_QUERIES: list[tuple[str, str]] = [
    ("What is 17*23+5?", "math"),
    ("Which layer does A2A operate at — tool extension or agent federation?", "research"),
    ("Write a paragraph explaining MCP sampling.", "writer"),
]

COMPOUND_QUERY = "Compute 12*12, then write one sentence about why the result is famous."

# Names the workers explicitly so even a small model delegates rather than
# answering from its own knowledge (the compose demo needs real wire hops).
COMPOSE_QUERY = (
    "Compute 12*12 first. Then ask the Protocol Researcher what the A2A protocol is. "
    "Finally, ask the Technical Writer to write one sentence that combines the number "
    "and the A2A definition."
)

DEBATE_MOTION = "Agent protocols are over-engineered for most teams."
DEBATE_ROUNDS = 3

STREAMING_PROMPT = "Write a 200-word history of how AI agents learned to talk to each other."
