# A2A vs MCP vs LangGraph: Which One Actually Does Agent-to-Agent Communication?

**TL;DR — they are three different layers, not three competitors:**

| | what it actually is | agent↔agent? |
|---|---|---|
| **MCP** | extension layer: connects an agent to **tools and data** | **No.** The host LLM is the only brain; servers are functions that cannot initiate anything. The 2026-07-28 spec even *removed the transport feature* (back-channel) that let servers borrow the client's LLM, and deprecated that capability (sampling, SEP-2577). |
| **A2A** | federation layer: connects **agents to agents** as addressable peers | **Yes — it is the only one of the three designed for this.** Discovery via Agent Cards, task lifecycle, multi-turn contexts, streaming. |
| **LangGraph** | orchestration layer: coordinates agents **inside one process** | **Not a protocol at all.** Supervisor/swarm/debate are graph edges over shared Python state. Superb ergonomics, zero interoperability. |

The direct answer to *"if we want agent-to-agent communication, which one(s) work?"*:

- **Routing across independently deployed agents → A2A works.** The client resolved each agent's card from `/.well-known/agent-card.json` and dispatched peer-to-peer. (MCP "routing" is just the host LLM picking a function from `list_tools` — the "agents" have no identity, state, or initiative.)
- **Supervisor delegation → both work, at different scopes.** A2A: the supervisor is *itself a server-side agent* that is also a client of other agents — recursive, cross-process, cross-vendor. LangGraph: the supervisor is a node in a graph — same pattern, one process, no wire. MCP: only works as "host LLM calls agent-as-tool", one hop, no recursion (a tool can't call tools).
- **Debate (sustained multi-turn exchange) → A2A works, MCP structurally cannot, LangGraph doesn't need a protocol.** On A2A, each debater kept server-side session state keyed by `context_id` across rounds. On MCP, the wire shows either host-driven ping-pong (the *client* mediates every turn and threads the opponent's words through string parameters) or a single opaque `debate()` RPC (the "debate" happens inside one function). On LangGraph, "debate" is a `for`-loop drawn as graph edges.
- **They compose** — and that's the practical architecture: LangGraph orchestrates, A2A federates agents, MCP connects tools. The `compose` demo runs all three in one request.

Everything below is reproducible from this repo: `uv run agent-protocols-demo run-all` (or `make mock` for the offline deterministic run).

---

## 1. What we built

The same worker agents — **Protocol Researcher**, **Mathematician**, **Technical Writer**, **Debater PRO/CON**, and a deliberately slow **Deep Analyst** (for the long-running demos) — plus a supervisor, with identical "brains" (your local qwen3.5-4b, or a deterministic mock), implemented behind each stack:

- **A2A** — each agent is its own HTTP server with an Agent Card, task store, and multi-turn context (`a2a-sdk 1.1.2`, spec 1.0).
- **MCP** — the five agents exposed as tools on one server (`mcp 2.0.0`, spec 2026-07-28), driven by a host-LLM tool-calling loop; plus a second server for the sampling/elicitation edge cases.
- **LangGraph** — supervisor, swarm, and debate-cycle graphs in-process (`langgraph 1.2.11`, `langgraph-supervisor`, `langgraph-swarm`).
- **Compose** — a LangGraph supervisor whose workers' tools make real A2A and MCP calls.

Three patterns × three stacks, same questions, same brains. Differences in the transcripts are therefore attributable to the *protocols*.

## 2. Layer-by-layer comparison

