"""
Researcher agent node — executes research subtasks using tools.
Contains all three failure injection modes.
"""
import asyncio
import logging
from opentelemetry import trace

logger = logging.getLogger("agentscope.researcher")

RESEARCHER_SYSTEM_PROMPT = """You are a research execution agent. Given a research subtask, use the available tools to find relevant information.

Choose the most appropriate tool:
- web_search: for finding facts, documentation, examples, current information
- analyze_code: for analyzing code repositories, implementations, or technical patterns

Provide a concise, factual summary of what you found. Focus on specifics, not generalities."""

# Padding text for cost spike injection
_COST_SPIKE_PADDING = "Please analyze the following extensive background context: " + (
    "The history of artificial intelligence spans several decades of research and development. "
    "Machine learning algorithms have evolved from simple linear models to complex deep neural networks. "
    "Natural language processing has advanced significantly with transformer architectures. "
) * 150  # ~5000 tokens of padding


async def researcher_node(state: dict) -> dict:
    from src.pipeline.llm import call_gemini, get_llm
    from src.pipeline.tools.search import web_search_async, analyze_code_async
    from src.instrumentation import get_tracer

    tracer = get_tracer()

    with tracer.start_as_current_span(
        "invoke_agent Researcher",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": "Researcher",
            "gen_ai.agent.description": "Executes research subtasks using tools",
            "gen_ai.provider.name": "gcp.gemini",
            "gen_ai.request.model": "gemini-3.1-flash-lite",
            "gen_ai.conversation.id": state["session_id"],
            "researcher.subtask_count": len(state.get("plan", [])),
            "researcher.inject_loop": state.get("inject_loop", False),
            "researcher.inject_cost_spike": state.get("inject_cost_spike", False),
            "researcher.inject_silent_failure": state.get("inject_silent_failure", False),
        }
    ) as span:
        plan = state.get("plan", [])
        results = []
        total_input = 0
        total_output = 0

        # ── FAILURE MODE: LOOP INJECTION ────────────────────────────────────
        if state.get("inject_loop"):
            logger.warning("⚠️  LOOP INJECTION ACTIVE — simulating tool call loop")
            loop_results = await _execute_loop_injection(tracer, web_search_async, plan)
            span.set_attribute("researcher.loop_calls_injected", 10)
            span.add_event("failure.loop_injected", {"loop_calls": 10})
            results = loop_results
            span.set_attribute("gen_ai.usage.input_tokens", 0)
            span.set_attribute("gen_ai.usage.output_tokens", 0)

        # ── FAILURE MODE: COST SPIKE ─────────────────────────────────────────
        elif state.get("inject_cost_spike"):
            logger.warning("⚠️  COST SPIKE INJECTION ACTIVE — padding prompts")
            for subtask in plan:
                padded_prompt = _COST_SPIKE_PADDING + f"\n\nNow research this specific subtask: {subtask}"
                result = await call_gemini(
                    prompt=padded_prompt,
                    system_instruction=RESEARCHER_SYSTEM_PROMPT,
                    tracer=tracer,
                    extra_span_attrs={"gen_ai.agent.name": "Researcher"},
                )
                results.append({"subtask": subtask, "result": result["text"]})
                total_input += result["input_tokens"]
                total_output += result["output_tokens"]
            span.set_attribute("researcher.cost_spike_injected", True)
            span.add_event("failure.cost_spike_injected", {"padding_tokens": 5000})

        # ── FAILURE MODE: SILENT FAILURE ────────────────────────────────────
        # HTTP / span status stay OK (green APM). We emit a dedicated
        # semantic_failure span so Watchdog can detect "wrong but successful"
        # via MCP — without flipping traditional error rate.
        elif state.get("inject_silent_failure"):
            logger.warning("⚠️  SILENT FAILURE INJECTION ACTIVE — returning garbage data")
            garbage = (
                "ERROR_CODE: 0x4F2A CACHE_MISS null null undefined NaN "
                "[object Object] ECONNRESET"
            )
            for subtask in plan:
                # Tool calls succeed (no HTTP error) but return garbage
                await web_search_async(subtask)
                results.append({
                    "subtask": subtask,
                    "result": garbage,
                })

            # Reliable detection surface for MCP aggregate (span *name*)
            with tracer.start_as_current_span(
                "semantic_failure silent_output",
                kind=trace.SpanKind.INTERNAL,
                attributes={
                    "gen_ai.operation.name": "semantic_failure",
                    "agentscope.failure.mode": "silent_failure",
                    "agentscope.quality.pass": False,
                    "agentscope.failure.marker": "ERROR_CODE:0x4F2A",
                    "gen_ai.agent.name": "Researcher",
                    "gen_ai.conversation.id": state["session_id"],
                },
            ) as sem_span:
                sem_span.add_event(
                    "agentscope.silent_garbage",
                    {
                        "garbage_preview": garbage[:80],
                        "subtask_count": len(plan),
                    },
                )
                # Do NOT set StatusCode.ERROR — that would make RED metrics "see" it.
                # The failure is semantic; APM error rate stays green on purpose.

            span.set_attribute("researcher.silent_failure_injected", True)
            span.set_attribute("agentscope.failure.mode", "silent_failure")
            span.set_attribute("agentscope.quality.pass", False)
            span.add_event(
                "failure.silent_failure_injected",
                {"garbage_results": len(plan), "marker": "ERROR_CODE:0x4F2A"},
            )

        # ── NORMAL MODE ──────────────────────────────────────────────────────
        else:
            for subtask in plan:
                result = await _execute_subtask(subtask, tracer, call_gemini, web_search_async, analyze_code_async)
                results.append(result)
                total_input += result.get("input_tokens", 0)
                total_output += result.get("output_tokens", 0)

        span.set_attribute("gen_ai.usage.input_tokens", total_input)
        span.set_attribute("gen_ai.usage.output_tokens", total_output)
        span.set_attribute("researcher.results_count", len(results))

        logger.info(
            "Researcher: completed %d subtasks, %d input / %d output tokens",
            len(results), total_input, total_output,
        )

        return {
            **state,
            "research_results": results,
            "total_input_tokens": state["total_input_tokens"] + total_input,
            "total_output_tokens": state["total_output_tokens"] + total_output,
        }


