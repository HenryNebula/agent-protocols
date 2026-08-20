"""ServerManager: spawn demo servers as subprocesses, probe them, tear them down.

Servers are started with `python -m <module>` in a new process group so a whole
subtree can be killed reliably. A probe is a semantic health check (resolve the
Agent Card and verify the name, list MCP tools and verify the marker) — not a
bare TCP connect — so a foreign process squatting on our port fails loudly.
"""

from __future__ import annotations

import asyncio
import atexit
import os
import signal
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from agent_protocols.infra import console

Probe = Callable[[], Awaitable[bool]]


@dataclass
class ServerSpec:
    name: str
    module: str
    port: int
    probe: Probe
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)


class ServerManager:
    def __init__(self) -> None:
        self._procs: dict[str, subprocess.Popen] = {}
        self._atexit_registered = False
        self.keep_servers = False

    async def up(self, specs: list[ServerSpec]) -> None:
        for spec in specs:
            if await _retry_probe(spec.probe, attempts=1):
                console.note(f"{spec.name} on :{spec.port} already healthy — reusing")
                continue
            self._spawn(spec)
            ok = await _retry_probe(spec.probe, attempts=40, delay=0.5)
            if not ok:
                self.down_one(spec.name)
                raise RuntimeError(
                    f"{spec.name} on :{spec.port} did not become healthy in 20s "
                    f"(module={spec.module})"
                )
            console.note(f"{spec.name} up on :{spec.port} (pid {self._procs[spec.name].pid})")
        if not self._atexit_registered:
            atexit.register(self.down_all)
            self._atexit_registered = True

    def _spawn(self, spec: ServerSpec) -> None:
        self.down_one(spec.name)
        env = {**os.environ, **spec.env}
        proc = subprocess.Popen(
            [sys.executable, "-m", spec.module, *spec.args],
            env=env,
            start_new_session=True,  # own process group → killpg kills uvicorn too
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self._procs[spec.name] = proc

    def down_one(self, name: str) -> None:
        proc = self._procs.pop(name, None)
        if proc and proc.poll() is None:
            _kill_group(proc)

    def down_all(self) -> None:
        if self.keep_servers:
            names = ", ".join(sorted(self._procs)) or "none"
            console.note(f"--keep-servers set; leaving servers running: {names}")
            return
        for name in list(self._procs):
            self.down_one(name)


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


async def _retry_probe(probe: Probe, attempts: int, delay: float = 0.5) -> bool:
    for i in range(attempts):
        try:
            if await probe():
                return True
        except Exception:
            pass
        if i < attempts - 1:
            await asyncio.sleep(delay)
    return False


manager = ServerManager()
