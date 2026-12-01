"""Network Digital Twin for isolated what-if failure, traffic, and recovery evaluation."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from pydantic import BaseModel, Field

from aegisnet.core.enums import FailureType, OperationalState, RoutingMetric
from aegisnet.monitoring.health import NetworkHealthEngine, NetworkHealthSnapshot
from aegisnet.recovery.engine import AutonomousRecoveryEngine, RecoveryEvent
from aegisnet.routing.engine import RoutingEngine
from aegisnet.simulation.failures import FailureSimulator
from aegisnet.simulation.traffic import TrafficDemand, TrafficSimulator
from aegisnet.topology.engine import TopologyEngine


class TwinFaultSpec(BaseModel):
    """Specification of a hypothetical fault to inject into the Digital Twin."""

    failure_type: FailureType
    target_id: str | None = None
    cut_link_ids: list[str] | None = None
    injected_load_mbps: float = 800.0
    extra_latency_ms: float = 25.0
    extra_loss_pct: float = 3.0


class TwinStrategyResult(BaseModel):
    """Recovery & state-change comparison outcome for one routing strategy in the twin."""

    strategy: RoutingMetric
    recovery_event: RecoveryEvent
    post_health: NetworkHealthSnapshot
    state_changes: dict[str, Any] = Field(default_factory=dict)


class DigitalTwinReport(BaseModel):
    """Complete isolated Digital Twin simulation report."""

    topology_name: str
    baseline_health: NetworkHealthSnapshot
    impacted_health: NetworkHealthSnapshot
    injected_faults: list[str]
    recommended_strategy: RoutingMetric
    strategy_results: list[TwinStrategyResult]


class NetworkDigitalTwin:
    """Maintains an isolated virtual replica of a live TopologyEngine for what-if validation."""

    def __init__(self, source_topology: TopologyEngine) -> None:
        self._source_topology = source_topology
        self.twin_topology = source_topology.clone()

    def sync_from_source(self) -> None:
        """Refresh the digital twin state from the live topology snapshot."""
        self.twin_topology = self._source_topology.clone()

    def simulate_what_if(
        self,
        demands: list[TrafficDemand],
        faults: list[TwinFaultSpec],
        strategies: list[RoutingMetric] | None = None,
        traffic_scale: float = 1.0,
    ) -> DigitalTwinReport:
        """Run isolated what-if fault injection & compare recovery strategies without mutating live state."""
        self.sync_from_source()
        selected_strategies = strategies or [
            RoutingMetric.HOPS,
            RoutingMetric.LATENCY,
            RoutingMetric.COMPOSITE,
            RoutingMetric.CONGESTION_AWARE,
        ]

        scaled_demands = [
            TrafficDemand(
                id=d.id,
                source=d.source,
                target=d.target,
                demand_mbps=round(d.demand_mbps * traffic_scale, 2),
                priority=d.priority,
            )
            for d in demands
        ]

        # 1. Baseline allocation in twin
        base_routing = RoutingEngine(self.twin_topology)
        base_traffic = TrafficSimulator(self.twin_topology, base_routing)
        base_health_engine = NetworkHealthEngine()
        base_summary = base_traffic.allocate_demands(
            scaled_demands, metric=RoutingMetric.CONGESTION_AWARE
        )
        baseline_health = base_health_engine.evaluate(
            self.twin_topology, base_summary, step=0, record=False
        )
        baseline_paths = {d.id: list(d.active_path) for d in scaled_demands}

        # 2. Inject hypothetical faults into twin
        fault_sim = FailureSimulator(self.twin_topology)
        injected_descriptions: list[str] = []
        for spec in faults:
            if spec.failure_type == FailureType.LINK_DOWN and spec.target_id:
                ev = fault_sim.inject_link_failure(spec.target_id, step=1)
                injected_descriptions.append(ev.description)
            elif spec.failure_type == FailureType.NODE_DOWN and spec.target_id:
                ev = fault_sim.inject_node_failure(spec.target_id, step=1)
                injected_descriptions.append(ev.description)
            elif spec.failure_type == FailureType.CONGESTION and spec.target_id:
                ev = fault_sim.inject_congestion(
                    spec.target_id,
                    injected_load_mbps=spec.injected_load_mbps,
                    extra_latency_ms=spec.extra_latency_ms,
                    extra_loss_pct=spec.extra_loss_pct,
                    step=1,
                )
                injected_descriptions.append(ev.description)
            elif spec.failure_type == FailureType.PARTITION:
                ev = fault_sim.inject_partition(cut_link_ids=spec.cut_link_ids, step=1)
                injected_descriptions.append(ev.description)

        # 3. Measure pre-recovery failure impact
        impacted_demands = deepcopy(scaled_demands)
        impact_summary = base_traffic.allocate_demands(
            impacted_demands, preserve_existing_paths=True
        )
        impacted_health = base_health_engine.evaluate(
            self.twin_topology,
            impact_summary,
            step=1,
            active_failure_count=len(fault_sim.active_failures()),
            record=False,
        )

        # Snapshot impacted twin so every strategy evaluates from identical post-fault state
        impacted_snapshot = self.twin_topology.snapshot()

        # 4. Evaluate each candidate recovery strategy in an independent fork
        strategy_results: list[TwinStrategyResult] = []
        for strategy in selected_strategies:
            fork_topo = TopologyEngine(name=self.twin_topology.name)
            fork_topo.restore_snapshot(impacted_snapshot)
            fork_demands = deepcopy(impacted_demands)
            fork_routing = RoutingEngine(fork_topo)
            fork_traffic = TrafficSimulator(fork_topo, fork_routing)
            fork_health_engine = NetworkHealthEngine()
            recovery_engine = AutonomousRecoveryEngine(
                fork_topo, fork_routing, fork_traffic, fork_health_engine
            )

            rec_event = recovery_engine.recover(
                fork_demands,
                metric=strategy,
                step=2,
                active_failure_count=len(fault_sim.active_failures()),
            )
            post_summary = fork_traffic.allocate_demands(
                fork_demands, metric=strategy, preserve_existing_paths=True
            )
            post_health = fork_health_engine.evaluate(
                fork_topo,
                post_summary,
                step=2,
                active_failure_count=len(fault_sim.active_failures()),
                record=False,
            )

            changed_routes = {
                d.id: {"from": baseline_paths.get(d.id, []), "to": d.active_path}
                for d in fork_demands
                if d.active_path != baseline_paths.get(d.id, [])
            }
            down_links = [
                lnk.id for lnk in fork_topo.list_links() if lnk.state != OperationalState.UP
            ]
            down_nodes = [
                n.id for n in fork_topo.list_nodes() if n.state != OperationalState.UP
            ]
            strategy_results.append(
                TwinStrategyResult(
                    strategy=strategy,
                    recovery_event=rec_event,
                    post_health=post_health,
                    state_changes={
                        "availability_delta_pct": round(
                            post_health.availability_pct - impacted_health.availability_pct, 2
                        ),
                        "latency_delta_ms": round(
                            post_health.mean_latency_ms - baseline_health.mean_latency_ms, 3
                        ),
                        "rerouted_flow_count": len(changed_routes),
                        "changed_routes": changed_routes,
                        "non_up_links": down_links,
                        "non_up_nodes": down_nodes,
                    },
                )
            )

        best = max(
            strategy_results,
            key=lambda r: (
                r.post_health.availability_pct,
                -r.post_health.packet_loss_pct,
                -r.post_health.mean_latency_ms,
            ),
        )

        return DigitalTwinReport(
            topology_name=self.twin_topology.name,
            baseline_health=baseline_health,
            impacted_health=impacted_health,
            injected_faults=injected_descriptions,
            recommended_strategy=best.strategy,
            strategy_results=strategy_results,
        )
