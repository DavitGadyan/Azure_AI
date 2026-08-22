"""OpenTelemetry setup.

Traces go to Azure Monitor in Azure and to the console locally, from the same
instrumentation, so a span that exists in development exists in production. The
custom attributes are chosen to answer the operational questions that actually get
asked: which agent handled it, how many documents were retrieved, how many tokens it
cost, and whether a guardrail fired.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

from app.config import Settings
from app.observability.logging import get_logger

logger = get_logger(__name__)
_tracer: trace.Tracer | None = None


def configure_telemetry(settings: Settings, app: Any | None = None) -> None:
    """Idempotent: a process may build several apps (tests do), but one provider."""
    global _tracer

    if _tracer is not None:
        if app is not None:
            _instrument_app(app)
        return

    resource = Resource.create(
        {SERVICE_NAME: settings.otel_service_name, "deployment.environment": settings.app_env}
    )
    provider = TracerProvider(resource=resource)

    if settings.app_env == "azure" and settings.applicationinsights_connection_string:
        try:
            from azure.monitor.opentelemetry.exporter import AzureMonitorTraceExporter

            provider.add_span_processor(
                BatchSpanProcessor(
                    AzureMonitorTraceExporter(
                        connection_string=settings.applicationinsights_connection_string
                    )
                )
            )
        except ImportError:  # pragma: no cover
            logger.warning("telemetry.azure_exporter_missing")
    elif not settings.is_local:  # pragma: no cover
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    _tracer = trace.get_tracer(settings.otel_service_name)

    if app is not None:
        _instrument_app(app)


def _instrument_app(app: Any) -> None:
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
    except Exception:
        logger.warning("telemetry.instrumentation_failed")


def get_tracer() -> trace.Tracer:
    return _tracer or trace.get_tracer("ilri-corporate-ai")


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[trace.Span]:
    with get_tracer().start_as_current_span(name) as current:
        for key, value in attributes.items():
            if value is not None:
                current.set_attribute(key, value)
        yield current
