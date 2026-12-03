"""Autonomous Recovery Engine for failure detection, rerouting, and connectivity validation."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

from pydantic import BaseModel, Field

from aegisnet.core.enums import OperationalState, RecoveryStatus, RoutingMetric
from aegisnet.core.exceptions import NoPathAvailableError
from aegisnet.core.logging import get_logger
from aegisnet.monitoring.health import NetworkHealthEngine
from aegisnet.monitoring.prometheus_metrics import RECOVERIES_TOTAL, RECOVERY_DURATION_MS
from aegisnet.routing.engine import RoutingEngine
from aegisnet.simulation.traffic import TrafficDemand, TrafficSimulator
from aegisnet.topology.engine import TopologyEngine

logger = get_logger("recovery.engine")


class RecoveryRouteChange(BaseModel):
    """Records how a single demand's path changed during recovery."""

    demand_id: str
    old_path: list[str]
    new_path: list[str]
    reason: str
    recovered: bool


class RecoveryEvent(BaseModel):
    """Full audit record of an autonomous recovery cycle."""

    event_id: str = Field(default_factory=lambda: f"rec-{uuid.uuid4().hex[:8]}")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    step: int = 0
    metric_used: RoutingMetric
    status: RecoveryStatus
    affected_demands: list[str] = Field(default_factory=list)
    rerouted_demands: list[str] = Field(default_factory=list)
    unrecoverable_demands: list[str] = Field(default_factory=list)
    recovery_time_ms: float
    pre_availability_pct: float
    post_availability_pct: float
    pre_latency_ms: float
    post_latency_ms: float
    pre_loss_pct: float
    post_loss_pct: float
    route_changes: list[RecoveryRouteChange] = Field(default_factory=list)
    validation_passed: bool


