"""Opt-in OpenTelemetry spans for manual Riot refreshes."""
from contextlib import contextmanager, nullcontext
import os

from opentelemetry import trace


tracer = trace.NoOpTracer()


@contextmanager
def configured():
    endpoint = os.getenv('RIFT_TRACE_ENDPOINT', '').strip()
    if not endpoint:
        yield
        return
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    global tracer
    provider = TracerProvider(resource=Resource.create({'service.name': 'rift-journal'}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, timeout=3)))
    tracer = provider.get_tracer(__name__)
    try:
        yield
    finally:
        tracer = trace.NoOpTracer()
        provider.shutdown()


def start(request_id):
    return tracer.start_span('league.manual_refresh', attributes={'refresh.request_id': str(request_id)})


def step(name, **attributes):
    if not trace.get_current_span().is_recording():
        return nullcontext(trace.INVALID_SPAN)
    return tracer.start_as_current_span(name, attributes=attributes, record_exception=False,
                                        set_status_on_exception=False)


def finish(span, outcome, saved):
    span.set_attribute('refresh.outcome', outcome)
    span.set_attribute('refresh.matches_saved', saved)
    if outcome != 'completed':
        span.set_status(trace.StatusCode.ERROR)
    context = span.get_span_context()
    span.end()
    return f'{context.trace_id:032x}' if context.is_valid else '-'
