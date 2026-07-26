"""
LangGraph pipeline — wires Planner → Researcher → Summarizer.
"""
import uuid
import logging
from opentelemetry import trace
from typing import TypedDict, Optional
from langgraph.graph import StateGraph, END

logger = logging.getLogger("agentscope.pipeline")


class AgentState(TypedDict):
    user_query: str
    plan: list
    research_results: list
    summary: str
    session_id: str
    total_input_tokens: int
    total_output_tokens: int
    inject_loop: bool
    inject_cost_spike: bool
    inject_silent_failure: bool


def _build_graph():
    from src.pipeline.agents.planner import planner_node
    from src.pipeline.agents.researcher import researcher_node
    from src.pipeline.agents.summarizer import summarizer_node

    graph = StateGraph(AgentState)
    graph.add_node("planner", planner_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("summarizer", summarizer_node)

    graph.set_entry_point("planner")
    graph.add_edge("planner", "researcher")
    graph.add_edge("researcher", "summarizer")
    graph.add_edge("summarizer", END)

    return graph.compile()


# Compiled once at module load — reused across requests
_pipeline = None


def get_pipeline():
    global _pipeline
    if _pipeline is None:
        _pipeline = _build_graph()
    return _pipeline


async def run_pipeline(
    query: str,
    inject_loop: bool = False,
    inject_cost_spike: bool = False,
    inject_silent_failure: bool = False,
) -> dict:
    """
    Run the full agent pipeline and return the final state.

    The invoke_workflow span wraps the entire pipeline execution, making it the
    root span visible in SigNoz trace view.
    """
    from src.instrumentation import get_tracer
    tracer = get_tracer()

    session_id = str(uuid.uuid4())

    with tracer.start_as_current_span(
        "invoke_workflow AgentPipeline",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "invoke_workflow",
            "gen_ai.workflow.name": "AgentPipeline",
            "gen_ai.conversation.id": session_id,
            "pipeline.query_length": len(query),
            "pipeline.inject_loop": inject_loop,
            "pipeline.inject_cost_spike": inject_cost_spike,
            "pipeline.inject_silent_failure": inject_silent_failure,
        }
    ) as span:
        logger.info(
            "Pipeline starting: session=%s query=%r loop=%s cost_spike=%s silent=%s",
            session_id, query[:80], inject_loop, inject_cost_spike, inject_silent_failure,
        )

        initial_state: AgentState = {
            "user_query": query,
            "plan": [],
            "research_results": [],
            "summary": "",
            "session_id": session_id,
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "inject_loop": inject_loop,
            "inject_cost_spike": inject_cost_spike,
            "inject_silent_failure": inject_silent_failure,
        }

        pipeline = get_pipeline()
        result = await pipeline.ainvoke(initial_state)

        span.set_attribute("gen_ai.usage.input_tokens", result["total_input_tokens"])
        span.set_attribute("gen_ai.usage.output_tokens", result["total_output_tokens"])
        span.set_attribute("pipeline.plan_size", len(result.get("plan", [])))

        logger.info(
            "Pipeline complete: session=%s tokens=%d+%d summary_len=%d",
            session_id,
            result["total_input_tokens"],
            result["total_output_tokens"],
            len(result.get("summary", "")),
        )

        return result
