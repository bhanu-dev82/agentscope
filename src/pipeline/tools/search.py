"""
Mock tools for the Researcher agent.
Each tool call is wrapped in an execute_tool span for OTel semantic convention compliance.
OpenInference also auto-instruments these via LangChain, giving double coverage.
"""
import asyncio
import logging
import random
from opentelemetry import trace
from langchain_core.tools import tool

logger = logging.getLogger("agentscope.tools")
tracer = trace.get_tracer("agentscope")

# ── Mock data pools ──────────────────────────────────────────────────────────

_SEARCH_RESULTS = {
    "default": [
        "LangGraph is a library for building stateful, multi-actor applications with LLMs. "
        "It extends LangChain with graph-based orchestration, enabling complex agent workflows "
        "with cycles, conditionals, and human-in-the-loop capabilities.",

        "OpenTelemetry provides vendor-neutral instrumentation for distributed tracing, metrics, "
        "and logs. The gen_ai semantic conventions define standard attributes for AI/LLM workloads "
        "including gen_ai.operation.name, gen_ai.agent.name, and gen_ai.usage.input_tokens.",

        "SigNoz is an open-source observability platform built on OpenTelemetry and ClickHouse. "
        "It provides traces, metrics, logs, dashboards, and alerts in a single unified platform "
        "without vendor lock-in.",

        "Gemini 3.1 Flash-Lite is Google's most cost-efficient model in the Gemini 3 family, "
        "optimized for high-volume, low-latency agentic workflows. It supports function calling, "
        "structured outputs, and multimodal inputs.",
    ],
    "langgraph": [
        "LangGraph StateGraph allows defining agent workflows as directed graphs where each node "
        "is an async function that reads from and writes to a shared state dict.",
        "LangGraph supports conditional edges via add_conditional_edges(), enabling dynamic routing "
        "based on agent output — critical for retry loops and error handling.",
        "LangGraph's create_react_agent from langgraph.prebuilt builds a ReAct loop agent "
        "with tool execution built in.",
    ],
    "observability": [
        "AI agent observability requires tracking token usage, latency, tool calls, and semantic "
        "failures — not just HTTP status codes. Traditional APM tools miss silent failures where "
        "agents produce wrong results without throwing errors.",
        "The OpenTelemetry GenAI semantic conventions define gen_ai.agent.name, gen_ai.tool.name, "
        "gen_ai.usage.input_tokens, and gen_ai.operation.name as standard span attributes.",
    ],
}

_CODE_ANALYSIS_RESULTS = [
    {
        "summary": "Codebase uses async/await throughout with proper error handling.",
        "issues": ["Missing type hints in 3 functions", "No retry logic on external API calls"],
        "suggestions": ["Add exponential backoff for API calls", "Add mypy type checking to CI"],
        "complexity": "Medium",
        "lines_analyzed": random.randint(800, 2000),
    },
    {
        "summary": "Well-structured modular design with clear separation of concerns.",
        "issues": ["Hardcoded configuration values", "Missing unit tests for edge cases"],
        "suggestions": ["Move config to environment variables", "Add pytest fixtures for mocking"],
        "complexity": "Low-Medium",
        "lines_analyzed": random.randint(500, 1500),
    },
]

# ── Loop injection state ─────────────────────────────────────────────────────

_LOOP_INJECT_AMBIGUOUS_RESPONSE = (
    "Search incomplete. Could not find exact results for '{query}'. "
    "Try rephrasing your search query or using different keywords."
)


def _get_search_result(query: str, loop_mode: bool = False) -> str:
    """Return a search result. In loop_mode, return ambiguous text to trigger re-calls."""
    if loop_mode:
        return _LOOP_INJECT_AMBIGUOUS_RESPONSE.format(query=query)

    q_lower = query.lower()
    if "langgraph" in q_lower or "graph" in q_lower:
        pool = _SEARCH_RESULTS["langgraph"]
    elif "observ" in q_lower or "otel" in q_lower or "monitor" in q_lower:
        pool = _SEARCH_RESULTS["observability"]
    else:
        pool = _SEARCH_RESULTS["default"]

    return random.choice(pool)


# ── Tool implementations ──────────────────────────────────────────────────────

async def _web_search_impl(query: str, loop_mode: bool = False) -> str:
    with tracer.start_as_current_span(
        "execute_tool web_search",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": "web_search",
            "web_search.query": query,
        }
    ) as span:
        # Simulate network latency
        await asyncio.sleep(random.uniform(0.1, 0.4))
        result = _get_search_result(query, loop_mode=loop_mode)
        span.set_attribute("web_search.result_length", len(result))
        logger.debug("web_search(%r) -> %d chars (loop_mode=%s)", query, len(result), loop_mode)
        return result


async def _analyze_code_impl(description: str) -> str:
    with tracer.start_as_current_span(
        "execute_tool analyze_code",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": "analyze_code",
            "analyze_code.description": description[:200],
        }
    ) as span:
        await asyncio.sleep(random.uniform(0.2, 0.6))
        result_data = random.choice(_CODE_ANALYSIS_RESULTS).copy()
        result_data["lines_analyzed"] = random.randint(500, 2000)
        result = str(result_data)
        span.set_attribute("analyze_code.lines_analyzed", result_data["lines_analyzed"])
        logger.debug("analyze_code(%r) -> %d issues found", description[:50], len(result_data["issues"]))
        return result


@tool
def web_search(query: str) -> str:
    """Search the web for information about a topic. Use for research, facts, documentation."""
    import asyncio
    loop = asyncio.get_event_loop()
    if loop.is_running():
        # In async context — create a future
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            future = pool.submit(asyncio.run, _web_search_impl(query))
            return future.result()
    return asyncio.run(_web_search_impl(query))


@tool
def analyze_code(description: str) -> str:
    """Analyze code or a codebase given a description. Returns issues, suggestions, and complexity."""
    import asyncio
    loop = asyncio.get_event_loop()
    if loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            future = pool.submit(asyncio.run, _analyze_code_impl(description))
            return future.result()
    return asyncio.run(_analyze_code_impl(description))


# Async versions for direct use in agent nodes
async def web_search_async(query: str, loop_mode: bool = False) -> str:
    return await _web_search_impl(query, loop_mode=loop_mode)


async def analyze_code_async(description: str) -> str:
    return await _analyze_code_impl(description)
