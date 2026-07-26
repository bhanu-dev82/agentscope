"""
Gemini wrapper with OTel generate_content CLIENT spans, retry, and token extraction.
"""
import asyncio
import os
import logging
import time
import random

from opentelemetry import trace, metrics

logger = logging.getLogger("agentscope.llm")

MODEL_NAME = "gemini-3.1-flash-lite"
_llm_instance = None


def get_llm():
    """Return a singleton ChatGoogleGenerativeAI instance."""
    global _llm_instance
    if _llm_instance is None:
        from langchain_google_genai import ChatGoogleGenerativeAI
        _llm_instance = ChatGoogleGenerativeAI(
            model=MODEL_NAME,
            google_api_key=os.getenv("GEMINI_API_KEY"),
            temperature=0,
            max_retries=3,
        )
    return _llm_instance


async def call_gemini(
    prompt: str,
    system_instruction: str = None,
    tracer: trace.Tracer = None,
    token_histogram=None,
    duration_histogram=None,
    extra_span_attrs: dict = None,
) -> dict:
    """
    Call Gemini with a generate_content CLIENT span.

    Returns:
        {"text": str, "input_tokens": int, "output_tokens": int}
    """
    if tracer is None:
        tracer = trace.get_tracer("agentscope")

    span_attrs = {
        "gen_ai.operation.name": "generate_content",
        "gen_ai.request.model": MODEL_NAME,
        "gen_ai.provider.name": "gcp.gemini",
        "server.address": "generativelanguage.googleapis.com",
        "server.port": 443,
    }
    if extra_span_attrs:
        span_attrs.update(extra_span_attrs)

    with tracer.start_as_current_span(
        f"generate_content {MODEL_NAME}",
        kind=trace.SpanKind.CLIENT,
        attributes=span_attrs,
    ) as span:
        start = time.perf_counter()
        try:
            llm = get_llm()

            # Build messages
            from langchain_core.messages import SystemMessage, HumanMessage
            messages = []
            if system_instruction:
                messages.append(SystemMessage(content=system_instruction))
            messages.append(HumanMessage(content=prompt))

            response = await _call_with_retry(llm, messages)
            duration = time.perf_counter() - start

            # Extract token usage
            input_tokens = 0
            output_tokens = 0
            if hasattr(response, "usage_metadata") and response.usage_metadata:
                input_tokens = response.usage_metadata.get("input_tokens", 0)
                output_tokens = response.usage_metadata.get("output_tokens", 0)

            span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
            span.set_attribute("gen_ai.usage.output_tokens", output_tokens)
            span.set_attribute("gen_ai.response.finish_reasons", ["stop"])

            # Record metrics
            if token_histogram:
                token_histogram.record(input_tokens, {
                    "gen_ai.token.type": "input",
                    "gen_ai.operation.name": "generate_content",
                    "gen_ai.provider.name": "gcp.gemini",
                    "gen_ai.request.model": MODEL_NAME,
                })
                token_histogram.record(output_tokens, {
                    "gen_ai.token.type": "output",
                    "gen_ai.operation.name": "generate_content",
                    "gen_ai.provider.name": "gcp.gemini",
                    "gen_ai.request.model": MODEL_NAME,
                })
            if duration_histogram:
                duration_histogram.record(duration, {
                    "gen_ai.operation.name": "generate_content",
                    "gen_ai.provider.name": "gcp.gemini",
                    "gen_ai.request.model": MODEL_NAME,
                })

            content = response.content if hasattr(response, "content") else str(response)
            # Normalize: LangChain can return list of content parts
            if isinstance(content, list):
                text = " ".join(
                    p.get("text", str(p)) if isinstance(p, dict) else str(p)
                    for p in content
                )
            else:
                text = str(content)
            logger.debug(
                "Gemini call: %d input / %d output tokens, %.2fs",
                input_tokens, output_tokens, duration,
            )
            return {"text": text, "input_tokens": input_tokens, "output_tokens": output_tokens}

        except Exception as e:
            span.set_attribute("error.type", type(e).__name__)
            span.set_status(trace.StatusCode.ERROR, str(e))
            logger.error("Gemini call failed: %s", e)
            raise


async def _call_with_retry(llm, messages, max_retries: int = 3):
    """Exponential backoff retry for rate limit errors."""
    for attempt in range(max_retries):
        try:
            return await llm.ainvoke(messages)
        except Exception as e:
            err = str(e)
            if any(x in err for x in ["429", "RESOURCE_EXHAUSTED", "quota"]):
                wait = (2 ** attempt) + random.uniform(0, 1)
                logger.warning("Rate limited (attempt %d/%d), waiting %.1fs", attempt + 1, max_retries, wait)
                await asyncio.sleep(wait)
            else:
                raise
    raise RuntimeError(f"Gemini rate limit exceeded after {max_retries} retries")
