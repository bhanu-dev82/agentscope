"""
Planner agent node — breaks user query into 2-3 research subtasks.
"""
import json
import logging
from opentelemetry import trace

logger = logging.getLogger("agentscope.planner")

PLANNER_SYSTEM_PROMPT = """You are a research planning agent. Your job is to decompose a user's query into exactly 2-3 specific, actionable research subtasks.

Output ONLY a JSON array of strings. No explanation. No markdown. Just the JSON array.

Example output:
["Find documentation on LangGraph StateGraph API", "Search for examples of multi-agent pipelines", "Analyze code patterns in LangGraph examples"]"""


async def planner_node(state: dict) -> dict:
    from src.pipeline.llm import call_gemini, get_llm
    from src.instrumentation import get_tracer

    tracer = get_tracer()

    with tracer.start_as_current_span(
        "invoke_agent Planner",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": "Planner",
            "gen_ai.agent.description": "Decomposes user query into research subtasks",
            "gen_ai.provider.name": "gcp.gemini",
            "gen_ai.request.model": "gemini-3.1-flash-lite",
            "gen_ai.conversation.id": state["session_id"],
        }
    ) as span:
        logger.info("Planner: processing query=%r", state["user_query"][:100])

        prompt = f"Decompose this research query into 2-3 subtasks:\n\n{state['user_query']}"

        result = await call_gemini(
            prompt=prompt,
            system_instruction=PLANNER_SYSTEM_PROMPT,
            tracer=tracer,
            extra_span_attrs={"gen_ai.agent.name": "Planner"},
        )

        # Parse JSON plan
        plan = _parse_plan(result["text"])
        logger.info("Planner: generated %d subtasks: %s", len(plan), plan)

        span.set_attribute("gen_ai.usage.input_tokens", result["input_tokens"])
        span.set_attribute("gen_ai.usage.output_tokens", result["output_tokens"])
        span.set_attribute("planner.subtask_count", len(plan))

        return {
            **state,
            "plan": plan,
            "total_input_tokens": state["total_input_tokens"] + result["input_tokens"],
            "total_output_tokens": state["total_output_tokens"] + result["output_tokens"],
        }


def _parse_plan(text) -> list:
    """Robustly extract a JSON list from LLM output. Handles str and list content."""
    # Normalize: LangChain can return list of content parts
    if isinstance(text, list):
        parts = []
        for part in text:
            if isinstance(part, dict):
                parts.append(part.get("text", str(part)))
            else:
                parts.append(str(part))
        text = " ".join(parts)
    text = str(text).strip()
    # Try direct JSON parse
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(s) for s in parsed]
    except json.JSONDecodeError:
        pass

    # Try to extract JSON array from text
    import re
    match = re.search(r"\[.*?\]", text, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group())
            if isinstance(parsed, list):
                return [str(s) for s in parsed]
        except json.JSONDecodeError:
            pass

    # Fallback: split by newlines and take non-empty lines
    lines = [l.strip().lstrip("•-*123456789. ") for l in text.split("\n") if l.strip()]
    if lines:
        return lines[:3]

    return ["Research the main topic", "Find relevant examples", "Analyze findings"]
