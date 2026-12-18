"""Prometheus metrics, exposed at /metrics.

Prometheus scrapes this endpoint. Grafana graphs it, and alert rules fire on it
(for example: error rate too high, or P1 incidents being created).

Labels use the route *pattern* (/api/v1/incidents/<int:incident_id>), not the
real URL (/api/v1/incidents/42). Real URLs would create a new time series per
incident id ("high cardinality"), which can overload Prometheus.

gunicorn runs 1 worker with several threads, so all metrics live in one
process. To scale, we add pods (replicas), not workers.
"""
import time

from flask import Flask, Response, g, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUESTS = Counter(
    "http_requests_total", "HTTP requests handled", ["method", "endpoint", "status"]
)
LATENCY = Histogram(
    "http_request_duration_seconds", "HTTP request latency in seconds", ["method", "endpoint"]
)
INCIDENTS_CREATED = Counter(
    "incidents_created_total", "Incidents created", ["severity", "environment", "source"]
)


def init_metrics(app: Flask) -> None:
    @app.before_request
    def _start_timer():
        g.request_start = time.perf_counter()

    @app.after_request
    def _record(response):
        endpoint = request.url_rule.rule if request.url_rule else "unmatched"
        if endpoint != "/metrics":
            elapsed = time.perf_counter() - g.get("request_start", time.perf_counter())
            LATENCY.labels(request.method, endpoint).observe(elapsed)
            REQUESTS.labels(request.method, endpoint, str(response.status_code)).inc()
        return response

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)