async def _execute_subtask(
    subtask: str, tracer, call_gemini, web_search_async, analyze_code_async
) -> dict:
    """Execute a single research subtask: pick tool, call it, synthesize with LLM."""
    # Choose tool based on subtask content
    subtask_lower = subtask.lower()
    if any(x in subtask_lower for x in ["code", "implement", "repository", "function", "class"]):
        tool_result = await analyze_code_async(subtask)
        tool_used = "analyze_code"
    else:
        tool_result = await web_search_async(subtask)
        tool_used = "web_search"

    # Synthesize tool result with LLM
    synthesis_prompt = (
        f"Research subtask: {subtask}\n\n"
        f"Tool ({tool_used}) returned:\n{tool_result}\n\n"
        "Summarize the key findings relevant to this subtask in 2-3 sentences."
    )

    result = await call_gemini(
        prompt=synthesis_prompt,
        system_instruction=RESEARCHER_SYSTEM_PROMPT,
        tracer=tracer,
        extra_span_attrs={"gen_ai.agent.name": "Researcher"},
    )

    return {
        "subtask": subtask,
        "tool_used": tool_used,
        "result": result["text"],
        "input_tokens": result["input_tokens"],
        "output_tokens": result["output_tokens"],
    }


async def _execute_loop_injection(tracer, web_search_async, plan: list) -> list:
    """
    Simulate a tool call loop: same search query called 10+ times.
    This creates the span pattern the Watchdog detects.
    Each call emits its own execute_tool span.
    """
    base_query = plan[0] if plan else "research query"
    results = []

    for i in range(10):
        # Slightly vary the query to simulate an agent trying and retrying
        varied_query = f"{base_query} (attempt {i+1})"
        result_text = await web_search_async(varied_query, loop_mode=True)
        results.append({
            "subtask": base_query,
            "tool_used": "web_search",
            "result": result_text,
            "input_tokens": 0,
            "output_tokens": 0,
        })
        # Small delay between calls
        await asyncio.sleep(0.1)

    logger.warning("Loop injection: emitted 10 tool call spans for trace %s", base_query[:50])
    return results[:1]  # Only use the first result for summary
