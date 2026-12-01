"""Prometheus metrics instrumentation for AEGISNET."""

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

AEGISNET_REGISTRY = CollectorRegistry()

AVAILABILITY_GAUGE = Gauge(
    "aegisnet_availability_pct",
    "Current end-to-end flow availability percentage",
    registry=AEGISNET_REGISTRY,
)
MEAN_LATENCY_GAUGE = Gauge(
    "aegisnet_mean_latency_ms",
    "Current mean end-to-end latency in milliseconds across connected flows",
    registry=AEGISNET_REGISTRY,
)
PACKET_LOSS_GAUGE = Gauge(
    "aegisnet_packet_loss_pct",
    "Current traffic-weighted packet loss percentage",
    registry=AEGISNET_REGISTRY,
)
THROUGHPUT_GAUGE = Gauge(
    "aegisnet_throughput_mbps",
    "Current delivered throughput in Mbps",
    registry=AEGISNET_REGISTRY,
)
MAX_UTILIZATION_GAUGE = Gauge(
    "aegisnet_max_link_utilization_pct",
    "Peak link utilization percentage across active links",
    registry=AEGISNET_REGISTRY,
)
ACTIVE_FAILURES_GAUGE = Gauge(
    "aegisnet_active_failures",
    "Number of currently active unresolved failures",
    registry=AEGISNET_REGISTRY,
)
RECOVERIES_TOTAL = Counter(
    "aegisnet_recoveries_total",
    "Total autonomous recovery executions",
    ["status"],
    registry=AEGISNET_REGISTRY,
)
RECOVERY_DURATION_MS = Histogram(
    "aegisnet_recovery_duration_ms",
    "Observed autonomous recovery decision and rerouting duration in ms",
    buckets=(0.5, 1.0, 2.5, 5.0, 10.0, 25.0, 50.0, 100.0, 250.0),
    registry=AEGISNET_REGISTRY,
)


def render_prometheus_metrics() -> bytes:
    """Serialize metrics in Prometheus text exposition format."""
    return generate_latest(AEGISNET_REGISTRY)
