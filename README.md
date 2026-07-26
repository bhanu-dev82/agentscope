# AgentScope

Multi-agent pipeline + Watchdog that uses **SigNoz MCP as a continuous monitoring loop**.

Built for the **Agents of SigNoz** hackathon (Track: AI & Agent Observability).

> **One-liner for judges:** *Recursive observability* — we observe AI agents using a Watchdog that reads SigNoz over MCP and writes its own spans back into the same product.

---

## Demo video & slides

| Asset | Link |
|---|---|
| **Demo video** (~2:43) | [docs/Demo_AgentScope.mp4](docs/Demo_AgentScope.mp4) |
| **Pitch deck** | [docs/AgentScope_Demo_Deck.pptx](docs/AgentScope_Demo_Deck.pptx) |

**Video walkthrough:** problem → Live Demo inject (tool loop) → Watchdog intervention → SigNoz recursive spans (`invoke_agent Watchdog`) → soundbite close.

> **Tip for judges:** if GitHub’s in-browser player is slow, download the MP4 or open the repo locally.

---

## Screenshots

### Overview — the pitch

![AgentScope overview hero](docs/screenshots/01-overview.png)

*“Your agent looks healthy. It isn’t.”* Hero, live stats, and the system architecture (React UI → Agent Pipeline → SigNoz → Watchdog).

### Architecture + chaos sessions

![Architecture diagram and recent sessions](docs/screenshots/02-architecture-sessions.png)

Recent sessions show real inject modes (`LOOP`, `COST_SPIKE`, `SILENT_FAILURE`) with links into SigNoz traces.

### Live Demo — chaos inject

![Live Demo chaos injection](docs/screenshots/03-live-demo.png)

Run a healthy pipeline or inject tool-loop / cost-spike / silent-failure patterns. HTTP stays **200 OK**; semantic failure is what the Watchdog finds.

### Watchdog — detect → act

![Watchdog intervention log](docs/screenshots/04-watchdog.png)

Interventions from ClickHouse aggregates over MCP: loop (10× `web_search`), cost spike, and silent failure — each with `trace_id` and action `logged_critical`.

### SigNoz — recursive proof

![SigNoz Traces Explorer showing Watchdog spans](docs/screenshots/05-signoz-recursive.png)

In SigNoz Traces (service `agentscope`): `invoke_agent Watchdog` and child tools `execute_tool signoz_loop_check` / `signoz_cost_check` / `signoz_error_check` / `signoz_silent_check`. **The monitor is itself monitored.**

---

## The problem in one sentence

Your agent can burn tokens in a tool loop, return garbage, or spike cost — while every APM light stays green.

Standard HTTP metrics only see “latency OK, error rate 0%.” They do not see *semantic* failure.

## What we built

**AgentScope** is a LangGraph pipeline (Planner → Researcher → Summarizer) fully instrumented with OpenTelemetry GenAI semantic conventions (`gen_ai.*`). Traces land in self-hosted SigNoz (deployed with Foundry).

On top sits a **Watchdog** meta-agent that:

1. Polls SigNoz every ~10s over the **MCP HTTP API**
2. Runs ClickHouse-backed aggregate queries (loop / cost / error cascade / **silent semantic failure**)
3. **Acts** on findings (critical log always; optional webhook via `WATCHDOG_WEBHOOK_URL`)
4. **Emits its own `invoke_agent Watchdog` spans back into SigNoz**

That last point is the demo story: the monitor is itself monitored in the same product.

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

## Why this is different from “we traced LangChain”

| Typical submission | AgentScope |
|---|---|
| One-shot MCP query in a chat | MCP as a **polling data plane** |
| Cost dashboard only | Live chaos inject → detect → intervention log |
| Monitor is invisible | Watchdog spans show up next to pipeline spans |
| Query Builder only | Real aggregate queries on `execute_tool` patterns |

## Quick start

### Prerequisites

- Docker (for SigNoz via Foundry)
- Python 3.10+
- Node 18+
- Gemini API key (AI Studio)
- SigNoz API key (create in UI → Settings → API Keys)

### 1. Deploy SigNoz (Foundry)

```bash
cd agentscope
# requires foundryctl on PATH
foundryctl cast -f casting.yaml
```

Open http://localhost:8080, finish onboarding if needed, create an API key.

### 2. Configure env

```bash
cp .env.example .env
# fill SIGNOZ_API_KEY and GEMINI_API_KEY
```

