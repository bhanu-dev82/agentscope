# Recursive Observability for AI Agents: Building AgentScope on SigNoz MCP

**Track:** Agents of SigNoz · AI & Agent Observability  
**Repo:** [github.com/bhanu-dev82/agentscope](https://github.com/bhanu-dev82/agentscope)  
**Demo:** [Demo video (~2:43)](https://github.com/bhanu-dev82/agentscope/blob/master/docs/Demo_AgentScope.mp4)

---

## What you will walk away with

By the end of this post you will see how we:

1. Deployed **SigNoz with Foundry** (`casting.yaml` + MCP enabled)
2. Instrumented a multi-agent **LangGraph** pipeline with **OpenTelemetry GenAI** semantic conventions
3. Used the **SigNoz MCP server as a continuous data plane** (not a one-shot chat)
4. Built a **Watchdog** that detects tool loops, cost spikes, and silent failures from real ClickHouse aggregates
5. Proved **recursive observability**: the monitor emits its own spans back into the same SigNoz service

If you are building AI agents and your APM dashboard is still “all green” while tokens burn, this is for you.

---

## The problem: healthy HTTP, broken agents

Modern agent stacks look fine on classic RED metrics:

- Latency is acceptable  
- Error rate is 0%  
- Every span is `HTTP 200`

Meanwhile the agent can:

- Call the same tool **ten times** in one trace (tool loop)  
- Pad prompts and spike token cost  
- Return fluent garbage with a successful status code (silent semantic failure)

Those are **semantic** failures. HTTP and “status code” APM do not see them.

For the **Agents of SigNoz** hackathon (Track 1: AI & Agent Observability), we built **AgentScope** to answer one question:

> *Can we observe AI agents using an agent that reads SigNoz over MCP—and still see that monitor inside SigNoz itself?*

We call that **recursive observability**.

---

## What we built (short)

**AgentScope** has three layers:

| Layer | Role |
|--------|------|
| **Pipeline** | LangGraph: Planner → Researcher → Summarizer (Gemini) |
| **SigNoz** | Traces, metrics, logs, dashboards — deployed via Foundry |
| **Watchdog** | Meta-agent that polls SigNoz **MCP** every ~10s, detects bad patterns, logs interventions, emits its own OTel spans |

```
User / UI
   │
   ▼
FastAPI ──► LangGraph pipeline (Gemini)
   │              │ OTLP :4317
   │              ▼
   │         SigNoz (traces · metrics · logs · dashboards)
   │              ▲
   │              │ MCP :8000  (signoz_aggregate_traces, …)
   └──────── Watchdog (poll loop + own OTel spans)
```

Chaos inject buttons create **real span patterns** (not fake alerts). The Watchdog finds them through MCP. Then you open SigNoz and see both the pipeline tree **and** the Watchdog tree under service `agentscope`.

---

## How we used SigNoz (the mandatory part)

This section is the core of the submission: **not** “we sent some traces,” but **which SigNoz surfaces we actually leaned on**.

### 1. Foundry install — reproducible stack

Hackathon rules expect **Foundry** with `casting.yaml` and `casting.yaml.lock` so judges can re-cast the same deployment.

We enabled MCP in the casting file:

```yaml
apiVersion: v1alpha1
kind: Installation
metadata:
  name: signoz
spec:
  deployment:
    mode: docker
    flavor: compose
  mcp:
    spec:
      enabled: true
```

```bash
foundryctl cast -f casting.yaml
# UI :8080 · OTLP :4317 · MCP :8000
```

**Why Foundry mattered for us**

- One command local SigNoz (not a fragile hand-written compose)  
- Lockfile for reproducible judge re-runs  
- First-class **MCP** endpoint next to the product UI  

**Gotcha we hit:** OpAMP can rewrite collector pipelines so OTLP receivers become `nop`. When `:4317` stopped accepting data, we forced file-based collector config via compose override and recreated the ingester. If your demo “has no traces,” check the collector first—not only your app code.

### 2. OpenTelemetry into SigNoz — full GenAI tree

We bootstrapped OTel **before** LangChain imports (order matters for instrumentation):

- **Traces** → OTLP gRPC `http://localhost:4317`  
- **Metrics** → same exporter, periodic reader  
- **Logs** → Python `agentscope.*` loggers bridged to OTel logs  

Pipeline spans use GenAI-oriented naming and attributes, for example:

- `invoke_workflow AgentPipeline`  
- `invoke_agent Planner` / `Researcher` / `Summarizer`  
- `execute_tool web_search`  
- `generate_content …`  
- Attributes such as `gen_ai.agent.name`, `gen_ai.usage.input_tokens`, `gen_ai.conversation.id`

In **SigNoz Traces Explorer**, filter `service.name = agentscope` and you get the full agent tree—not a single black-box HTTP span.

**Why SigNoz (not “any OTLP backend”)**

- One UI for traces + metrics + logs  
- ClickHouse-backed aggregates we could query **through MCP**  
- Product features we actually used in the demo (explorer, services, dashboards, API keys)

### 3. SigNoz MCP as a continuous monitoring plane

This is the design choice that separates AgentScope from “we asked MCP once in a chat.”

The Watchdog:

1. Opens an MCP session to `http://localhost:8000/mcp`  
2. Authenticates with a **SigNoz API key** (`SIGNOZ-API-KEY` header)  
3. Every ~10 seconds calls tools such as **`signoz_aggregate_traces`**  
4. Parses **columnar** responses (`columns` + `data` arrays)—not list-of-dicts  
5. Runs detectors (loop / cost / error cascade / silent failure)  
6. Dedupes findings by `(type, trace_id)`  
7. Executes an action (always **critical log**; optional webhook)  
8. Emits spans: `invoke_agent Watchdog` and `execute_tool signoz_loop_check` (etc.)

So MCP is not a toy. It is the **data plane** for a control loop that lives next to the pipeline process.

**Detectors (what we query for)**

| Failure | What the pipeline injects | What MCP aggregate looks for |
|---------|---------------------------|------------------------------|
| **Loop** | 10× `web_search` in one trace | `count(execute_tool *) > 5` per `(traceID, name)` |
| **Cost spike** | Large token padding on researcher | High sum of input tokens per trace |
| **Silent failure** | Garbage tools + `semantic_failure silent_output` span | Aggregate on name containing `semantic_failure` |

Loop detection groups by span **name** (`execute_tool web_search`) because that is stable in SigNoz even when attribute maps lag. We **exclude** Watchdog’s own `signoz_*_check` tool names so the monitor does not alert on itself.

### 4. Traces Explorer — recursive proof

After a loop inject:

1. Pipeline completes with **HTTP 200** (error rate still 0%)  
2. Wait ~15–40s for OTLP batch + ClickHouse (we label this in the UI so demos don’t lie)  
3. Watchdog shows an intervention: *tool `web_search` called 10 times…* with a real `trace_id`  
4. In SigNoz Traces you find:

   - Pipeline spans for the inject  
   - **`invoke_agent Watchdog`**  
   - **`execute_tool signoz_loop_check`** (and cost / error / silent checks on other cycles)

That last pair is the **recursive proof**: the monitor is a first-class citizen of the same observability product it uses.

### 5. Metrics, logs, dashboards, API keys

We did not stop at traces:

- **Metrics:** token usage and operation duration export to SigNoz  
- **Logs:** structured Watchdog / pipeline logs via OTel log bridge  
- **API keys:** created in SigNoz UI → Settings → API Keys for MCP auth  
- **Dashboards / views:** scripted provisioning via MCP (`scripts/create_signoz_resources.py`) for Agent Health, token cost, and Watchdog-oriented views  

Foundry + API key + MCP is the glue that makes “agent uses SigNoz” more than a marketing slide.

---

## Operator UI and chaos demo

Judges (and we, while debugging) need a surface that is not only the SigNoz UI.

The React console (`localhost:3000`) has:

- **Overview** — hero problem statement, architecture, session stats  
- **Live Demo** — run pipeline or inject loop / cost / silent failure  
- **Watchdog** — live intervention log, detection path, link into SigNoz  

The demo narrative is intentionally simple:

> Inject a failure that looks green in APM → wait for real ingestion → Watchdog catches it via MCP → open SigNoz and prove the Watchdog’s own spans.

---

## Architecture decisions (why this shape)

### Why LangGraph + manual/semantic spans

Auto-instrumentation alone often shows “LLM called” without agent role or tool loop structure. We combine instrumentation with explicit `invoke_agent` / `execute_tool` naming so SigNoz filters and MCP aggregates stay human-readable.

### Why polling MCP instead of only alerts

Alerts are great in production. For the hackathon story we wanted:

- An **agent-shaped** consumer of SigNoz (tool calls = MCP tools)  
- Spans that **prove** the agent ran (`invoke_agent Watchdog`)  
- Detectors we can explain line-by-line in a 3-minute video  

Polling + aggregate tools maps cleanly onto “agent uses the product.”

### Why chaos inject

Waiting for a natural loop in a short demo is unreliable. Injected failures still create **real OTel spans** in ClickHouse. The Watchdog does not get a side-channel “cheat code”—it only sees what SigNoz MCP returns.

---

## Lessons learned (honest)

1. **Columnar MCP results** — If you assume JSON rows of objects, detectors silently do nothing. Normalize `columns` + `data` first.  
2. **Ingestion lag is real** — Design the demo for 20–40s, not “instant magic.”  
3. **Name-based grouping beats fragile attributes** for loop detection under time pressure.  
4. **Exclude the monitor’s tools** from loop rules or you invent infinite self-alerts.  
5. **Foundry/OpAMP** can break OTLP without breaking the UI—verify the collector when traces disappear.  
6. **Recursive design forces good hygiene** — Once the Watchdog is a service in the same product, span names and filters become part of the product UX.

---

## Stack summary

| Piece | Choice |
|--------|--------|
| Observability | **SigNoz** (Foundry, OTLP, MCP, Traces, metrics, logs, dashboards) |
| Agents | LangGraph + Gemini |
| API | FastAPI |
| UI | React + Vite |
| Language | Python 3.12, Node 18+ |

---

## Try it

```bash
git clone https://github.com/bhanu-dev82/agentscope.git
cd agentscope
foundryctl cast -f casting.yaml
cp .env.example .env   # SIGNOZ_API_KEY + GEMINI_API_KEY
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python -m src.run
# other terminal
cd ui && npm install && npm run dev -- --port 3000
```

Then: Live Demo → Inject loop → Watchdog tab → SigNoz Traces for `invoke_agent Watchdog`.

---

## Conclusion

You saw how AgentScope uses **SigNoz as the system of record** for multi-agent work:

- **Foundry** for a reproducible SigNoz + MCP stack  
- **OpenTelemetry GenAI** spans for the agent tree  
- **MCP aggregates** as a continuous Watchdog data plane  
- **Traces Explorer** for the recursive proof  
- **Metrics, logs, dashboards, and API keys** as first-class ops surfaces  

The soundbite we use in the demo:

> **Recursive observability: observe agents with an agent, through SigNoz MCP. The monitor is itself monitored—in the same product.**

If you are building agents in 2026, instrument them like production services—and consider whether your **monitor** should also be a user of your observability platform.

---

## Links

- **GitHub:** [bhanu-dev82/agentscope](https://github.com/bhanu-dev82/agentscope)  
- **Demo video:** [docs/Demo_AgentScope.mp4](https://github.com/bhanu-dev82/agentscope/blob/master/docs/Demo_AgentScope.mp4)  
- **Pitch deck:** [docs/AgentScope_Demo_Deck.pptx](https://github.com/bhanu-dev82/agentscope/blob/master/docs/AgentScope_Demo_Deck.pptx)  
- **SigNoz:** [signoz.io](https://signoz.io) · [Foundry / agents of SigNoz](https://www.wemakedevs.org/hackathons/signoz)  

---

*Written for the Agents of SigNoz hackathon (Track 1: AI & Agent Observability). This post is a new write-up of the hackathon project and how SigNoz was used—not a pre-blogging-challenge article.*

---

### Medium publishing tips (for you)

1. New story on Medium → paste this markdown (or copy section by section).  
2. Title: keep the H1 above.  
3. Add tags: `SigNoz`, `OpenTelemetry`, `AI Agents`, `Observability`, `Hackathon`.  
4. Optionally embed screenshots from the repo:  
   `https://raw.githubusercontent.com/bhanu-dev82/agentscope/master/docs/screenshots/01-overview.png`  
   (same for `02` … `05`).  
5. Publish **Public** (or Unlisted if Medium allows link sharing—public is safer for judges).  
6. Copy the published URL into the form field **Project blog link**.  
7. In the form, declare AI assistance honestly if asked.
