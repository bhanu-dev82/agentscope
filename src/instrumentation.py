"""
OTel bootstrap — MUST be imported and init_telemetry() called
BEFORE any langchain/langgraph imports.
"""
import os
import logging
import logging.handlers

from dotenv import load_dotenv

load_dotenv()

from opentelemetry import trace, metrics
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry._logs import set_logger_provider
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.sdk._logs._internal import LoggingHandler
from openinference.instrumentation.langchain import LangChainInstrumentor

OTEL_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
SERVICE_NAME = "agentscope"

_initialized = False
_tracer = None
_meter = None
_token_histogram = None
_duration_histogram = None


def init_telemetry():
    global _initialized, _tracer, _meter, _token_histogram, _duration_histogram

    if _initialized:
        return _tracer, _meter, _token_histogram, _duration_histogram

    resource = Resource.create({
        "service.name": SERVICE_NAME,
        "service.version": "1.0.0",
        "deployment.environment": "hackathon",
    })

    # ── TRACES ──────────────────────────────────────────────────────────────
    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=OTEL_ENDPOINT, insecure=True))
    )
    trace.set_tracer_provider(tracer_provider)

    # ── METRICS ─────────────────────────────────────────────────────────────
    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=OTEL_ENDPOINT, insecure=True),
        export_interval_millis=10_000,
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)

    # ── LOGS ────────────────────────────────────────────────────────────────
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter(endpoint=OTEL_ENDPOINT, insecure=True))
    )
    set_logger_provider(logger_provider)

    # Bridge Python stdlib logging → OTel logs
    otel_handler = LoggingHandler(level=logging.DEBUG, logger_provider=logger_provider)
    logging.getLogger("agentscope").addHandler(otel_handler)
    logging.getLogger("agentscope").setLevel(logging.DEBUG)

    # Also log to stdout
    stdout_handler = logging.StreamHandler()
    stdout_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger("agentscope").addHandler(stdout_handler)

    # ── AUTO-INSTRUMENT LangChain / LangGraph ────────────────────────────
    LangChainInstrumentor().instrument()

    # ── GLOBAL INSTRUMENTS ──────────────────────────────────────────────────
    _tracer = trace.get_tracer("agentscope")
    _meter = metrics.get_meter("agentscope")

    _token_histogram = _meter.create_histogram(
        "gen_ai.client.token.usage",
        unit="{token}",
        description="Token usage per gen_ai operation",
    )
    _duration_histogram = _meter.create_histogram(
        "gen_ai.client.operation.duration",
        unit="s",
        description="Duration of gen_ai operations",
    )

    _initialized = True
    logging.getLogger("agentscope").info("OTel telemetry initialized → %s", OTEL_ENDPOINT)
    return _tracer, _meter, _token_histogram, _duration_histogram


def get_tracer() -> trace.Tracer:
    """Return the global tracer (call init_telemetry first)."""
    return trace.get_tracer("agentscope")


def get_meter() -> metrics.Meter:
    return metrics.get_meter("agentscope")
