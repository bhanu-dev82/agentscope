"""
Cost guardian — detects high token usage sessions via SigNoz MCP.
"""
from __future__ import annotations

import logging

from opentelemetry import trace

from src.watchdog.mcp_client import SigNozMCPClient, extract_query_rows

logger = logging.getLogger("agentscope.watchdog.detectors")

# Input tokens on invoke_workflow / generate_content above this = spike
_TOKEN_THRESHOLD = 4000


async def detect_cost_spikes(mcp_client: SigNozMCPClient, tracer) -> list:
    """
    Sum gen_ai.usage.input_tokens per trace for workflow spans.
    Falls back to counting generate_content spans if token attrs are sparse.
    """
    otel_tracer = trace.get_tracer("agentscope")

    with otel_tracer.start_as_current_span(
        "execute_tool signoz_cost_check",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": "signoz_cost_check",
            "mcp.method.name": "tools/call",
            "mcp.tool.name": "signoz_aggregate_traces",
            "watchdog.detector": "cost_spike",
        },
    ) as span:
        findings = []

        # Primary: sum input tokens on invoke_workflow spans
        response = await mcp_client.aggregate_traces(
            service="agentscope",
            aggregation="sum",
            aggregateOn="attribute.gen_ai.usage.input_tokens",
            groupBy="traceID",
            filter="name CONTAINS 'invoke_workflow' OR name CONTAINS 'generate_content'",
            timeRange="30m",
            limit=50,
            searchContext="detect high token cost sessions in agentscope",
        )
        rows = extract_query_rows(response)
        span.set_attribute("watchdog.rows_scanned", len(rows))

        for row in rows:
            token_sum = _as_number(row.get("count") or row.get("value") or row.get("sum"))
            if token_sum is None or token_sum <= _TOKEN_THRESHOLD:
                continue
            trace_id = str(row.get("traceID") or row.get("trace_id") or "unknown")
            findings.append(
                {
                    "type": "cost_spike",
                    "trace_id": trace_id,
                    "description": (
                        f"Cost spike: session used ~{int(token_sum)} tokens "
                        f"(threshold: {_TOKEN_THRESHOLD})"
                    ),
                    "severity": "high",
                    "details": {"token_sum": token_sum},
                }
            )

        # Secondary signal: cost_spike injection pads prompt — look for very long
        # generate_content durations / large token attrs on Researcher spans via search
        if not findings:
            search = await mcp_client.search_traces(
                service="agentscope",
                filter="name CONTAINS 'generate_content'",
                timeRange="30m",
                limit=30,
                searchContext="scan generate_content spans for high token usage",
            )
            search_rows = extract_query_rows(search)
            # Group by trace_id and estimate from attributes if present
            by_trace: dict[str, float] = {}
            for row in search_rows:
                tid = str(row.get("trace_id") or row.get("traceID") or "")
                if not tid:
                    continue
                tokens = 0.0
                for k, v in row.items():
                    if "input_tokens" in str(k).lower() or "usage.input" in str(k).lower():
                        n = _as_number(v)
                        if n:
                            tokens += n
                # Heuristic: cost spike pads ~5k tokens → duration often higher;
                # also check span attribute maps if flattened
                if tokens:
                    by_trace[tid] = by_trace.get(tid, 0) + tokens

            for tid, total in by_trace.items():
                if total > _TOKEN_THRESHOLD:
                    findings.append(
                        {
                            "type": "cost_spike",
                            "trace_id": tid,
                            "description": (
                                f"Cost spike: session used ~{int(total)} input tokens "
                                f"(threshold: {_TOKEN_THRESHOLD})"
                            ),
                            "severity": "high",
                            "details": {"token_sum": total, "source": "search_traces"},
                        }
                    )

        span.set_attribute("watchdog.cost_spikes_found", len(findings))
        if findings:
            logger.warning("COST SPIKE DETECTED: %d sessions", len(findings))
        else:
            logger.debug("Cost check: no spikes found (scanned %d rows)", len(rows))

        return findings


def _as_number(val) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None
