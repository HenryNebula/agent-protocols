"""Demo 4 — a2a-streaming: SSE chunk delivery with time-to-first-token."""

from __future__ import annotations

import time

from agent_protocols.agents import ROSTER
from agent_protocols.agents.tasks import STREAMING_PROMPT
from agent_protocols.a2a_stack import client_helper
from agent_protocols.a2a_stack.servers import a2a_server_spec
from agent_protocols.demos.base import DemoContext, DemoResult
from agent_protocols.infra import console
from agent_protocols.infra.proc import manager

PROOF = (
    "Streaming is first-class in A2A: the card advertises capabilities.streaming=true and "
    "the client receives an SSE flow of task lifecycle events (submitted → working → "
    "artifact chunks → completed) instead of one blocking response."
)


async def run(ctx: DemoContext) -> DemoResult:
    events: list[str] = []
    start = time.perf_counter()
    writer = ROSTER["writer"]
    await manager.up([a2a_server_spec("writer")])

    console.section("Step 1 — baseline: non-streaming message/send")
    t0 = time.perf_counter()
    reply_plain, _c, report_plain = await client_helper.send_text(writer.url, STREAMING_PROMPT)
    plain_total = time.perf_counter() - t0
    console.metric("events received", str(report_plain.round_trips))
    console.metric("wall time", f"{plain_total:.2f}s")
    events.append(f"non_streaming_events={report_plain.round_trips}")

    console.section("Step 2 — streaming: subscribe to the SSE flow")
    t0 = time.perf_counter()
    ttft = None
    chunk_labels: list[str] = []

    def on_chunk(chunk, report) -> None:
        nonlocal ttft
        if ttft is None:
            ttft = time.perf_counter() - t0
        label = _label_chunk(chunk)
        chunk_labels.append(label)
        console.wire("<-", f"SSE {label}")

    reply_stream, _cid, report_stream = await client_helper.send_text(
        writer.url, STREAMING_PROMPT, streaming=True, on_chunk=on_chunk
    )
    stream_total = time.perf_counter() - t0

    console.section("Step 3 — compare")
    console.metric("time-to-first-event (streaming)", f"{ttft:.2f}s" if ttft else "n/a")
    console.metric("streaming events", f"{len(chunk_labels)} ({', '.join(chunk_labels)})")
    console.metric("streaming wall time", f"{stream_total:.2f}s")
    console.metric("non-streaming wall time", f"{plain_total:.2f}s")
    console.metric("identical final text", str(reply_plain.strip() == reply_stream.strip()))
    console.say(writer.name, reply_stream[:300] + ("…" if len(reply_stream) > 300 else ""), indent=2)

    events.append(f"streaming_events={len(chunk_labels)}")
    events.append(f"statuses={report_stream.statuses}")
    ok = len(chunk_labels) >= 3 and bool(reply_stream.strip())
    return DemoResult(
        name="a2a-streaming",
        ok=ok,
        events=events,
        notes=["artifact text identical across modes" if reply_plain.strip() == reply_stream.strip() else "artifact text differs between modes"],
        duration_s=time.perf_counter() - start,
    )


def _label_chunk(chunk) -> str:
    for name in ("task", "message", "status_update", "artifact_update"):
        try:
            if chunk.HasField(name):
                return name
        except ValueError:
            continue
    return "unknown"
