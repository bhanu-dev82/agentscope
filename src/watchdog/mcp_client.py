"""
SigNoz MCP HTTP client.
JSON-RPC 2.0 over HTTP POST to http://localhost:8000/mcp
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

logger = logging.getLogger("agentscope.watchdog.mcp")


class SigNozMCPClient:
    def __init__(self):
        self.base_url = os.getenv("SIGNOZ_MCP_URL", "http://localhost:8000/mcp")
        self.api_key = os.getenv("SIGNOZ_API_KEY", "")
        self._request_id = 0
        self._session_id: str | None = None

    @property
    def _headers(self) -> dict:
        h = {
            "Content-Type": "application/json",
            "SIGNOZ-API-KEY": self.api_key,
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            h["Mcp-Session-Id"] = self._session_id
        return h

    async def _call(self, tool_name: str, arguments: dict | None = None) -> dict:
        self._request_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments or {},
            },
        }
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(self.base_url, json=payload, headers=self._headers)
                if "Mcp-Session-Id" in resp.headers:
                    self._session_id = resp.headers["Mcp-Session-Id"]
                resp.raise_for_status()
                data = resp.json()
                if "error" in data:
                    logger.warning("MCP error from %s: %s", tool_name, data["error"])
                # Surface tool-level isError as error for callers
                result = data.get("result") or {}
                if isinstance(result, dict) and result.get("isError"):
                    text = ""
                    for item in result.get("content") or []:
                        if isinstance(item, dict) and item.get("text"):
                            text = item["text"]
                            break
                    logger.warning("MCP tool %s returned isError: %s", tool_name, text[:300])
                return data
        except httpx.HTTPStatusError as e:
            logger.error("MCP HTTP error: %s %s", e.response.status_code, e.response.text[:200])
            return {"error": f"HTTP {e.response.status_code}"}
        except Exception as e:
            logger.error("MCP call failed (%s): %s", tool_name, e)
            return {"error": str(e)}

    async def initialize(self) -> bool:
        """Send MCP initialize handshake."""
        payload = {
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "agentscope-watchdog", "version": "1.0.0"},
            },
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(self.base_url, json=payload, headers=self._headers)
                if "Mcp-Session-Id" in resp.headers:
                    self._session_id = resp.headers["Mcp-Session-Id"]
                    logger.info("MCP session initialized: %s", self._session_id)
                return resp.status_code < 400
        except Exception as e:
            logger.warning("MCP initialize failed (continuing): %s", e)
            return False

    async def test_connection(self) -> dict:
        """Test MCP connection by listing services."""
        return await self._call("signoz_list_services", {"timeRange": "1h"})

    async def list_tools(self) -> dict:
        """List available MCP tools."""
        self._request_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": "tools/list",
            "params": {},
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(self.base_url, json=payload, headers=self._headers)
                resp.raise_for_status()
                return resp.json()
        except Exception as e:
            return {"error": str(e)}

    async def aggregate_traces(self, **kwargs) -> dict:
        return await self._call("signoz_aggregate_traces", kwargs)

    async def search_traces(self, **kwargs) -> dict:
        return await self._call("signoz_search_traces", kwargs)

    async def get_trace_details(self, trace_id: str, **kwargs) -> dict:
        args = {"traceId": trace_id, "includeSpans": True, **kwargs}
        return await self._call("signoz_get_trace_details", args)


def extract_query_rows(mcp_response: dict) -> list[dict[str, Any]]:
    """
    Parse SigNoz MCP tool responses into a list of row dicts.

    Handles the scalar aggregate format:
      data.data.results[0] = { columns: [{name}], data: [[...], ...] }

    Also handles list-of-dicts, search_traces rows, and plain text.
    """
    if not mcp_response or "error" in mcp_response:
        return []

    try:
        result = mcp_response.get("result", {})
        if not isinstance(result, dict):
            return []
        if result.get("isError"):
            return []

        # Prefer structuredContent when present
        structured = result.get("structuredContent")
        if structured is not None:
            rows = _rows_from_payload(structured)
            if rows:
                return rows

        content = result.get("content") or []
        for item in content:
            text = item.get("text", "") if isinstance(item, dict) else str(item)
            if not text or not text.strip():
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                if text.strip() not in ("[]", "null", ""):
                    return [{"raw": text}]
                continue
            rows = _rows_from_payload(parsed)
            if rows:
                return rows
        return []
    except Exception as e:
        logger.warning("Failed to parse MCP response: %s", e)
        return []


def _rows_from_payload(parsed: Any) -> list[dict[str, Any]]:
    """Normalize various SigNoz payload shapes into list[dict]."""
    if parsed is None:
        return []

    if isinstance(parsed, list):
        if not parsed:
            return []
        if isinstance(parsed[0], dict):
            return parsed
        # bare list of scalars — not useful alone
        return []

    if not isinstance(parsed, dict):
        return []

    # Direct data list
    if isinstance(parsed.get("data"), list):
        data = parsed["data"]
        if data and isinstance(data[0], dict):
            return data

    # search_traces shape: {data: {data: {results: [{rows: [{data: {...}}]}]}}}
    try:
        nested = parsed
        for key in ("data", "data", "results"):
            if isinstance(nested, dict) and key in nested:
                nested = nested[key]
            elif isinstance(nested, dict) and "data" in nested:
                nested = nested["data"]
        if isinstance(nested, list) and nested:
            first = nested[0]
            if isinstance(first, dict) and "rows" in first:
                out = []
                for row in first["rows"]:
                    if isinstance(row, dict) and "data" in row:
                        out.append(row["data"])
                    elif isinstance(row, dict):
                        out.append(row)
                return out
    except Exception:
        pass

    # scalar aggregate: status/data/data/results[0].columns + .data
    results = _find_scalar_results(parsed)
    if results:
        return _columnar_to_rows(results)

    # list_services style: {data: [{serviceName: ...}]}
    if "data" in parsed and isinstance(parsed["data"], list):
        return [x for x in parsed["data"] if isinstance(x, dict)]

    # single object fallback
    if any(k in parsed for k in ("traceID", "trace_id", "count", "value", "serviceName")):
        return [parsed]

    return []


def _find_scalar_results(parsed: dict) -> list | None:
    """Locate results[] that contain columns + data arrays."""
    # Common path: data.data.results or data.results
    candidates = []
    if isinstance(parsed.get("data"), dict):
        d = parsed["data"]
        if isinstance(d.get("data"), dict) and "results" in d["data"]:
            candidates.append(d["data"]["results"])
        if "results" in d:
            candidates.append(d["results"])
    if "results" in parsed:
        candidates.append(parsed["results"])

    for results in candidates:
        if isinstance(results, list) and results:
            first = results[0]
            if isinstance(first, dict) and "columns" in first and "data" in first:
                return results
    return None


def _columnar_to_rows(results: list) -> list[dict[str, Any]]:
    """Convert SigNoz columnar aggregate results into list of dicts."""
    rows: list[dict[str, Any]] = []
    for result in results:
        if not isinstance(result, dict):
            continue
        columns = result.get("columns") or []
        data = result.get("data") or []
        col_names = []
        for col in columns:
            if isinstance(col, dict):
                name = col.get("name") or ""
                # Map aggregation column to "count" / "value"
                if name.startswith("__result") or col.get("columnType") == "aggregation":
                    col_names.append("count")
                else:
                    col_names.append(name)
            else:
                col_names.append(str(col))

        for entry in data:
            if not isinstance(entry, (list, tuple)):
                continue
            row: dict[str, Any] = {}
            for i, val in enumerate(entry):
                key = col_names[i] if i < len(col_names) else f"col_{i}"
                # Prefer first aggregation key name; if duplicate "count", last wins is fine
                row[key] = val
            # Aliases for convenience
            if "traceID" in row and "trace_id" not in row:
                row["trace_id"] = row["traceID"]
            if "count" in row and "value" not in row:
                row["value"] = row["count"]
            rows.append(row)
    return rows
