# telemetry.py
import time
import logging
from functools import wraps
from opentelemetry import trace, metrics
from opentelemetry._logs import set_logger_provider
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader, ConsoleMetricExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor, ConsoleLogRecordExporter
from opentelemetry.trace import StatusCode
from opentelemetry.sdk.resources import Resource

# ====================================================================
# 🏷️ DEFINE APPLICATION RESOURCE BOUNDARIES TO PREVENT UNKNOWN_SERVICE LOGS
# ====================================================================
swarm_resource = Resource.create(attributes={
    "service.name": "gem-swarm-core",
    "service.namespace": "production-security-kernel"
})

# ==========================================
# 1. INITIALIZE TRACING SYSTEM (Spans/Traces)
# ==========================================
trace_provider = TracerProvider(resource=swarm_resource)
span_processor = BatchSpanProcessor(ConsoleSpanExporter())
trace_provider.add_span_processor(span_processor)
trace.set_tracer_provider(trace_provider)

swarm_tracer = trace.get_tracer("swarm.orchestrator", "1.0.0")

# ==========================================
# 2. INITIALIZE METRICS SYSTEM (Gauges/Counters)
# ==========================================
metric_reader = PeriodicExportingMetricReader(ConsoleMetricExporter(), export_interval_millis=5000)
meter_provider = MeterProvider(resource=swarm_resource, metric_readers=[metric_reader])
metrics.set_meter_provider(meter_provider)

swarm_meter = metrics.get_meter("swarm.metrics", "1.0.0")

recursion_depth_counter = swarm_meter.create_counter(
    name="swarm.recursion_depth",
    description="Tracks the active structural loop recursion cycle per agent",
    unit="1"
)

pipeline_latency_histogram = swarm_meter.create_histogram(
    name="swarm.node_latency_seconds",
    description="Measures the execution time of individual agent nodes",
    unit="s"
)

# ==========================================
# 3. INITIALIZE LOGGING SYSTEM (Structured OTel Correlation)
# ==========================================
logger_provider = LoggerProvider(resource=swarm_resource)
set_logger_provider(logger_provider)

log_processor = BatchLogRecordProcessor(ConsoleLogRecordExporter())
logger_provider.add_log_record_processor(log_processor)

otel_logging_handler = LoggingHandler(level=logging.INFO, logger_provider=logger_provider)

root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)
root_logger.addHandler(otel_logging_handler)

# Exported named instance for your orchestrator to use explicitly
swarm_logger = logging.getLogger("swarm.orchestrator")

# ==========================================
# 4. GENERIC DECORATOR FOR INSTRUMENTATION
# ==========================================
def instrument_function(span_name=None):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            name = span_name if span_name else f"FUNC: {func.__name__}"
            
            with swarm_tracer.start_as_current_span(name) as span:
                try:
                    result = func(*args, **kwargs)
                    span.set_status(StatusCode.OK)
                    return result
                except Exception as e:
                    span.record_exception(e)
                    span.set_status(StatusCode.ERROR, description=str(e))
                    raise e
        return wrapper
    return decorator

# ==========================================
# 5. GRACEFUL TEARDOWN
# ==========================================
def shutdown_telemetry():
    """
    Gracefully terminates the OpenTelemetry providers.
    This halts background worker threads (like PeriodicExportingMetricReader)
    and stops idle console metric logging.
    """
    try:
        # Shutdown meter provider to stop the 5-second background sweep loop
        if hasattr(meter_provider, "shutdown"):
            meter_provider.shutdown()
            
        # Flush and shutdown tracers/loggers to prevent ghost spans
        if hasattr(trace_provider, "shutdown"):
            trace_provider.shutdown()
            
        if hasattr(logger_provider, "shutdown"):
            logger_provider.shutdown()
            
        print("🛑 [TELEMETRY]: Telemetry engine cleanly decoupled and shutdown.")
    except Exception as e:
        print(f"⚠️ [TELEMETRY ALERT]: Error during telemetry teardown: {e}")