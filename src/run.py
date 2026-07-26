"""
Process entrypoint — starts FastAPI + Watchdog in the same event loop.
"""
import asyncio
import logging
import sys

# OTel MUST be initialized first — imported via api.main
import src.api.main as _api_module  # noqa: F401 — triggers init_telemetry()

import uvicorn
from src.api.main import app, interventions, watchdog_status
from src.watchdog.agent import Watchdog

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("agentscope.run")


async def main():
    watchdog = Watchdog(
        interventions_store=interventions,
        poll_interval=10,  # faster for demo responsiveness
        status_store=watchdog_status,
    )

    watchdog_task = asyncio.create_task(watchdog.run(), name="watchdog")
    logger.info("Watchdog task started (poll every 10s)")

    config = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=8888,
        log_level="info",
        access_log=True,
    )
    server = uvicorn.Server(config)

    try:
        await server.serve()
    finally:
        watchdog_task.cancel()
        try:
            await watchdog_task
        except asyncio.CancelledError:
            pass
        logger.info("AgentScope shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())
