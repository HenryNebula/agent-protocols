# Agent Protocols Prototype Lab

Runnable prototypes answering one question: **for agent-to-agent communication, which of A2A, MCP, or LangGraph actually works, and why?**

Three coordination patterns — **routing**, **supervisor delegation**, and **debate** — are implemented on all three stacks using the same five worker agents and the same brains, so the differences you see are the *protocols*, not the prompts.

The verdict and evidence live in [REPORT.md](REPORT.md).

## Quickstart

```bash
direnv allow          # picks up UV_CACHE_DIR / UV_PROJECT_ENVIRONMENT from .envrc
uv sync
uv run agent-protocols-demo run-all          # auto: uses local model, falls back to mock
AGENT_PROT_BRAIN=mock uv run agent-protocols-demo run-all   # fully offline, deterministic
```

## Demo catalog

| name | stack | pattern | proves |
|------|-------|---------|--------|
| `a2a-routing` | A2A | routing | Agent Card discovery → peer dispatch |
| `a2a-supervisor` | A2A | supervisor | recursion: an A2A agent is itself an A2A client |
| `a2a-debate` | A2A | debate | multi-turn task lifecycle, context continuation |
| `a2a-streaming` | A2A | streaming | SSE first-class, time-to-first-token |
| `a2a-longrunning` | A2A | long-running | 8s task: subscribe (SSE), poll (tasks/get), push (webhook) |
| `mcp-routing` | MCP | routing | agents degraded to tools; host LLM is the only router |
| `mcp-debate-failure` | MCP | debate | the failure showcase: host ping-pong, opaque RPC, DIY session |
| `mcp-sampling` | MCP | edge case | inverted control: sampling + elicitation |
| `mcp-longrunning` | MCP | long-running | a long tool call = one blocked HTTP request |
| `lg-routing` | LangGraph | routing | swarm handoffs — trivial because in-process |
| `lg-supervisor` | LangGraph | supervisor | supervisor is just a node on shared state |
| `lg-debate` | LangGraph | debate | a debate is a graph cycle, not a conversation |
| `compose` | all | composition | LangGraph orchestrator + A2A workers + MCP tool |

Run one: `uv run agent-protocols-demo a2a-debate`. Flags: `--brain mock|openai|auto`, `--keep-servers`, `--list`.

## Configuration

| env var | default | meaning |
|---------|---------|---------|
| `AGENT_PROT_BRAIN` | `auto` | `auto` probes the model server (2s), falls back to `mock` |
| `AGENT_PROT_BASE_URL` | `http://localhost:8000/v1` | OpenAI-compatible endpoint |
| `AGENT_PROT_MODEL` | *(auto-discovered)* | model id; empty = pick best from `GET /v1/models` |

## Port map (this project owns 9100–9210; never :8000)

| port | what |
|------|------|
| 9101/9102/9103 | A2A servers: research / math / writer |
| 9104/9105 | A2A servers: debater pro / con |
| 9106 | A2A server: deep analyst (deliberately slow — long-running demos) |
| 9110 | A2A server: dispatch supervisor |
| 9199 | webhook receiver for the A2A push-notification demo (in-demo only) |
| 9201 | MCP server: agent-as-tool workers |
| 9202 | MCP server: sampling/elicitation edge cases |

## Tests

```bash
make test    # or: uv run pytest
```
