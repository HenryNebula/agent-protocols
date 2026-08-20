"""CLI entry point: `agent-protocols-demo <name> [options]`."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from agent_protocols import config
from agent_protocols.brain import BrainFactory
from agent_protocols.demos.base import DemoContext
from agent_protocols.demos.registry import DEMOS, load
from agent_protocols.infra import console
from agent_protocols.infra.proc import manager


async def run_one(name: str, ctx: DemoContext) -> int:
    module = load(name)
    console.banner(name, {"brain": ctx.brain_mode, "stack": name.split("-")[0]})
    try:
        result = await module.run(ctx)
    except Exception as exc:
        console.say("ERROR", f"{type(exc).__name__}: {exc}", color="red")
        console.proof(module.PROOF)
        return 1
    console.metric("result", "OK" if result.ok else "INCOMPLETE")
    for note in result.notes:
        console.note(note)
    console.proof(module.PROOF)
    return 0 if result.ok else 1


async def run_all(ctx: DemoContext) -> int:
    from agent_protocols.demos.run_all import run_all as _run_all

    return await _run_all(ctx)


async def _main_async(args) -> int:
    brain, mode = await BrainFactory.create()
    ctx = DemoContext(brain=brain, brain_mode=mode, keep_servers=args.keep_servers)
    manager.keep_servers = args.keep_servers
    if args.name == "run-all":
        return await run_all(ctx)
    return await run_one(args.name, ctx)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="agent-protocols-demo",
        description="A2A vs MCP vs LangGraph agent-to-agent pattern demos",
    )
    parser.add_argument("name", choices=[*DEMOS, "run-all"], nargs="?", help="demo to run")
    parser.add_argument("--brain", choices=["auto", "openai", "mock"], default=None)
    parser.add_argument("--keep-servers", action="store_true", help="leave spawned servers running")
    parser.add_argument("--list", action="store_true", help="list demos and exit")
    args = parser.parse_args()

    if args.list:
        for name in DEMOS:
            print(name)
        print("run-all")
        return

    if not args.name:
        parser.error("a demo name (or run-all) is required unless --list is given")

    if args.brain:
        os.environ["AGENT_PROT_BRAIN"] = args.brain

    try:
        code = asyncio.run(_main_async(args))
    except KeyboardInterrupt:
        code = 130
    finally:
        manager.down_all()
    sys.exit(code)


if __name__ == "__main__":
    main()