### 3. Backend

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m src.run
# API: http://localhost:8888
# Watchdog starts in the same process
```

### 4. UI

```bash
cd ui
npm install
npm run dev -- --port 3000
# http://localhost:3000
```

### 5. (Optional) Dashboards + views

```bash
source venv/bin/activate
python scripts/create_signoz_resources.py
```

Creates Agent Health, Token Cost Tracker, Watchdog Monitor dashboards and three saved views.

## Demo script (for judges)

1. **Happy path** — Live Demo → Run pipeline → open SigNoz Traces for service `agentscope`. You should see:
   - `invoke_workflow AgentPipeline`
   - `invoke_agent Planner | Researcher | Summarizer`
   - `generate_content gemini-…` and `execute_tool …`
2. **Inject loop** (hero demo) — Chaos → Inject loop. Researcher emits **10×** `execute_tool web_search` under one trace. Error rate stays 0%.
3. **Wait ~20–40s** (OTLP batch + ClickHouse). UI labels say this on purpose.
4. **Watchdog page** — intervention appears: *tool 'web_search' called 10 times…* · action `logged_critical`
5. **Recursive proof** — in SigNoz, filter spans named `invoke_agent Watchdog` and `execute_tool signoz_loop_check`.
6. **(Optional second clip)** Inject silent fail → span `semantic_failure silent_output` → Watchdog type `silent_failure`.

## Failure modes

| Inject | What the pipeline does | What Watchdog looks for |
|---|---|---|
| `loop` | 10× `web_search` in one trace | count(`execute_tool *`) > 5 per (trace, name) |
| `cost_spike` | ~5k token padding on researcher | high `gen_ai.usage.input_tokens` sum per trace |
| `silent_failure` | garbage tool data + `semantic_failure silent_output` span | MCP aggregate on name CONTAINS `semantic_failure` |

## SigNoz surface area

- **Foundry** — `casting.yaml` + lockfile, MCP enabled  
- **Traces** — full agent tree + Watchdog tree  
- **Metrics** — `gen_ai.client.token.usage`, operation duration  
- **Logs** — structured `agentscope.*` loggers bridged to OTel  
- **MCP** — continuous Watchdog polling  
- **Dashboards / views** — provisioned via MCP script  
- **API keys** — MCP auth header `SIGNOZ-API-KEY`

## Project layout

```
agentscope/
├── casting.yaml              # Foundry
├── docs/
│   ├── Demo_AgentScope.mp4   # demo video
│   ├── AgentScope_Demo_Deck.pptx
│   └── screenshots/          # README product shots
├── src/
│   ├── instrumentation.py    # OTel bootstrap (before LangChain)
│   ├── pipeline/             # LangGraph agents + tools
│   ├── watchdog/             # MCP client + detectors
│   ├── api/main.py           # FastAPI
│   └── run.py                # API + Watchdog process
├── scripts/create_signoz_resources.py
├── ui/                       # Vite + React operator console
└── requirements.txt
```

## Environment

| Variable | Default | Notes |
|---|---|---|
| `SIGNOZ_API_KEY` | — | required for MCP |
| `SIGNOZ_MCP_URL` | `http://localhost:8000/mcp` | Foundry MCP |
| `GEMINI_API_KEY` | — | AI Studio |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://localhost:4317` | gRPC |

## Notes / gotchas we hit

1. **MCP aggregate responses are columnar** (`columns` + `data` arrays), not list-of-dicts. Detectors must normalize that shape or they silently scan “3 rows” forever and find nothing.
2. **ClickHouse lag is real** (~15–40s). Demo failures should run long enough that detection is visible, not instantaneous.
3. **`gen_ai.*` attrs** often live in attribute maps — for loop detection we group by span `name` (`execute_tool web_search`), which is reliable in SigNoz.
4. Watchdog’s own `execute_tool signoz_*_check` spans must be **excluded** from loop detection or it will alert on itself.
5. **Silent failure** emits span `semantic_failure silent_output` (APM error rate stays green). Watchdog detector queries MCP for that name.
6. **Foundry OpAMP gotcha:** if OTLP :4317 resets connections, OpAMP may have rewritten the collector pipelines to `nop`. Use `pours/deployment/docker-compose.override.yml` to run the collector with file config only, then recreate `ingester`.

## License

Hackathon demo code — use and adapt freely for the competition.
