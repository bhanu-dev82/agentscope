"""
Error cascade detector — finds traces with multiple error spans via SigNoz MCP.
"""
from __future__ import annotations

import logging

from opentelemetry import trace

from src.watchdog.mcp_client import SigNozMCPClient, extract_query_rows

logger = logging.getLogger("agentscope.watchdog.detectors")

_ERROR_THRESHOLD = 2


async def detect_error_cascades(mcp_client: SigNozMCPClient, tracer) -> list:
    """Find traces with more than 2 error spans in the last 30 minutes."""
    otel_tracer = trace.get_tracer("agentscope")

    with otel_tracer.start_as_current_span(
        "execute_tool signoz_error_check",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": "signoz_error_check",
            "mcp.method.name": "tools/call",
            "mcp.tool.name": "signoz_aggregate_traces",
            "watchdog.detector": "error_cascade",
        },
    ) as span:
        response = await mcp_client.aggregate_traces(
            service="agentscope",
            aggregation="count",
            groupBy="traceID",
            error=True,
            timeRange="30m",
            limit=50,
            searchContext="detect error cascades in agentscope traces",
        )

        findings = []
        rows = extract_query_rows(response)
        span.set_attribute("watchdog.rows_scanned", len(rows))

        for row in rows:
            error_count = _as_number(row.get("count") or row.get("value"))
            if error_count is None or error_count <= _ERROR_THRESHOLD:
                continue
            trace_id = str(row.get("traceID") or row.get("trace_id") or "unknown")
            findings.append(
                {
                    "type": "error_cascade",
                    "trace_id": trace_id,
                    "description": (
                        f"Error cascade: {int(error_count)} error spans in one trace "
                        f"(threshold: {_ERROR_THRESHOLD})"
                    ),
                    "severity": "critical",
                    "details": {"error_count": int(error_count)},
                }
            )

        span.set_attribute("watchdog.error_cascades_found", len(findings))
        if findings:
            logger.warning("ERROR CASCADE DETECTED: %d traces", len(findings))
        else:
            logger.debug("Error check: no cascades found (scanned %d rows)", len(rows))

        return findings


def _as_number(val) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None
