#!/usr/bin/env python3
"""
Create all SigNoz dashboards, alerts, and saved views via MCP.
Run from agentscope/ with venv active:
  python scripts/create_signoz_resources.py
"""
import asyncio, os, sys, json
import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

API_KEY = os.environ.get("SIGNOZ_API_KEY", "")
MCP_URL = os.environ.get("SIGNOZ_MCP_URL", "http://localhost:8000/mcp")
_rid = 0

async def mcp(tool: str, args: dict) -> dict:
    global _rid
    _rid += 1
    payload = {"jsonrpc":"2.0","id":_rid,"method":"tools/call",
                "params":{"name":tool,"arguments":args}}
    headers = {"Content-Type":"application/json","SIGNOZ-API-KEY": API_KEY}
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(MCP_URL, json=payload, headers=headers)
        return r.json()

def ok(resp, name):
    if "error" in resp:
        print(f"  ❌ {name}: {resp['error']}")
        return False
    content = resp.get("result", {}).get("content", [])
    preview = content[0].get("text","")[:120] if content else "ok"
    print(f"  ✅ {name}: {preview}")
    return True

# ── Widget builders ──────────────────────────────────────────────────────────
def timeseries(title, query_builder, unit=""):
    return {
        "title": title, "description": "", "panelTypes": "graph",
        "queryData": {"queryType": "builder", "data": {"queryData": [query_builder]}},
        "nullZeroValues": "zero",
    }

def value_panel(title, query_builder):
    return {
        "title": title, "description": "", "panelTypes": "value",
        "queryData": {"queryType": "builder", "data": {"queryData": [query_builder]}},
    }

def table_panel(title, query_builder):
    return {
        "title": title, "description": "", "panelTypes": "table",
        "queryData": {"queryType": "builder", "data": {"queryData": [query_builder]}},
    }

# ── Trace query builder shortcuts ────────────────────────────────────────────
def trace_count_by(groupBy: list, filters="", name="A"):
    return {
        "name": name, "dataSource": "traces", "queryName": name,
        "aggregateOperator": "count", "aggregateAttribute": {"key":"","dataType":"","type":"","isColumn":False},
        "filters": {"items": _parse_filters(filters), "op": "AND"},
        "groupBy": [{"key":k,"dataType":"string","type":"tag","isColumn":False} for k in groupBy],
        "expression": name, "disabled": False,
    }

def trace_sum_by(attr: str, groupBy: list, filters="", name="A"):
    return {
        "name": name, "dataSource": "traces", "queryName": name,
        "aggregateOperator": "sum",
        "aggregateAttribute": {"key": attr, "dataType":"float64","type":"tag","isColumn":False},
        "filters": {"items": _parse_filters(filters), "op": "AND"},
        "groupBy": [{"key":k,"dataType":"string","type":"tag","isColumn":False} for k in groupBy],
        "expression": name, "disabled": False,
    }

def _parse_filters(s: str) -> list:
    if not s:
        return [{"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},
                 "op":"=","value":"agentscope"}]
    items = [{"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},
              "op":"=","value":"agentscope"}]
    return items


