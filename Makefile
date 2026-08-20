.PHONY: setup test mock demo-a2a demo-mcp demo-lg demo-compose all report

setup:
	@echo "1. direnv allow   (once per clone)"
	@echo "2. uv sync"
	@direnv exec . uv sync

test:
	direnv exec . uv run pytest -q

mock:
	direnv exec . env AGENT_PROT_BRAIN=mock uv run agent-protocols-demo run-all

demo-a2a:
	direnv exec . uv run agent-protocols-demo a2a-routing
	direnv exec . uv run agent-protocols-demo a2a-supervisor
	direnv exec . uv run agent-protocols-demo a2a-debate
	direnv exec . uv run agent-protocols-demo a2a-streaming

demo-mcp:
	direnv exec . uv run agent-protocols-demo mcp-routing
	direnv exec . uv run agent-protocols-demo mcp-debate-failure
	direnv exec . uv run agent-protocols-demo mcp-sampling

demo-lg:
	direnv exec . uv run agent-protocols-demo lg-routing
	direnv exec . uv run agent-protocols-demo lg-supervisor
	direnv exec . uv run agent-protocols-demo lg-debate

demo-compose:
	direnv exec . uv run agent-protocols-demo compose

all:
	direnv exec . uv run agent-protocols-demo run-all

report:
	@mkdir -p .transcripts
	direnv exec . uv run agent-protocols-demo run-all 2>&1 | tee .transcripts/run-all.log
