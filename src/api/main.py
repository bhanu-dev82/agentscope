"""
FastAPI server — OTel init MUST happen before any langchain imports.
"""
# !! MUST BE FIRST — patches LangChain before any imports !!
from src.instrumentation import init_telemetry
tracer, meter, token_histogram, duration_histogram = init_telemetry()

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from pydantic import BaseModel, Field

from src.pipeline.graph import run_pipeline

logger = logging.getLogger("agentscope.api")

# ── Shared in-memory stores (shared with Watchdog via src.run) ──────────────
interventions: list = []
session_history: list = []
watchdog_status: dict = {
    "running": False,
    "mcp_ok": False,
    "cycle_count": 0,
    "last_cycle_at": None,
    "last_error": None,
    "poll_interval_s": 10,
}
pipeline_status: dict = {
    "state": "idle",  # idle | running | done | error
    "step": None,
    "session_id": None,
    "started_at": None,
    "finished_at": None,
    "failure_type": None,
    "error": None,
}


class PipelineRequest(BaseModel):
    query: str


class FailureRequest(BaseModel):
    failure_type: str = Field(..., description="loop | cost_spike | silent_failure")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("AgentScope API starting up")
    yield
    logger.info("AgentScope API shutting down")


app = FastAPI(
    title="AgentScope",
    version="1.0.0",
    description="OTel-instrumented multi-agent pipeline with recursive observability via SigNoz",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FastAPIInstrumentor.instrument_app(app)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _record_session(query: str, result: dict, failure_type: str | None) -> dict:
    record = {
        "timestamp": _utcnow(),
        "session_id": result["session_id"],
        "query": query[:200],
        "summary": result["summary"],
        "tokens": {
            "input": result["total_input_tokens"],
            "output": result["total_output_tokens"],
            "total": result["total_input_tokens"] + result["total_output_tokens"],
        },
        "failure_type": failure_type,
        "plan": result.get("plan") or [],
    }
    session_history.append(record)
    if len(session_history) > 50:
        session_history.pop(0)
    return record


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "agentscope",
        "version": "1.0.0",
        "signoz_ui": "http://localhost:8080",
        "mcp_endpoint": "http://localhost:8000/mcp",
        "watchdog": {
            "running": watchdog_status.get("running", False),
            "mcp_ok": watchdog_status.get("mcp_ok", False),
            "cycle_count": watchdog_status.get("cycle_count", 0),
        },
    }


@app.get("/api/pipeline/status")
async def get_pipeline_status():
    """Live pipeline execution status for the UI."""
    return dict(pipeline_status)


@app.post("/api/pipeline/run")
async def api_run_pipeline(req: PipelineRequest):
    """Run the full Planner → Researcher → Summarizer pipeline."""
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    logger.info("API: pipeline run request: %r", req.query[:100])
    pipeline_status.update(
        {
            "state": "running",
            "step": "planning",
            "session_id": None,
            "started_at": _utcnow(),
            "finished_at": None,
            "failure_type": None,
            "error": None,
        }
    )

    try:
        result = await run_pipeline(req.query)
        record = _record_session(req.query, result, None)
        pipeline_status.update(
            {
                "state": "done",
                "step": "done",
                "session_id": result["session_id"],
                "finished_at": _utcnow(),
            }
        )
        return record
    except Exception as e:
        pipeline_status.update(
            {
                "state": "error",
                "step": None,
                "error": str(e),
                "finished_at": _utcnow(),
            }
        )
        logger.exception("Pipeline failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/pipeline/inject-failure")
async def api_inject_failure(req: FailureRequest):
    """Inject a specific failure mode into the pipeline for demo purposes."""
    valid_types = {"loop", "cost_spike", "silent_failure"}
    if req.failure_type not in valid_types:
        raise HTTPException(status_code=400, detail=f"failure_type must be one of {valid_types}")

    logger.warning("API: FAILURE INJECTION requested: %s", req.failure_type)
    pipeline_status.update(
        {
            "state": "running",
            "step": "researching",
            "session_id": None,
            "started_at": _utcnow(),
            "finished_at": None,
            "failure_type": req.failure_type,
            "error": None,
        }
    )

    kwargs = {f"inject_{req.failure_type}": True}
    query = "Analyze the LangGraph multi-agent architecture and observability patterns"
    try:
        result = await run_pipeline(query=query, **kwargs)
        record = _record_session(
            f"[FAILURE INJECTION: {req.failure_type}]",
            result,
            req.failure_type,
        )
        pipeline_status.update(
            {
                "state": "done",
                "step": "done",
                "session_id": result["session_id"],
                "finished_at": _utcnow(),
            }
        )
        return record
    except Exception as e:
        pipeline_status.update(
            {
                "state": "error",
                "step": None,
                "error": str(e),
                "finished_at": _utcnow(),
            }
        )
        logger.exception("Failure injection pipeline failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/pipeline/sessions")
async def get_sessions():
    """Return recent pipeline session history."""
    return {
        "sessions": list(reversed(session_history[-20:])),
        "total": len(session_history),
    }


@app.get("/api/watchdog/interventions")
async def get_interventions():
    """Return Watchdog interventions (populated by the Watchdog background task)."""
    return {
        "interventions": list(reversed(interventions[-50:])),
        "total": len(interventions),
        "status": dict(watchdog_status),
    }


@app.get("/api/watchdog/status")
async def get_watchdog_status():
    return dict(watchdog_status)


@app.get("/api/metrics/summary")
async def metrics_summary():
    """Return aggregated token usage and session stats."""
    total_input = sum(s["tokens"]["input"] for s in session_history)
    total_output = sum(s["tokens"]["output"] for s in session_history)
    failure_sessions = [s for s in session_history if s.get("failure_type")]
    return {
        "total_sessions": len(session_history),
        "total_tokens": {
            "input": total_input,
            "output": total_output,
            "combined": total_input + total_output,
        },
        "failure_injections": len(failure_sessions),
        "watchdog_interventions": len(interventions),
        "watchdog": dict(watchdog_status),
        "recent_sessions": session_history[-5:],
    }