async def main():
    if not API_KEY:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))
        globals()["API_KEY"] = os.environ.get("SIGNOZ_API_KEY","")

    print("\n📊 Creating SigNoz Dashboards...")

    # ── Dashboard 1: Agent Health ─────────────────────────────────────────
    r = await mcp("signoz_create_dashboard", {
        "title": "AgentScope — Agent Health",
        "description": "Real-time agent operations, error rates, and latency",
        "tags": ["agentscope", "agents", "hackathon"],
        "widgets": [
            {
                "title": "Operations by Agent (count/min)",
                "description": "How many invoke_agent spans per minute per agent",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"count",
                            "aggregateAttribute":{"key":"","dataType":"","type":"","isColumn":False},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                                {"key":{"key":"gen_ai.operation.name","dataType":"string","type":"tag","isColumn":False},"op":"=","value":"invoke_agent"},
                            ],"op":"AND"},
                            "groupBy":[{"key":"gen_ai.agent.name","dataType":"string","type":"tag","isColumn":False}],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
            {
                "title": "Error Rate by Agent (%)",
                "description": "% of spans with has_error=true per agent",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"count",
                            "aggregateAttribute":{"key":"","dataType":"","type":"","isColumn":False},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                                {"key":{"key":"has_error","dataType":"bool","type":"tag","isColumn":True},"op":"=","value":"true"},
                            ],"op":"AND"},
                            "groupBy":[{"key":"gen_ai.agent.name","dataType":"string","type":"tag","isColumn":False}],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
            {
                "title": "Tool Calls per Trace",
                "description": "Count of execute_tool spans — spikes indicate loops",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"count",
                            "aggregateAttribute":{"key":"","dataType":"","type":"","isColumn":False},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                                {"key":{"key":"gen_ai.operation.name","dataType":"string","type":"tag","isColumn":False},"op":"=","value":"execute_tool"},
                            ],"op":"AND"},
                            "groupBy":[{"key":"gen_ai.tool.name","dataType":"string","type":"tag","isColumn":False}],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
            {
                "title": "Pipeline Duration (p99 ns)",
                "description": "End-to-end latency of invoke_workflow spans",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"p99",
                            "aggregateAttribute":{"key":"durationNano","dataType":"float64","type":"tag","isColumn":True},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                                {"key":{"key":"gen_ai.operation.name","dataType":"string","type":"tag","isColumn":False},"op":"=","value":"invoke_workflow"},
                            ],"op":"AND"},
                            "groupBy":[],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
        ],
        "searchContext": "create agent health observability dashboard for agentscope",
    })
    ok(r, "Dashboard: Agent Health")

    # ── Dashboard 2: Token Cost Tracker ──────────────────────────────────────
    r2 = await mcp("signoz_create_dashboard", {
        "title": "AgentScope — Token Cost Tracker",
        "description": "Token usage per session, per agent, and over time",
        "tags": ["agentscope", "tokens", "cost", "hackathon"],
        "widgets": [
            {
                "title": "Input Token Usage Over Time",
                "description": "Sum of gen_ai.usage.input_tokens per minute",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"sum",
                            "aggregateAttribute":{"key":"gen_ai.usage.input_tokens","dataType":"float64","type":"tag","isColumn":False},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                                {"key":{"key":"gen_ai.operation.name","dataType":"string","type":"tag","isColumn":False},"op":"=","value":"generate_content"},
                            ],"op":"AND"},
                            "groupBy":[],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
            {
                "title": "Tokens by Agent",
                "description": "Which agent consumes the most tokens",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"sum",
                            "aggregateAttribute":{"key":"gen_ai.usage.input_tokens","dataType":"float64","type":"tag","isColumn":False},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                            ],"op":"AND"},
                            "groupBy":[{"key":"gen_ai.agent.name","dataType":"string","type":"tag","isColumn":False}],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
            {
                "title": "Output Token Usage Over Time",
                "description": "Sum of gen_ai.usage.output_tokens per minute",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"sum",
                            "aggregateAttribute":{"key":"gen_ai.usage.output_tokens","dataType":"float64","type":"tag","isColumn":False},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                                {"key":{"key":"gen_ai.operation.name","dataType":"string","type":"tag","isColumn":False},"op":"=","value":"generate_content"},
                            ],"op":"AND"},
                            "groupBy":[],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
        ],
        "searchContext": "create token cost tracking dashboard for agentscope LLM usage",
    })
    ok(r2, "Dashboard: Token Cost Tracker")

    # ── Dashboard 3: Watchdog Monitor ────────────────────────────────────────
    r3 = await mcp("signoz_create_dashboard", {
        "title": "AgentScope — Watchdog Monitor",
        "description": "Recursive observability: Watchdog agent polls SigNoz via MCP and its own spans appear here",
        "tags": ["agentscope", "watchdog", "recursive", "hackathon"],
        "widgets": [
            {
                "title": "Watchdog Cycles (invoke_agent Watchdog spans)",
                "description": "Each dot = one 15s poll cycle where Watchdog queried SigNoz via MCP",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"count",
                            "aggregateAttribute":{"key":"","dataType":"","type":"","isColumn":False},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                                {"key":{"key":"gen_ai.agent.name","dataType":"string","type":"tag","isColumn":False},"op":"=","value":"Watchdog"},
                            ],"op":"AND"},
                            "groupBy":[],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
            {
                "title": "Watchdog Detector Calls (execute_tool spans)",
                "description": "loop_check, cost_check, error_check — each is a span emitted by Watchdog",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"count",
                            "aggregateAttribute":{"key":"","dataType":"","type":"","isColumn":False},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                                {"key":{"key":"gen_ai.tool.name","dataType":"string","type":"tag","isColumn":False},"op":"in","value":["signoz_loop_check","signoz_cost_check","signoz_error_check"]},
                            ],"op":"AND"},
                            "groupBy":[{"key":"gen_ai.tool.name","dataType":"string","type":"tag","isColumn":False}],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
            {
                "title": "All Agent Operations (Pipeline + Watchdog)",
                "description": "The recursive pattern: pipeline agents AND Watchdog in one view",
                "panelTypes": "graph",
                "query": {
                    "queryType": "builder",
                    "builder": {
                        "queryData": [{
                            "name":"A","dataSource":"traces","queryName":"A",
                            "aggregateOperator":"count",
                            "aggregateAttribute":{"key":"","dataType":"","type":"","isColumn":False},
                            "filters":{"items":[
                                {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                                {"key":{"key":"gen_ai.operation.name","dataType":"string","type":"tag","isColumn":False},"op":"in","value":["invoke_agent","invoke_workflow","execute_tool","generate_content"]},
                            ],"op":"AND"},
                            "groupBy":[{"key":"gen_ai.operation.name","dataType":"string","type":"tag","isColumn":False}],
                            "expression":"A","disabled":False,
                        }]
                    }
                },
                "nullZeroValues": "zero",
            },
        ],
        "searchContext": "create watchdog recursive observability dashboard for agentscope",
    })
    ok(r3, "Dashboard: Watchdog Monitor")

    print("\n🔔 Creating Alerts...")

    # ── Alert 1: High token burn ──────────────────────────────────────────────
    r4 = await mcp("signoz_create_alert", {
        "alert": "AgentScope — High Token Burn Rate",
        "alertType": "TRACES_BASED_ALERT",
        "ruleType": "threshold_rule",
        "description": "Fires when a session uses >5000 input tokens in 5 minutes — potential cost spike injection detected",
        "evalWindow": "5m0s",
        "frequency": "1m0s",
        "condition": {
            "compositeQuery": {
                "queryType": "builder",
                "builderQueries": {
                    "A": {
                        "dataSource": "traces",
                        "queryName": "A",
                        "aggregateOperator": "sum",
                        "aggregateAttribute": {"key":"gen_ai.usage.input_tokens","dataType":"float64","type":"tag","isColumn":False},
                        "filters": {"items":[
                            {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                        ],"op":"AND"},
                        "groupBy": [],
                        "expression": "A",
                        "disabled": False,
                    }
                },
                "queries": [
                    {
                        "name": "A",
                        "queryName": "A",
                        "query": "A"
                    }
                ],
                "builder": {
                    "queryData": [{
                        "dataSource": "traces",
                        "queryName": "A",
                        "aggregateOperator": "sum",
                        "aggregateAttribute": {"key":"gen_ai.usage.input_tokens","dataType":"float64","type":"tag","isColumn":False},
                        "filters": {"items":[
                            {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                        ],"op":"AND"},
                        "groupBy": [],
                        "expression": "A",
                        "disabled": False,
                    }]
                },
                "panelType": "graph",
            },
            "op": "1",
            "target": 5000,
            "targetUnit": "",
            "alertOnAbsent": False,
        },
        "labels": {"severity": "warning", "team": "agentscope", "type": "cost"},
        "annotations": {"summary": "Token burn rate exceeded 5000 tokens in 5min for agentscope"},
        "searchContext": "create high token burn rate alert for agentscope",
    })
    ok(r4, "Alert: High Token Burn Rate")

    # ── Alert 2: High error rate ──────────────────────────────────────────────
    r5 = await mcp("signoz_create_alert", {
        "alert": "AgentScope — Agent Error Spike",
        "alertType": "TRACES_BASED_ALERT",
        "ruleType": "threshold_rule",
        "description": "Fires when agentscope has >3 error spans in 5 minutes",
        "evalWindow": "5m0s",
        "frequency": "1m0s",
        "condition": {
            "compositeQuery": {
                "queryType": "builder",
                "builderQueries": {
                    "A": {
                        "dataSource": "traces",
                        "queryName": "A",
                        "aggregateOperator": "count",
                        "aggregateAttribute": {"key":"","dataType":"","type":"","isColumn":False},
                        "filters": {"items":[
                            {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                            {"key":{"key":"has_error","dataType":"bool","type":"tag","isColumn":True},"op":"=","value":"true"},
                        ],"op":"AND"},
                        "groupBy": [],
                        "expression": "A",
                        "disabled": False,
                    }
                },
                "queries": [
                    {
                        "name": "A",
                        "queryName": "A",
                        "query": "A"
                    }
                ],
                "builder": {
                    "queryData": [{
                        "dataSource": "traces",
                        "queryName": "A",
                        "aggregateOperator": "count",
                        "aggregateAttribute": {"key":"","dataType":"","type":"","isColumn":False},
                        "filters": {"items":[
                            {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                            {"key":{"key":"has_error","dataType":"bool","type":"tag","isColumn":True},"op":"=","value":"true"},
                        ],"op":"AND"},
                        "groupBy": [],
                        "expression": "A",
                        "disabled": False,
                    }]
                },
                "panelType": "graph",
            },
            "op": "1",
            "target": 3,
            "targetUnit": "",
            "alertOnAbsent": False,
        },
        "labels": {"severity": "critical", "team": "agentscope", "type": "error"},
        "annotations": {"summary": "AgentScope error cascade detected — more than 3 errors in 5 minutes"},
        "searchContext": "create error spike alert for agentscope agents",
    })
    ok(r5, "Alert: Agent Error Spike")

    # ── Alert 3: Absent data (service went offline) ──────────────────────────
    r6 = await mcp("signoz_create_alert", {
        "alert": "AgentScope — Service Absent",
        "alertType": "TRACES_BASED_ALERT",
        "ruleType": "threshold_rule",
        "description": "Fires when no spans arrive from agentscope for 5 minutes — service may be down",
        "evalWindow": "5m0s",
        "frequency": "2m0s",
        "condition": {
            "compositeQuery": {
                "queryType": "builder",
                "builderQueries": {
                    "A": {
                        "dataSource": "traces",
                        "queryName": "A",
                        "aggregateOperator": "count",
                        "aggregateAttribute": {"key":"","dataType":"","type":"","isColumn":False},
                        "filters": {"items":[
                            {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                        ],"op":"AND"},
                        "groupBy": [],
                        "expression": "A",
                        "disabled": False,
                    }
                },
                "queries": [
                    {
                        "name": "A",
                        "queryName": "A",
                        "query": "A"
                    }
                ],
                "builder": {
                    "queryData": [{
                        "dataSource": "traces",
                        "queryName": "A",
                        "aggregateOperator": "count",
                        "aggregateAttribute": {"key":"","dataType":"","type":"","isColumn":False},
                        "filters": {"items":[
                            {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                        ],"op":"AND"},
                        "groupBy": [],
                        "expression": "A",
                        "disabled": False,
                    }]
                },
                "panelType": "graph",
            },
            "op": "1",
            "target": 1,
            "targetUnit": "",
            "alertOnAbsent": True,
        },
        "labels": {"severity": "critical", "team": "agentscope", "type": "availability"},
        "annotations": {"summary": "No data from agentscope for 5 minutes — service may be offline"},
        "searchContext": "create absent data alert for agentscope service",
    })
    ok(r6, "Alert: Service Absent")

    print("\n👁 Creating Saved Views...")

    # ── View 1: Loop failures ────────────────────────────────────────────────
    r7 = await mcp("signoz_create_view", {
        "name": "AgentScope — Tool Call Loops",
        "category": "traces",
        "sourcePage": "traces",
        "compositeQuery": {
            "queryType": "builder",
            "builderQueries": {
                "A": {
                    "dataSource": "traces",
                    "queryName": "A",
                    "aggregateOperator": "count",
                    "aggregateAttribute": {"key":"","dataType":"","type":"","isColumn":False},
                    "filters": {"items":[
                        {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                        {"key":{"key":"gen_ai.operation.name","dataType":"string","type":"tag","isColumn":False},"op":"=","value":"execute_tool"},
                    ],"op":"AND"},
                    "groupBy": [{"key":"traceID","dataType":"string","type":"tag","isColumn":True}],
                    "expression": "A",
                    "disabled": False,
                }
            },
            "panelType": "graph",
        },
        "searchContext": "view traces where tools are called in loops",
        "tags": ["agentscope", "loops"],
    })
    ok(r7, "View: Tool Call Loops")

    # ── View 2: High-cost sessions ───────────────────────────────────────────
    r8 = await mcp("signoz_create_view", {
        "name": "AgentScope — High Token Sessions",
        "category": "traces",
        "sourcePage": "traces",
        "compositeQuery": {
            "queryType": "builder",
            "builderQueries": {
                "A": {
                    "dataSource": "traces",
                    "queryName": "A",
                    "aggregateOperator": "sum",
                    "aggregateAttribute": {"key":"gen_ai.usage.input_tokens","dataType":"float64","type":"tag","isColumn":False},
                    "filters": {"items":[
                        {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                        {"key":{"key":"gen_ai.operation.name","dataType":"string","type":"tag","isColumn":False},"op":"=","value":"generate_content"},
                    ],"op":"AND"},
                    "groupBy": [{"key":"traceID","dataType":"string","type":"tag","isColumn":True}],
                    "expression": "A",
                    "disabled": False,
                }
            },
            "panelType": "graph",
        },
        "searchContext": "view high token usage sessions in agentscope",
        "tags": ["agentscope", "cost"],
    })
    ok(r8, "View: High Token Sessions")

    # ── View 3: Watchdog spans only ──────────────────────────────────────────
    r9 = await mcp("signoz_create_view", {
        "name": "AgentScope — Watchdog Activity",
        "category": "traces",
        "sourcePage": "traces",
        "compositeQuery": {
            "queryType": "builder",
            "builderQueries": {
                "A": {
                    "dataSource": "traces",
                    "queryName": "A",
                    "aggregateOperator": "count",
                    "aggregateAttribute": {"key":"","dataType":"","type":"","isColumn":False},
                    "filters": {"items":[
                        {"key":{"key":"service.name","dataType":"string","type":"resource","isColumn":False},"op":"=","value":"agentscope"},
                        {"key":{"key":"gen_ai.agent.name","dataType":"string","type":"tag","isColumn":False},"op":"=","value":"Watchdog"},
                    ],"op":"AND"},
                    "groupBy": [],
                    "expression": "A",
                    "disabled": False,
                }
            },
            "panelType": "graph",
        },
        "searchContext": "view watchdog monitoring activity in agentscope",
        "tags": ["agentscope", "watchdog"],
    })
    ok(r9, "View: Watchdog Activity")

    print("\n✨ Done! Check SigNoz UI at http://localhost:8080")

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    API_KEY = os.environ.get("SIGNOZ_API_KEY","")
    asyncio.run(main())
