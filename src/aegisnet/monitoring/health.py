"""Network Health Engine for availability, latency, packet loss, and throughput monitoring."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
from pydantic import BaseModel, Field

from aegisnet.core.enums import HealthStatus, OperationalState
from aegisnet.monitoring.prometheus_metrics import (
    ACTIVE_FAILURES_GAUGE,
    AVAILABILITY_GAUGE,
    MAX_UTILIZATION_GAUGE,
    MEAN_LATENCY_GAUGE,
    PACKET_LOSS_GAUGE,
    THROUGHPUT_GAUGE,
)
from aegisnet.simulation.traffic import FlowAllocationSummary
from aegisnet.topology.engine import TopologyEngine


class NetworkHealthSnapshot(BaseModel):
    """Point-in-time health and telemetry snapshot derived from actual flow & link states."""

    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    step: int = 0
    health_status: HealthStatus
    availability_pct: float
    reachable_pairs_pct: float
    mean_latency_ms: float
    p95_latency_ms: float
    packet_loss_pct: float
    demanded_mbps: float
    throughput_mbps: float
    delivery_ratio_pct: float
    max_link_utilization_pct: float
    mean_link_utilization_pct: float
    congested_link_count: int
    active_nodes: int
    total_nodes: int
    active_links: int
    total_links: int
    disconnected_nodes: list[str] = Field(default_factory=list)


class NetworkHealthEngine:
    """Computes network health indicators and retains telemetry history."""

    def __init__(
        self,
        sla_latency_ms: float = 80.0,
        sla_loss_pct: float = 2.0,
        congestion_threshold_pct: float = 85.0,
    ) -> None:
        self.sla_latency_ms = sla_latency_ms
        self.sla_loss_pct = sla_loss_pct
        self.congestion_threshold_pct = congestion_threshold_pct
        self.history: list[NetworkHealthSnapshot] = []

    def evaluate(
        self,
        topology: TopologyEngine,
        flow_summary: FlowAllocationSummary,
        *,
        step: int = 0,
        active_failure_count: int = 0,
        record: bool = True,
    ) -> NetworkHealthSnapshot:
        """Compute a NetworkHealthSnapshot from current topology and routed demands."""
        nodes = topology.list_nodes()
        links = topology.list_links()

        active_nodes = sum(1 for n in nodes if n.state != OperationalState.DOWN)
        active_links_list = [lnk for lnk in links if lnk.state != OperationalState.DOWN]
        active_links = len(active_links_list)
        disconnected = topology.get_disconnected_nodes()
        reachable_pairs_pct = round(topology.reachable_pairs_ratio() * 100.0, 2)

        demands = flow_summary.demands
        if demands:
            connected_demands = [d for d in demands if d.connected]
            availability_pct = round((len(connected_demands) / len(demands)) * 100.0, 2)
            latencies = [d.latency_ms for d in connected_demands]
            mean_latency = round(float(np.mean(latencies)), 3) if latencies else 0.0
            p95_latency = round(float(np.percentile(latencies, 95)), 3) if latencies else 0.0
            demanded_mbps = round(flow_summary.total_demanded_mbps, 3)
            throughput_mbps = round(flow_summary.total_delivered_mbps, 3)
            delivery_ratio = (
                round((throughput_mbps / demanded_mbps) * 100.0, 2) if demanded_mbps > 0 else 100.0
            )
            packet_loss_pct = round(100.0 - delivery_ratio, 3)
        else:
            availability_pct = reachable_pairs_pct
            mean_latency = 0.0
            p95_latency = 0.0
            demanded_mbps = 0.0
            throughput_mbps = 0.0
            delivery_ratio = 100.0
            packet_loss_pct = 0.0

        utils = [lnk.utilization_pct for lnk in active_links_list]
        max_util = round(max(utils), 2) if utils else 0.0
        mean_util = round(float(np.mean(utils)), 2) if utils else 0.0
        congested_count = sum(1 for u in utils if u >= self.congestion_threshold_pct)

        components = topology.get_connected_components(active_only=True)
        if len(components) > 1 and reachable_pairs_pct < 100.0:
            status = HealthStatus.PARTITIONED
        elif availability_pct < 80.0 or packet_loss_pct > 15.0 or active_nodes < len(nodes):
            status = HealthStatus.CRITICAL
        elif (
            availability_pct < 100.0
            or mean_latency > self.sla_latency_ms
            or packet_loss_pct > self.sla_loss_pct
            or congested_count > 0
            or any(lnk.state == OperationalState.DEGRADED for lnk in active_links_list)
        ):
            status = HealthStatus.DEGRADED
        else:
            status = HealthStatus.HEALTHY

        snap = NetworkHealthSnapshot(
            step=step,
            health_status=status,
            availability_pct=availability_pct,
            reachable_pairs_pct=reachable_pairs_pct,
            mean_latency_ms=mean_latency,
            p95_latency_ms=p95_latency,
            packet_loss_pct=packet_loss_pct,
            demanded_mbps=demanded_mbps,
            throughput_mbps=throughput_mbps,
            delivery_ratio_pct=delivery_ratio,
            max_link_utilization_pct=max_util,
            mean_link_utilization_pct=mean_util,
            congested_link_count=congested_count,
            active_nodes=active_nodes,
            total_nodes=len(nodes),
            active_links=active_links,
            total_links=len(links),
            disconnected_nodes=disconnected,
        )

        # Update Prometheus gauges with real observed measurements
        AVAILABILITY_GAUGE.set(snap.availability_pct)
        MEAN_LATENCY_GAUGE.set(snap.mean_latency_ms)
        PACKET_LOSS_GAUGE.set(snap.packet_loss_pct)
        THROUGHPUT_GAUGE.set(snap.throughput_mbps)
        MAX_UTILIZATION_GAUGE.set(snap.max_link_utilization_pct)
        ACTIVE_FAILURES_GAUGE.set(active_failure_count)

        if record:
            self.history.append(snap)
        return snap
