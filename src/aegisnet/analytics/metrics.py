"""Network Resilience Analytics Engine for MTTR, MTBF, availability, and routing efficiency."""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel

from aegisnet.core.enums import RecoveryStatus, RoutingMetric
from aegisnet.core.exceptions import NoPathAvailableError
from aegisnet.monitoring.health import NetworkHealthSnapshot
from aegisnet.recovery.engine import RecoveryEvent
from aegisnet.routing.engine import RoutingEngine
from aegisnet.simulation.failures import FailureEvent
from aegisnet.simulation.traffic import TrafficDemand
from aegisnet.topology.engine import TopologyEngine


class ResilienceSummary(BaseModel):
    """Aggregate network resilience KPIs computed strictly from observed experiment data."""

    sample_count: int
    availability_pct: float
    mttr_ms: float | None
    mtbf_steps: float | None
    mtbf_note: str
    packet_loss_pct: float
    mean_latency_ms: float
    p95_latency_ms: float
    throughput_mbps: float
    convergence_time_ms: float | None
    recovery_success_rate_pct: float | None
    routing_efficiency_pct: float
    total_failures: int
    total_recoveries: int


class ResilienceAnalyticsEngine:
    """Calculates verifiable resilience KPIs from recorded simulation & recovery logs."""

    def compute_summary(
        self,
        topology: TopologyEngine,
        demands: list[TrafficDemand],
        health_history: list[NetworkHealthSnapshot],
        failure_events: list[FailureEvent],
        recovery_events: list[RecoveryEvent],
    ) -> ResilienceSummary:
        if health_history:
            availability = round(float(np.mean([h.availability_pct for h in health_history])), 2)
            loss_pct = round(float(np.mean([h.packet_loss_pct for h in health_history])), 3)
            mean_lat = round(float(np.mean([h.mean_latency_ms for h in health_history])), 3)
            p95_lat = round(float(np.percentile([h.mean_latency_ms for h in health_history], 95)), 3)
            throughput = round(float(np.mean([h.throughput_mbps for h in health_history])), 3)
        else:
            availability = round(topology.reachable_pairs_ratio() * 100.0, 2)
            loss_pct = 0.0
            mean_lat = 0.0
            p95_lat = 0.0
            throughput = 0.0

        # MTTR and convergence time across actual recovery actions (excluding no-op checks)
        actionable_recoveries = [
            r for r in recovery_events if r.status != RecoveryStatus.NO_ACTION_NEEDED
        ]
        if actionable_recoveries:
            mttr_ms = round(
                float(np.mean([r.recovery_time_ms for r in actionable_recoveries])), 4
            )
            successes = sum(
                1 for r in actionable_recoveries if r.status == RecoveryStatus.SUCCESS
            )
            recovery_success_rate = round((successes / len(actionable_recoveries)) * 100.0, 2)
            convergence_time_ms = mttr_ms
        else:
            mttr_ms = None
            recovery_success_rate = None
            convergence_time_ms = None

        # MTBF requires at least 2 recorded failure events
        if len(failure_events) >= 2:
            ordered = sorted(failure_events, key=lambda e: (e.injected_step, e.injected_at))
            step_gaps = [
                ordered[i].injected_step - ordered[i - 1].injected_step
                for i in range(1, len(ordered))
            ]
            mtbf_steps: float | None = round(float(np.mean(step_gaps)), 3)
            mtbf_note = f"Computed across {len(failure_events)} recorded failure events."
        else:
            mtbf_steps = None
            mtbf_note = "Insufficient failure samples (requires >= 2 failure events)."

        # Routing efficiency: ratio of ideal unweighted minimum-latency path sum vs current active path latency
        routing_efficiency = self._compute_routing_efficiency(topology, demands)

        return ResilienceSummary(
            sample_count=len(health_history),
            availability_pct=availability,
            mttr_ms=mttr_ms,
            mtbf_steps=mtbf_steps,
            mtbf_note=mtbf_note,
            packet_loss_pct=loss_pct,
            mean_latency_ms=mean_lat,
            p95_latency_ms=p95_lat,
            throughput_mbps=throughput,
            convergence_time_ms=convergence_time_ms,
            recovery_success_rate_pct=recovery_success_rate,
            routing_efficiency_pct=routing_efficiency,
            total_failures=len(failure_events),
            total_recoveries=len(actionable_recoveries),
        )

    @staticmethod
    def _compute_routing_efficiency(
        topology: TopologyEngine, demands: list[TrafficDemand]
    ) -> float:
        if not demands:
            return 100.0
        routing = RoutingEngine(topology)
        ratios: list[float] = []
        for d in demands:
            if not d.connected or d.latency_ms <= 0.0:
                continue
            try:
                ideal = routing.shortest_path(d.source, d.target, metric=RoutingMetric.LATENCY)
                if ideal.total_latency_ms > 0:
                    ratios.append(min(1.0, ideal.total_latency_ms / d.latency_ms))
            except NoPathAvailableError:
                continue
        if not ratios:
            return 0.0 if any(not d.connected for d in demands) else 100.0
        return round(float(np.mean(ratios)) * 100.0, 2)
