"""Configurable link cost functions and composite routing metrics."""

from dataclasses import dataclass

from aegisnet.core.enums import OperationalState, RoutingMetric
from aegisnet.topology.models import NetworkLink


@dataclass(frozen=True)
class MetricWeights:
    """Weights for composite and congestion-aware link cost computation."""

    latency_weight: float = 1.0
    bandwidth_weight: float = 1.0
    loss_weight: float = 5.0
    utilization_weight: float = 4.0
    degraded_multiplier: float = 2.0
    reference_latency_ms: float = 10.0
    reference_bandwidth_mbps: float = 1000.0


def compute_link_weight(
    link: NetworkLink,
    metric: RoutingMetric,
    weights: MetricWeights | None = None,
) -> float:
    """Compute non-negative edge weight for a link under the selected routing metric."""
    if link.state == OperationalState.DOWN:
        return float("inf")

    cfg = weights or MetricWeights()
    degraded_factor = cfg.degraded_multiplier if link.state == OperationalState.DEGRADED else 1.0

    if metric == RoutingMetric.HOPS:
        return 1.0

    if metric == RoutingMetric.LATENCY:
        return round(link.effective_latency_ms, 6)

    if metric == RoutingMetric.IGP_COST:
        base_cost = link.igp_cost or (100_000.0 / link.bandwidth_mbps)
        return round(base_cost * degraded_factor, 6)

    if metric == RoutingMetric.COMPOSITE:
        norm_lat = link.effective_latency_ms / cfg.reference_latency_ms
        avail_bw = max(10.0, link.available_bandwidth_mbps)
        norm_bw_inv = cfg.reference_bandwidth_mbps / avail_bw
        norm_loss = link.packet_loss_pct / 1.0
        norm_util = link.utilization_pct / 100.0
        cost = (
            cfg.latency_weight * norm_lat
            + cfg.bandwidth_weight * norm_bw_inv
            + cfg.loss_weight * norm_loss
            + cfg.utilization_weight * norm_util
        ) * degraded_factor
        return round(max(0.001, cost), 6)

    if metric == RoutingMetric.CONGESTION_AWARE:
        # Strong exponential penalty above 75% link utilization to steer traffic away from hotspots
        util_ratio = link.traffic_mbps / link.bandwidth_mbps
        congestion_penalty = 1.0 + (util_ratio**2) * 3.0
        if util_ratio >= 0.85:
            congestion_penalty += ((util_ratio - 0.85) * 10.0) ** 2
        loss_penalty = 1.0 + (link.packet_loss_pct * 0.5)
        cost = (
            (link.effective_latency_ms / cfg.reference_latency_ms)
            * congestion_penalty
            * loss_penalty
            * degraded_factor
        )
        return round(max(0.001, cost), 6)

    raise ValueError(f"Unsupported routing metric: {metric}")
