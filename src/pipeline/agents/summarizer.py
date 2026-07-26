"""
Summarizer agent node — synthesizes research results into a final report.
"""
import logging
from opentelemetry import trace

logger = logging.getLogger("agentscope.summarizer")

SUMMARIZER_SYSTEM_PROMPT = """You are a research synthesis agent. Given a set of research findings, produce a clear, structured summary.

Structure your response as:
**Overview**: 2-3 sentence summary
**Key Findings**: bullet points of the most important findings
**Recommendations**: 1-2 actionable recommendations

Be concise and specific. Avoid generic statements."""


async def summarizer_node(state: dict) -> dict:
    from src.pipeline.llm import call_gemini
    from src.instrumentation import get_tracer

    tracer = get_tracer()

    with tracer.start_as_current_span(
        "invoke_agent Summarizer",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": "Summarizer",
            "gen_ai.agent.description": "Synthesizes research results into a final report",
            "gen_ai.provider.name": "gcp.gemini",
            "gen_ai.request.model": "gemini-3.1-flash-lite",
            "gen_ai.conversation.id": state["session_id"],
        }
    ) as span:
        research_text = "\n\n".join(
            f"Subtask: {r.get('subtask', 'N/A')}\nResult: {r.get('result', 'N/A')}"
            for r in state.get("research_results", [])
        )

        logger.info(
            "Summarizer: synthesizing %d research results",
            len(state.get("research_results", [])),
        )

        prompt = (
            f"Original query: {state['user_query']}\n\n"
            f"Research findings:\n{research_text}\n\n"
            "Synthesize these findings into a structured report."
        )

        result = await call_gemini(
            prompt=prompt,
            system_instruction=SUMMARIZER_SYSTEM_PROMPT,
            tracer=tracer,
            extra_span_attrs={"gen_ai.agent.name": "Summarizer"},
        )

        span.set_attribute("gen_ai.usage.input_tokens", result["input_tokens"])
        span.set_attribute("gen_ai.usage.output_tokens", result["output_tokens"])
        span.set_attribute("summarizer.summary_length", len(result["text"]))

        logger.info("Summarizer: generated %d char summary", len(result["text"]))

        return {
            **state,
            "summary": result["text"],
            "total_input_tokens": state["total_input_tokens"] + result["input_tokens"],
            "total_output_tokens": state["total_output_tokens"] + result["output_tokens"],
        }