| dimension | A2A | MCP (2026-07-28) | LangGraph |
|---|---|---|---|
| unit of interaction | agent **task** (message → lifecycle → artifacts) | **tool call** (request/response) | graph **node** (state mutation) |
| discovery | Agent Card at well-known URL; machine-readable skills | `tools/list` function catalogue | none — imports |
| transport | HTTP JSON-RPC (+ SSE streaming; gRPC optional) | streamable HTTP (stateless), stdio | in-process |
| who can initiate a turn | **any peer** (every agent is both client and server) | **host only** — and modern HTTP has no back-channel at all | graph edges (code) |
| state / sessions | task store, `context_id` multi-turn contexts, artifacts | server-private; no cross-call session identity | shared, inspectable state object |
| streaming | first-class (SSE lifecycle + artifact chunks) | progress notifications | native (it's all one process) |
| identity / security | agent identity, auth schemes on the card | OAuth flows, tool scoping | n/a |
| interop story | cross-framework, cross-vendor | tool vendors ↔ any MCP host | **none — LangChain-ecosystem only** |

## 3. Per-pattern verdicts, with transcript evidence

### Routing
- **A2A ✔** — `a2a-routing`: three cards resolved, three questions dispatched to the right specialist, answers returned with task state `completed`. Discovery is *part of the protocol*.
- **MCP △** — `mcp-routing`: `tools/list` showed our five "agents" as six functions on one server. Routing = the host LLM choosing a function. Works, but nothing agent-shaped remains: the workers had no identity, no memory between calls, and no ability to do anything unsolicited.
- **LangGraph ✔ (in-process)** — `lg-routing`: swarm handoff = a tool call returning `Command(goto=...)`. Zero wire, zero discovery. Trivial — *because it never leaves the process*.

### Supervisor delegation
- **A2A ✔** — `a2a-supervisor`: the outer client talked only to the supervisor agent (:9110); *inside its executor*, the supervisor resolved worker cards and made its own A2A calls. Two protocol layers deep, every hop visible on the wire. This is recursive composition — the pattern real federations need.
- **MCP △** — one hop only. The host LLM can call an agent-as-tool, but a tool cannot call another tool; "supervisor of supervisors" has to be simulated by the host loop.
- **LangGraph ✔** — `lg-supervisor`: supervisor is a node; after the run we dumped the whole conversation as a plain Python object. The superpower is inspectability; the missing feature is any boundary to interop across.

### Debate
- **A2A ✔** — `a2a-debate`: 3 rounds, each debater accumulating server-side history under a stable `context_id`, task-state transitions on every send, judge at the end. One honest caveat the demo surfaces: the *peers still never dial each other* — a client orchestrates the turns. A2A makes agents addressable; it does not (yet) standardise agent-initiated peer dialogue.
- **MCP ✘** — `mcp-debate-failure`, in three acts: (a) host-mediated ping-pong — the client calls `ask_pro`, then must manually pass PRO's text as the `opponent_argument` *string parameter* to `ask_con`, forever; (b) a server-side `debate()` tool — "works", but the wire is one opaque RPC; (c) the **DIY session** — see the next section.
- **LangGraph ✔ (trivially)** — `lg-debate`: pro→con→pro…→judge as a cyclic `StateGraph` over one shared dict. Nothing communicated with anything; there was nothing to communicate *across*.

### "Couldn't MCP just add a session_id?" — the honest follow-up

Yes, at three different layers — and the layers are the answer:

1. **Transport session (`mcp-session-id` header).** Real, exists today: the server issues it, the client echoes it. But it identifies a *connection*, not a conversation — and the 2026-07-28 revision's direction is stateless/routable HTTP, i.e. away from relying on it.
2. **The tasks subsystem (spec 2025-11-25).** The interim spec genuinely added A2A-shaped tasks: `task_id`, statuses (`working/input_required/completed/failed/cancelled`), `tasks/get`, `tasks/cancel`, TTLs, poll intervals — all present in the installed SDK's types. Every one of them is annotated **"(2025-11-25 only)"**: the current 2026-07-28 spec dropped them. The MCP community tried server-held task state and removed it in favour of statelessness.
3. **DIY application sessions — demonstrated in part (c) of the demo.** We gave the workers server a `debate_turn(side, session_id, motion)` tool with a server-held transcript. It *works*: rounds advanced on server-side state alone while the client sent nothing but the opaque id. So "MCP can't hold state" is false — any server can keep a dict.

Then what's actually different from A2A? Not capability — **standardisation**:

- The DIY scheme is *this server's private invention*. Another MCP server would do it differently (different id param, different semantics, or not at all). An A2A client gets context continuation from **any** A2A server because `context_id` is in the protocol envelope; that's what buying into a protocol buys.
- The host must reliably carry the opaque id between calls. Orchestrator code does this trivially; a *tool-calling LLM* dropping or mangling a `session_id` argument is a real, observed failure mode.
- No protocol-level lifecycle is attached to the DIY session in the current spec — no standard "task working/completed", no streaming of intermediate state, no cancellation.

The pattern to notice: MCP's design center keeps intelligence and state on the host side, servers as pluggable capabilities. Whenever the ecosystem pushed server-side agency into MCP (sampling, tasks, roots, logging), the specs responded by deprecating or removing it (SEP-2577). That's not a flaw — it's the layer doing its job. It's also why "just use MCP for agent-to-agent" keeps not working out.

### Long-running tasks (`a2a-longrunning` vs `mcp-longrunning`)
Agent work often takes minutes. A2A treats that as a first-class **task** with three *standard* completion styles — all demonstrated against the same 8-second Deep Analyst agent:

1. **Subscribe** — stream the lifecycle over SSE: `working → analysing… 25% → 50% → 75% → 100% → artifact chunks → completed` (6 progress updates, live).
2. **Poll** — send with `return_immediately=True`, get a task id back in state `submitted`, then `tasks/get` on your own schedule: observed `working → completed`, artifact retrievable after the fact.
3. **Push** — hand the server a webhook (`task_push_notification_config`); it POSTs every lifecycle event to *your* HTTP endpoint. Our local receiver got 13–14 pushes (mock and real brains), the terminal one carrying `TASK_STATE_COMPLETED` — the caller can hang up entirely and still learn the outcome.

Current MCP (2026-07-28) has no task object at all: `mcp-longrunning` shows one 5-second tool call = one HTTP request held open for 5.0 seconds, nothing in between. The interim 2025-11-25 spec *had* grown exactly the A2A-shaped machinery (`tasks/get`, `tasks/cancel`, `poll_interval`, TTLs) — every one of those types is annotated "(2025-11-25 only)" in the installed SDK: removed. If the caller times out mid-call, the work is orphaned; re-attach/poll/cancel are all host-side inventions. (LangGraph's answer is durability *inside* the process — checkpointers and interrupts; LangGraph *Platform* adds durable background runs, but that's a product, not an open protocol.)

### Edge case: MCP's inverted control (`mcp-sampling`)
MCP *can* invert control — a server borrowing the client's LLM (sampling) or asking its human (elicitation). What the demo caught, live:

1. Over **streamable HTTP (2026-07-28)**: the transport **refuses by design** — `Cannot send 'sampling/createMessage': this transport context has no back-channel for server-initiated requests.` The new stateless HTTP has no channel for server-initiated requests at all.
2. Over **stdio**: still refused in modern mode; only `mode="legacy"` carries a back-channel.
3. In legacy mode it works — and the SDK prints `MCPDeprecationWarning: The sampling capability is deprecated as of 2026-07-28 (SEP-2577)`.

Read together: MCP's designers are deliberately pruning server-initiated intelligence from the protocol. MCP is *doubling down on being a tool layer* — which is the correct engineering call, and also the clearest possible answer to "is MCP an agent-to-agent protocol?" No, and it's moving away from even pretending.

### Composition (`compose`) — the practical answer
One LangGraph supervisor, one request, three protocols:

```
user: Compute 12*12 first. Then ask the Protocol Researcher what the A2A protocol
      is. Finally, ask the Technical Writer to combine them.
  → MCP  tools/call ask_math (:9201)                → "12 × 12 = 144 …"
  → A2A  message/send → Protocol Researcher (:9101) → "A2A stands for Agent-to-Agent …"
  → A2A  message/send → Technical Writer (:9103)    → combined sentence
  supervisor synthesises → user
```

LangGraph chose the plan; A2A carried agent-to-agent delegation; MCP delivered a tool. None of the three redundantly did another's job. (Design note: the supervisor calls the cross-protocol wire tools directly. An earlier variant routed through nested per-worker agents, and the 4B supervisor under-delegated everything to one worker — a useful reminder that the *protocol layers* are brain-agnostic, but plan quality is only as good as the orchestrator's brain.)

