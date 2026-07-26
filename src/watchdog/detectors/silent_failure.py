"""
Silent failure detector — finds traces where the pipeline emitted a
semantic_failure span (garbage tool output, HTTP still 200 / no span error).

Detection is by reliable span *name* (same strategy as loop detector), not
HTTP error flags — that is the whole point of the demo.
"""
from __future__ import annotations

import logging

from opentelemetry import trace

from src.watchdog.mcp_client import SigNozMCPClient, extract_query_rows

logger = logging.getLogger("agentscope.watchdog.detectors")

_SEMANTIC_SPAN_PREFIX = "semantic_failure"


async def detect_silent_failures(mcp_client: SigNozMCPClient, tracer) -> list:
    """Find traces that contain at least one semantic_failure span."""
    otel_tracer = trace.get_tracer("agentscope")

    with otel_tracer.start_as_current_span(
        "execute_tool signoz_silent_check",
        kind=trace.SpanKind.INTERNAL,
        attributes={
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": "signoz_silent_check",
            "mcp.method.name": "tools/call",
            "mcp.tool.name": "signoz_aggregate_traces",
            "watchdog.detector": "silent_failure",
        },
    ) as span:
        findings = []

        response = await mcp_client.aggregate_traces(
            service="agentscope",
            aggregation="count",
            groupBy="traceID, name",
            filter="name CONTAINS 'semantic_failure'",
            timeRange="30m",
            limit=50,
            searchContext=(
                "detect silent semantic failures: agent returned garbage "
                "while HTTP/error rate stayed green"
            ),
        )
        rows = extract_query_rows(response)
        span.set_attribute("watchdog.rows_scanned", len(rows))

        if not rows:
            search = await mcp_client.search_traces(
                service="agentscope",
                filter="name CONTAINS 'semantic_failure'",
                timeRange="30m",
                limit=30,
                searchContext="search semantic_failure spans",
            )
            rows = extract_query_rows(search)
            span.set_attribute("watchdog.fallback_search_rows", len(rows))

        seen_traces: set[str] = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            # Skip unparsed text blobs
            if set(row.keys()) == {"raw"}:
                continue

            name = str(row.get("name") or row.get("span_name") or row.get("Name") or "")
            trace_id = str(
                row.get("traceID")
                or row.get("trace_id")
                or row.get("TraceId")
                or ""
            ).strip()
            count = _as_number(row.get("count") or row.get("value"))

            # Must have a real hex-ish trace id (not empty/unknown)
            if not trace_id or trace_id.lower() in ("unknown", "none", "null", ""):
                continue
            if len(trace_id) < 8:
                continue

            # Prefer rows that clearly mention our span; aggregate filter already scopes
            if name and _SEMANTIC_SPAN_PREFIX not in name and "silent" not in name.lower():
                # Allow if aggregate returned count without name column edge-case
                if count is None or count <= 0:
                    continue

            if count is not None and count <= 0:
                continue

            if trace_id in seen_traces:
                continue
            seen_traces.add(trace_id)

            c = int(count) if count is not None else 1
            findings.append(
                {
                    "type": "silent_failure",
                    "trace_id": trace_id,
                    "description": (
                        "Silent failure: pipeline completed with HTTP-success "
                        f"but emitted semantic_failure span(s) "
                        f"(count≈{c}) — garbage tool output, green APM"
                    ),
                    "severity": "high",
                    "details": {
                        "span_name": name or "semantic_failure silent_output",
                        "count": c,
                        "mode": "semantic_garbage",
                    },
                }
            )

        span.set_attribute("watchdog.silent_failures_found", len(findings))
        if findings:
            logger.warning("SILENT FAILURE DETECTED: %d traces", len(findings))
            for f in findings:
                logger.warning("  → %s", f["description"])
        else:
            logger.debug("Silent check: none found (scanned %d rows)", len(rows))

        return findings


def _as_number(val) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None
