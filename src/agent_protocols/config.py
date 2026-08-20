"""Central configuration: environment variables and port assignments.

Env vars (all optional):
    AGENT_PROT_BRAIN     auto | openai | mock   (default: auto)
    AGENT_PROT_BASE_URL  OpenAI-compatible endpoint (default: http://localhost:8000/v1)
    AGENT_PROT_MODEL     model id override; empty = auto-discover via GET /v1/models
"""

from __future__ import annotations

import os

# --- Ports this project owns (never bind 8000 — that is the user's model server). ---
A2A_PORTS = {"research": 9101, "math": 9102, "writer": 9103, "pro": 9104, "con": 9105}
A2A_SUPERVISOR_PORT = 9110
MCP_WORKERS_PORT = 9201
MCP_EDGE_PORT = 9202


def brain_mode() -> str:
    mode = os.environ.get("AGENT_PROT_BRAIN", "auto").strip().lower()
    if mode not in ("auto", "openai", "mock"):
        raise ValueError(f"AGENT_PROT_BRAIN must be auto|openai|mock, got {mode!r}")
    return mode


def base_url() -> str:
    return os.environ.get("AGENT_PROT_BASE_URL", "http://localhost:8000/v1").rstrip("/")


def model_override() -> str | None:
    value = os.environ.get("AGENT_PROT_MODEL", "").strip()
    return value or None


def host() -> str:
    return "127.0.0.1"