## 4. Failure-mode gallery

| failure | where to see it |
|---|---|
| MCP debate collapses to host ping-pong (state threaded through string params by the *client*) | `mcp-debate-failure` act (a) |
| MCP "debate" as one opaque RPC — no per-agent identity on the wire | act (b) |
| MCP server-held sessions work only as a per-server convention — plus the spec *dropped* its own tasks subsystem (2025-11-25 → removed in 2026-07-28) | act (c) + SDK types annotated "(2025-11-25 only)" |
| MCP tools are stateless: same debater tool returns round-1 arguments forever unless the host threads history | `tests/test_mcp_roundtrip.py::test_tools_are_stateless` |
| MCP long-running work = one blocked HTTP request; no poll/cancel/push (the 2025-11-25 tasks subsystem was removed) | `mcp-longrunning` |
| Server-initiated requests cannot exist on modern MCP HTTP | `mcp-sampling` act 1 |
| Sampling deprecated (SEP-2577), only alive in legacy stdio | `mcp-sampling` acts 2–3 |
| A2A costs a wire hop + re-serialisation per delegation — no shared memory | `a2a-supervisor` wire log |
| A2A peers don't initiate; an orchestrator still drives the turns | `a2a-debate` |
| LangGraph has no interop story — workers must be LangChain agents in-process; anything cross-process needs you to write the protocol part | `lg-*` vs `compose` |

## 5. When to use what

- **Tools/data for your agent (retrieval, APIs, code execution)** → **MCP**. It won this layer; use it exactly for this.
- **Agents owned by *other* teams/processes/vendors that must call each other** → **A2A**. It's the only wire protocol of the three whose unit of interaction is an agent.
- **Coordinating agents you own, in one process** → **LangGraph** (or your framework of choice). Don't pay protocol tax where you don't have a boundary.
- **Real systems**: all three. LangGraph-style orchestration in each service, A2A between agent services, MCP from agents to tools. That's not hype-stack — it's the same shape as HTTP/gRPC/SQL: different layers, different jobs.
- **The actual hard problems** (context propagation, error semantics across hops, trust between agents) are *not solved by any of the specs* — A2A gives you the envelope, not the semantics. Budget accordingly.