class AutonomousRecoveryEngine:
    """Detects broken/SLA-violating flows, computes backup routes, and validates recovery."""

    def __init__(
        self,
        topology: TopologyEngine,
        routing: RoutingEngine | None = None,
        traffic: TrafficSimulator | None = None,
        health: NetworkHealthEngine | None = None,
        sla_max_latency_ms: float = 80.0,
        sla_max_loss_pct: float = 2.0,
        sla_max_utilization_pct: float = 85.0,
    ) -> None:
        self.topology = topology
        self.routing = routing or RoutingEngine(topology)
        self.traffic = traffic or TrafficSimulator(topology, self.routing)
        self.health = health or NetworkHealthEngine(
            sla_latency_ms=sla_max_latency_ms,
            sla_loss_pct=sla_max_loss_pct,
            congestion_threshold_pct=sla_max_utilization_pct,
        )
        self.sla_max_latency_ms = sla_max_latency_ms
        self.sla_max_loss_pct = sla_max_loss_pct
        self.sla_max_utilization_pct = sla_max_utilization_pct
        self.history: list[RecoveryEvent] = []

    def detect_impacted_demands(self, demands: list[TrafficDemand]) -> dict[str, str]:
        """Identify demands experiencing disconnection or SLA degradation."""
        impacted: dict[str, str] = {}
        for d in demands:
            if not d.connected or not d.active_path:
                impacted[d.id] = "disconnected"
                continue
            # Check operational status of nodes/links along active path
            path_broken = False
            for node_id in d.active_path:
                if self.topology.get_node(node_id).state == OperationalState.DOWN:
                    impacted[d.id] = f"node_down:{node_id}"
                    path_broken = True
                    break
            if path_broken:
                continue
            for idx in range(len(d.active_path) - 1):
                link = self.topology.get_link_between(d.active_path[idx], d.active_path[idx + 1])
                if link.state == OperationalState.DOWN:
                    impacted[d.id] = f"link_down:{link.id}"
                    path_broken = True
                    break
                if link.utilization_pct > self.sla_max_utilization_pct:
                    impacted[d.id] = f"link_congestion:{link.id}"
                    path_broken = True
                    break
            if path_broken:
                continue
            if d.latency_ms > self.sla_max_latency_ms:
                impacted[d.id] = f"latency_sla_breach:{d.latency_ms:.2f}ms"
            elif d.packet_loss_pct > self.sla_max_loss_pct:
                impacted[d.id] = f"loss_sla_breach:{d.packet_loss_pct:.2f}%"
        return impacted

    def recover(
        self,
        demands: list[TrafficDemand],
        metric: RoutingMetric = RoutingMetric.CONGESTION_AWARE,
        step: int = 0,
        active_failure_count: int = 0,
    ) -> RecoveryEvent:
        """Execute autonomous recovery: detect -> reroute -> validate -> record."""
        t0 = time.perf_counter()

        # Re-evaluate current state preserving existing paths first
        pre_summary = self.traffic.allocate_demands(
            demands, metric=metric, preserve_existing_paths=True
        )
        pre_health = self.health.evaluate(
            self.topology,
            pre_summary,
            step=step,
            active_failure_count=active_failure_count,
            record=False,
        )
        impacted = self.detect_impacted_demands(demands)

        if not impacted:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)
            event = RecoveryEvent(
                step=step,
                metric_used=metric,
                status=RecoveryStatus.NO_ACTION_NEEDED,
                recovery_time_ms=elapsed_ms,
                pre_availability_pct=pre_health.availability_pct,
                post_availability_pct=pre_health.availability_pct,
                pre_latency_ms=pre_health.mean_latency_ms,
                post_latency_ms=pre_health.mean_latency_ms,
                pre_loss_pct=pre_health.packet_loss_pct,
                post_loss_pct=pre_health.packet_loss_pct,
                validation_passed=True,
            )
            self.history.append(event)
            RECOVERIES_TOTAL.labels(status=event.status.value).inc()
            return event

        previous_paths = {d.id: list(d.active_path) for d in demands}
        # Recompute optimal paths sequentially so congestion-aware metrics observe updated link loads
        self.topology.reset_traffic()
        ordered = sorted(demands, key=lambda d: d.priority, reverse=True)
        rerouted_ids: list[str] = []
        unrecoverable_ids: list[str] = []
        route_changes: list[RecoveryRouteChange] = []

        for d in ordered:
            old_path = previous_paths[d.id]
            try:
                route = self.routing.shortest_path(d.source, d.target, metric=metric)
                d.active_path = route.path
                d.active_link_ids = route.link_ids
                d.connected = True
                for link_id in route.link_ids:
                    link = self.topology.get_link(link_id)
                    link.traffic_mbps += d.demand_mbps
                if d.id in impacted:
                    rerouted_ids.append(d.id)
                    route_changes.append(
                        RecoveryRouteChange(
                            demand_id=d.id,
                            old_path=old_path,
                            new_path=route.path,
                            reason=impacted[d.id],
                            recovered=True,
                        )
                    )
            except NoPathAvailableError:
                d.active_path = []
                d.active_link_ids = []
                d.connected = False
                if d.id in impacted:
                    unrecoverable_ids.append(d.id)
                    route_changes.append(
                        RecoveryRouteChange(
                            demand_id=d.id,
                            old_path=old_path,
                            new_path=[],
                            reason=impacted[d.id],
                            recovered=False,
                        )
                    )

        # Final traffic & health validation pass preserving newly selected paths
        post_summary = self.traffic.allocate_demands(
            demands, metric=metric, preserve_existing_paths=True
        )
        post_health = self.health.evaluate(
            self.topology,
            post_summary,
            step=step,
            active_failure_count=active_failure_count,
            record=True,
        )

        # Validate loop-freedom and operational integrity of all connected paths
        loop_free = all(
            len(d.active_path) == len(set(d.active_path)) for d in demands if d.connected
        )
        validation_passed = loop_free and (len(unrecoverable_ids) == 0)

        if len(unrecoverable_ids) == 0:
            status = RecoveryStatus.SUCCESS
        elif len(rerouted_ids) > 0:
            status = RecoveryStatus.PARTIAL
        else:
            status = RecoveryStatus.NO_ALTERNATIVE

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)
        event = RecoveryEvent(
            step=step,
            metric_used=metric,
            status=status,
            affected_demands=sorted(impacted.keys()),
            rerouted_demands=rerouted_ids,
            unrecoverable_demands=unrecoverable_ids,
            recovery_time_ms=elapsed_ms,
            pre_availability_pct=pre_health.availability_pct,
            post_availability_pct=post_health.availability_pct,
            pre_latency_ms=pre_health.mean_latency_ms,
            post_latency_ms=post_health.mean_latency_ms,
            pre_loss_pct=pre_health.packet_loss_pct,
            post_loss_pct=post_health.packet_loss_pct,
            route_changes=route_changes,
            validation_passed=validation_passed,
        )
        self.history.append(event)
        RECOVERIES_TOTAL.labels(status=status.value).inc()
        RECOVERY_DURATION_MS.observe(elapsed_ms)
        logger.info(
            "Autonomous recovery executed",
            extra={
                "context": {
                    "status": status.value,
                    "affected": len(impacted),
                    "rerouted": len(rerouted_ids),
                    "recovery_ms": elapsed_ms,
                }
            },
        )
        return event
