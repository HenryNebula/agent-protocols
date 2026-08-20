"""Run every demo in order and print a summary table."""

from __future__ import annotations

import time

from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.demos.registry import DEMOS, load
from agent_protocols.infra import console


async def run_all(ctx: DemoContext) -> int:
    results: list[DemoResult] = []
    started = time.perf_counter()

    for name in DEMOS:
        module = load(name)
        console.banner(name, {"brain": ctx.brain_mode, "stack": name.split("-")[0], "i": f"{len(results)+1}/{len(DEMOS)}"})
        t0 = time.perf_counter()
        try:
            result = await module.run(ctx)
        except Exception as exc:
            console.say("ERROR", f"{type(exc).__name__}: {exc}", color="red")
            result = DemoResult(name=name, ok=False, notes=[f"crashed: {type(exc).__name__}"])
            result.duration_s = time.perf_counter() - t0
        result.duration_s = result.duration_s or (time.perf_counter() - t0)
        results.append(result)
        for note in result.notes:
            console.note(note)
        console.proof(module.PROOF)

    console.banner("SUMMARY", {"brain": ctx.brain_mode, "total": f"{time.perf_counter()-started:.0f}s"})
    width = max(len(r.name) for r in results) + 2
    failures = 0
    for r in results:
        mark = "✔" if r.ok else "✘"
        failures += 0 if r.ok else 1
        print(f"  {mark} {r.name:<{width}} {r.duration_s:6.1f}s   {r.events[0] if r.events else ''}")
    print()
    console.metric("demos", f"{len(results) - failures}/{len(results)} ok")
    return 1 if failures else 0