## 6. Measured overhead (protocol vs model)

With the mock brain (protocol cost isolated): every demo completes in **≤5s total**, and the in-process LangGraph demos run in **<0.1s** vs ~1–5s for wire demos — i.e. wire overhead is real but sub-second on localhost. With qwen3.5-4b as the brain, every demo is dominated by model latency (~2–5s per agent turn): on a local 4B model, **the brain is the bottleneck, not the protocol**. Scaling note: A2A's per-hop cost profile is the price of federation; you pay it exactly when you need the boundary.

Streaming (`a2a-streaming`, real model) made the contrast concrete: **time-to-first-event 0.02s** with 10 SSE lifecycle events (`task → status_update → 7× artifact_update → status_update`) vs **10.8s** for the blocking non-streaming call. (The two modes produced different final texts — two independent model samples, not a protocol artifact.)

Final run (real model `qwen3.5-4b`, this machine, 2026-08-19 — full transcript in `.transcripts/run-all-real.log`):

```
✔ a2a-routing          14.8s   card discovery → peer dispatch
✔ a2a-supervisor       13.6s   nested A2A delegation (supervisor is an A2A client)
✔ a2a-debate           27.3s   3 rounds, contexts persisted (ctx_kept=True every round)
✔ a2a-streaming        12.6s   TTFT 0.02s, 10 SSE events
✔ a2a-longrunning      59.3s   8s task: 6 SSE progress updates, poll working→completed, push webhook (14 events)
✔ mcp-routing          17.6s   host LLM picked the right tool 3/3 (8 tools incl. DIY debate_turn)
✔ mcp-debate-failure   56.7s   (a) host ping-pong (b) opaque RPC (c) DIY session works
✔ mcp-sampling          3.0s   HTTP refused by design; legacy stdio + deprecation warning
✔ mcp-longrunning       5.0s   one blocked HTTP request, nothing to poll
✔ lg-routing            7.4s   in-process handoffs
✔ lg-supervisor         21.3s   graph edges + inspectable state
✔ lg-debate            29.9s   cycle over shared dict
✔ compose              16.9s   a2a_hops=2, mcp_hops=1 across one plan
  demos: 13/13 ok · total 286s
```

Mock (deterministic) run: **13/13 ok** — the offline baseline proving all mechanics independent of model quality. Back-to-back reruns are idempotent (healthy servers reused, no port leaks).

## 7. Caveats

- Orchestrator "brains" were qwen3.5-4b (local, 4B). Routing/delegation decisions were occasionally imperfect — e.g. an early compose run had the supervisor funnel every subtask through one worker until the tools were offered directly. The MockBrain path guarantees deterministic verification of all protocol mechanics (`AGENT_PROT_BRAIN=mock`).
- `a2a-streaming`: the two modes hit the model twice, so final texts differ — sampling variance, not protocol behavior.
- Tests assume no live demo servers from another brain mode are holding the ports (a reused real-brain server makes deterministic assertions fail). Run `make test` without a concurrent `run-all`.
- MCP sampling was demonstrated per the installed SDK (2.0.0, spec 2026-07-28); the deprecation warning is quoted verbatim from the SDK.
- A2A multi-turn used `context_id` continuation against `a2a-sdk 1.1.2` (spec 1.0). Push notifications, gRPC transport, and auth schemes were not exercised.
- Versions at time of writing: `a2a-sdk 1.1.2`, `mcp 2.0.0`, `langgraph 1.2.11`, `langchain 1.3.15`.

## 8. Sources

- A2A: [specification](https://a2a-protocol.org/latest/specification/), [Linux Foundation project](https://github.com/a2aproject/A2A), [a2a-python SDK](https://github.com/a2aproject/a2a-python), [helloworld sample](https://github.com/a2aproject/a2a-samples/tree/main/samples/python/agents/helloworld)
- MCP: [2026-07-28 specification](https://modelcontextprotocol.io/specification/2026-07-28), [announcement](https://blog.modelcontextprotocol.io/posts/2026-07-28/), [Python SDK v2](https://github.com/modelcontextprotocol/python-sdk)
- LangGraph: [multi-agent supervisor](https://reference.langchain.com/python/langgraph-supervisor), [swarm](https://github.com/langchain-ai/langgraph-swarm-py), [benchmarking multi-agent architectures](https://www.langchain.com/blog/benchmarking-multi-agent-architectures)
