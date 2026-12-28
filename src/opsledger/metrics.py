"""
Prometheus metrics definitions and helpers for OpsLedger.
Exposes HTTP request counters/histograms, deployment counts, open incident gauges,
and SQLAlchemy pool utilization metrics on /metrics.
Helps correlate release and load-test behavior with runtime latency and pool pressure.
"""


from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

HTTP_REQUESTS_TOTAL = Counter(
    "opsledger_http_requests_total",
    "Total HTTP requests received by OpsLedger",
    ["method", "path", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "opsledger_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)

DEPLOYMENTS_RECORDED_TOTAL = Counter(
    "opsledger_deployments_recorded_total",
    "Total deployments recorded",
    ["status"],
)

INCIDENTS_OPEN_GAUGE = Gauge(
    "opsledger_incidents_open",
    "Current count of open incidents",
)

DB_POOL_SIZE_GAUGE = Gauge(
    "opsledger_db_pool_size",
    "Configured SQLAlchemy pool size",
)

DB_POOL_CHECKED_OUT_GAUGE = Gauge(
    "opsledger_db_pool_checked_out",
    "Currently checked-out SQLAlchemy pool connections",
)


def update_pool_metrics(pool) -> None:
    try:
        DB_POOL_SIZE_GAUGE.set(pool.size())
        DB_POOL_CHECKED_OUT_GAUGE.set(pool.checkedout())
    except Exception:
        pass


def render_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST