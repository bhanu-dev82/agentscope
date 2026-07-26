"""
Loop detector — finds traces where the same tool is called >5 times.

Uses signoz_aggregate_traces via MCP and parses the columnar scalar response.
"""
from __future__ import annotations

import logging
import re

from opentelemetry import trace

from src.watchdog.mcp_client import SigNozMCPClient, extract_query_rows

logger = logging.getLogger("agentscope.watchdog.detectors")

# Watchdog's own tool spans must not trigger loop alerts
_WATCHDOG_TOOLS = {
    "signoz_loop_check",
    "signoz_cost_check",
    "signoz_error_check",
    "signoz_silent_check",
}

_LOOP_THRESHOLD = 5


async def detect_loops(mcp_client: SigNozMCPClient, tracer) -> list:
    """
    Detect tool-call loops by counting execute_tool spans per (trace, name).
    """
    otel_tracer = trace.get_tracer("agentscope")

    with otel_tracer.start_as_current_span(
        "execute_tool signoz_loop_check",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": "signoz_loop_check",
            "mcp.method.name": "tools/call",
            "mcp.tool.name": "signoz_aggregate_traces",
            "watchdog.detector": "loop",
        },
    ) as span:
        # Group by trace + span name — reliable even when gen_ai attrs lag in indexes
        response = await mcp_client.aggregate_traces(
            service="agentscope",
            aggregation="count",
            groupBy="traceID, name",
            filter="name CONTAINS 'execute_tool'",
            timeRange="30m",
            limit=100,
            searchContext="detect tool call loops: same execute_tool span repeated in one trace",
        )

        findings = []
        rows = extract_query_rows(response)
        span.set_attribute("watchdog.rows_scanned", len(rows))

        for row in rows:
            count = _as_number(row.get("count") or row.get("value"))
            if count is None or count <= _LOOP_THRESHOLD:
                continue

            name = str(row.get("name") or row.get("span_name") or "")
            tool = _tool_from_name(name, row)
            if tool in _WATCHDOG_TOOLS:
                continue
            # Only flag real pipeline tools (web_search, analyze_code, etc.)
            if name and not name.startswith("execute_tool"):
                continue

            trace_id = str(
                row.get("traceID") or row.get("trace_id") or row.get("TraceId") or "unknown"
            )
            findings.append(
                {
                    "type": "loop",
                    "trace_id": trace_id,
                    "description": (
                        f"Loop detected: tool '{tool}' called {int(count)} times "
                        f"in a single trace (threshold: {_LOOP_THRESHOLD})"
                    ),
                    "severity": "high",
                    "details": {
                        "tool": tool,
                        "call_count": int(count),
                        "span_name": name,
                    },
                }
            )

        span.set_attribute("watchdog.loops_found", len(findings))
        if findings:
            logger.warning("LOOP DETECTED: %d findings", len(findings))
            for f in findings:
                logger.warning("  → %s", f["description"])
        else:
            logger.debug("Loop check: no loops found (scanned %d rows)", len(rows))

        return findings


def _tool_from_name(name: str, row: dict) -> str:
    """Extract tool name from span name or attributes."""
    for key in ("gen_ai.tool.name", "attribute.gen_ai.tool.name", "tool"):
        if row.get(key):
            return str(row[key])
    # "execute_tool web_search" → web_search
    m = re.match(r"execute_tool\s+(.+)", name or "")
    if m:
        return m.group(1).strip()
    return name or "unknown"


def _as_number(val) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None
