"""
Watchdog meta-agent — polls SigNoz via MCP every 15s, runs detectors,
emits its own OTel spans (recursive observability).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from opentelemetry import trace

from src.watchdog.actions import execute_action
from src.watchdog.detectors.cost_guardian import detect_cost_spikes
from src.watchdog.detectors.error_cascade import detect_error_cascades
from src.watchdog.detectors.loop_detector import detect_loops
from src.watchdog.detectors.silent_failure import detect_silent_failures
from src.watchdog.mcp_client import SigNozMCPClient

logger = logging.getLogger("agentscope.watchdog")


class Watchdog:
    def __init__(
        self,
        interventions_store: list,
        poll_interval: int = 15,
        status_store: dict | None = None,
    ):
        self.mcp = SigNozMCPClient()
        self.tracer = trace.get_tracer("agentscope")
        self.interventions = interventions_store
        self.poll_interval = poll_interval
        self.status = status_store if status_store is not None else {}
        self._cycle_count = 0
        self._total_findings = 0
        # Dedup: (type, trace_id) already alerted
        self._seen: set[tuple[str, str]] = set()

    async def run(self):
        """Main watchdog loop. Runs forever."""
        logger.info("Watchdog starting — initializing MCP session...")
        self.status.update(
            {
                "running": True,
                "mcp_ok": False,
                "cycle_count": 0,
                "last_cycle_at": None,
                "last_error": None,
                "poll_interval_s": self.poll_interval,
            }
        )

        ok = await self.mcp.initialize()
        logger.info("MCP initialized: %s", ok)

        conn = await self.mcp.test_connection()
        mcp_ok = "error" not in conn and not (conn.get("result") or {}).get("isError")
        self.status["mcp_ok"] = mcp_ok
        logger.info("MCP test_connection ok=%s: %s", mcp_ok, str(conn)[:200])

        logger.info(
            "Watchdog running — polling every %ds for loops, cost spikes, and error cascades",
            self.poll_interval,
        )

        while True:
            try:
                await self._poll_cycle()
                self.status["last_error"] = None
            except asyncio.CancelledError:
                logger.info("Watchdog cancelled")
                self.status["running"] = False
                return
            except Exception as e:
                logger.error("Watchdog cycle error: %s", e, exc_info=True)
                self.status["last_error"] = str(e)

            await asyncio.sleep(self.poll_interval)

    async def _poll_cycle(self):
        """One poll cycle — runs all detectors and records new findings."""
        self._cycle_count += 1
        self.status["cycle_count"] = self._cycle_count
        self.status["last_cycle_at"] = datetime.now(timezone.utc).isoformat()

        with self.tracer.start_as_current_span(
            "invoke_agent Watchdog",
            kind=trace.SpanKind.INTERNAL,
            attributes={
                "gen_ai.operation.name": "invoke_agent",
                "gen_ai.agent.name": "Watchdog",
                "gen_ai.agent.description": "Monitors pipeline health via SigNoz MCP",
                "gen_ai.provider.name": "gcp.gemini",
                "watchdog.cycle_number": self._cycle_count,
                "watchdog.poll_interval_s": self.poll_interval,
            },
        ) as span:
            findings = []
            findings += await detect_loops(self.mcp, self.tracer)
            findings += await detect_cost_spikes(self.mcp, self.tracer)
            findings += await detect_error_cascades(self.mcp, self.tracer)
            findings += await detect_silent_failures(self.mcp, self.tracer)

            new_findings = []
            for finding in findings:
                key = (finding["type"], str(finding.get("trace_id") or "unknown"))
                if key in self._seen:
                    continue
                self._seen.add(key)
                new_findings.append(finding)

            span.set_attribute("watchdog.findings_count", len(findings))
            span.set_attribute("watchdog.new_findings_count", len(new_findings))
            span.set_attribute(
                "watchdog.total_findings_lifetime",
                self._total_findings + len(new_findings),
            )
            self.status["mcp_ok"] = True
            self.status["last_findings"] = len(new_findings)

            for finding in new_findings:
                self._total_findings += 1
                # Closed loop: detect → act (log always, webhook if configured)
                action_result = await execute_action(finding)
                action_label = action_result.get("action", "logged_critical")

                intervention = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": finding["type"],
                    "description": finding["description"],
                    "severity": finding.get("severity", "medium"),
                    "action": action_label,
                    "action_steps": action_result.get("steps") or [],
                    "trace_id": finding.get("trace_id", ""),
                    "cycle": self._cycle_count,
                    "details": finding.get("details") or {},
                }
                self.interventions.append(intervention)
                # Cap store size
                if len(self.interventions) > 200:
                    del self.interventions[:-100]

                span.add_event(
                    "watchdog.intervention",
                    attributes={
                        "watchdog.finding_type": finding["type"],
                        "watchdog.severity": finding.get("severity", "medium"),
                        "watchdog.trace_id": finding.get("trace_id", ""),
                        "watchdog.action": action_label,
                    },
                )
                logger.warning(
                    "WATCHDOG INTERVENTION #%d [%s]: %s",
                    self._total_findings,
                    action_label,
                    finding["description"],
                )

            if self._cycle_count % 10 == 0:
                logger.info(
                    "Watchdog cycle %d complete — %d total findings, %d stored interventions",
                    self._cycle_count,
                    self._total_findings,
                    len(self.interventions),
                )
