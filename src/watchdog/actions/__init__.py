"""
Watchdog actions — closed-loop responses after a finding is confirmed.

Keep this minimal and demo-reliable: always log critically, optionally
POST a webhook, and always record an action result on the intervention.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

import httpx

logger = logging.getLogger("agentscope.watchdog.actions")


async def execute_action(finding: dict[str, Any]) -> dict[str, Any]:
    """
    Run the response path for one finding.

    Returns a small dict describing what was done (shown in UI + OTel event).
    """
    ftype = finding.get("type", "unknown")
    trace_id = str(finding.get("trace_id") or "")
    severity = finding.get("severity", "medium")
    description = finding.get("description", "")

    steps: list[str] = []

    # 1) Always: structured critical log (operators / log drain / SigNoz logs)
    logger.critical(
        "WATCHDOG_ACTION type=%s severity=%s trace_id=%s detail=%s",
        ftype,
        severity,
        trace_id,
        description,
    )
    steps.append("critical_log")

    # 2) Optional webhook (Slack-compatible JSON if URL set)
    webhook_url = (os.getenv("WATCHDOG_WEBHOOK_URL") or "").strip()
    webhook_ok = None
    if webhook_url:
        payload = {
            "text": (
                f"[AgentScope Watchdog] {ftype} ({severity})\n"
                f"{description}\n"
                f"trace_id={trace_id}"
            ),
            "type": ftype,
            "severity": severity,
            "trace_id": trace_id,
            "description": description,
            "source": "agentscope-watchdog",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(webhook_url, json=payload)
                webhook_ok = resp.status_code < 400
                steps.append(f"webhook_{'ok' if webhook_ok else 'fail'}")
                if not webhook_ok:
                    logger.warning(
                        "Watchdog webhook HTTP %s: %s",
                        resp.status_code,
                        resp.text[:200],
                    )
        except Exception as e:
            webhook_ok = False
            steps.append("webhook_error")
            logger.warning("Watchdog webhook failed: %s", e)
    else:
        steps.append("webhook_skipped")

    # 3) Demo-visible action label
    action_label = (
        "logged+webhook" if webhook_url and webhook_ok
        else "logged_critical"
    )

    return {
        "action": action_label,
        "steps": steps,
        "webhook_configured": bool(webhook_url),
        "webhook_ok": webhook_ok,
        "acted_at": datetime.now(timezone.utc).isoformat(),
    }
