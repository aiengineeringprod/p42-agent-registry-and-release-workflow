"""OpenTelemetry spans and Prometheus metrics. Labels never carry manifest content or caller identities."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter

tracer = trace.get_tracer("p42-agent-registry", "1.0.0")

http_requests = Counter("p42_http_requests", "HTTP requests by route template and status", ["route", "status"])
transitions = Counter("p42_transitions", "Lifecycle transition attempts by target state and outcome", ["to_state", "outcome"])
gate_failures = Counter("p42_gate_failures", "Failed gate checks by check id", ["check"])
catalog_retries = Counter("p42_catalog_read_retries", "Bounded retries of catalog reads")
unknown_outcomes = Counter("p42_unknown_outcomes", "Writes whose remote outcome is unknown", ["operation"])
idempotent_replays = Counter("p42_idempotent_replays", "Requests answered from an idempotency record")


def configure_tracing() -> TracerProvider:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    provider = TracerProvider(resource=Resource.create({"service.name": "p42-agent-registry"}))
    if trace.get_tracer_provider().__class__.__name__ == "ProxyTracerProvider":
        trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces")))
    return provider
