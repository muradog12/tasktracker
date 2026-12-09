"""Метрики для Prometheus.

Prometheus периодически заходит на GET /metrics и забирает текущие значения.
Здесь мы считаем две классические метрики HTTP-сервиса:
  - сколько было запросов (Counter) — по методу, эндпоинту и статусу;
  - сколько времени они заняли (Histogram) — для графиков latency (p50/p95/p99).
"""
import time

from flask import Flask, Response, g, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
)


def init_metrics(app: Flask) -> None:
    @app.before_request
    def _start_timer():
        g.start_time = time.perf_counter()

    @app.after_request
    def _record_metrics(response):
        # url_rule — это шаблон маршрута (/api/tasks/<int:task_id>), а не
        # конкретный URL (/api/tasks/42). Иначе у метрики было бы бесконечно
        # много вариантов меток (high cardinality), и Prometheus бы "распух".
        endpoint = request.url_rule.rule if request.url_rule else "unknown"
        if endpoint != "/metrics":
            elapsed = time.perf_counter() - g.get("start_time", time.perf_counter())
            REQUEST_LATENCY.labels(request.method, endpoint).observe(elapsed)
            REQUEST_COUNT.labels(request.method, endpoint, response.status_code).inc()
        return response

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)
