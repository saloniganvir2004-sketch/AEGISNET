"""Unit tests for Level 2A Autonomous Recovery Engine and Level 2E Resilience Analytics."""

from aegisnet.analytics import ResilienceAnalyticsEngine
from aegisnet.core.enums import RecoveryStatus, RoutingMetric
from aegisnet.monitoring import NetworkHealthEngine
from aegisnet.recovery import AutonomousRecoveryEngine
from aegisnet.routing import RoutingEngine
from aegisnet.simulation import FailureSimulator, TrafficSimulator, build_default_demands
from aegisnet.topology import build_mesh_core_topology


def test_autonomous_recovery_reroutes_and_records_metrics() -> None:
    topo = build_mesh_core_topology()
    routing = RoutingEngine(topo)
    traffic = TrafficSimulator(topo, routing)
    failures = FailureSimulator(topo)
    health = NetworkHealthEngine()
    recovery = AutonomousRecoveryEngine(topo, routing, traffic, health)
    analytics = ResilienceAnalyticsEngine()

    demands = build_default_demands(topo)
    init_summary = traffic.allocate_demands(demands, metric=RoutingMetric.CONGESTION_AWARE)
    health.evaluate(topo, init_summary, step=0)

    # Fail a core link traversed by ep1->ep2
    ep_flow = next(d for d in demands if d.source == "ep1" and d.target == "ep2")
    broken_link = ep_flow.active_link_ids[2]
    failures.inject_link_failure(broken_link, step=1)

    rec_event = recovery.recover(
        demands, metric=RoutingMetric.CONGESTION_AWARE, step=1, active_failure_count=1
    )
    assert rec_event.status == RecoveryStatus.SUCCESS
    assert rec_event.validation_passed is True
    assert rec_event.post_availability_pct == 100.0
    assert broken_link not in ep_flow.active_link_ids

    # Second failure on another transit link so MTBF and 100% recovery rate are verified
    failures.inject_link_failure("l_r2_r4", step=3)
    recovery.recover(demands, metric=RoutingMetric.CONGESTION_AWARE, step=3, active_failure_count=2)

    kpi = analytics.compute_summary(
        topo, demands, health.history, failures.events, recovery.history
    )
    assert kpi.mttr_ms is not None and kpi.mttr_ms >= 0.0
    assert kpi.mtbf_steps == 2.0
    assert kpi.recovery_success_rate_pct == 100.0
    assert kpi.total_failures == 2

    # Failing router r3 makes flow_r2_r3 unrecoverable (endpoint down), yielding PARTIAL recovery
    failures.inject_node_failure("r3", step=5)
    partial_ev = recovery.recover(
        demands, metric=RoutingMetric.CONGESTION_AWARE, step=5, active_failure_count=3
    )
    assert partial_ev.status == RecoveryStatus.PARTIAL


def test_autonomous_recovery_reports_unrecoverable_partition() -> None:
    topo = build_mesh_core_topology()
    routing = RoutingEngine(topo)
    traffic = TrafficSimulator(topo, routing)
    failures = FailureSimulator(topo)
    health = NetworkHealthEngine()
    recovery = AutonomousRecoveryEngine(topo, routing, traffic, health)

    demands = build_default_demands(topo)
    traffic.allocate_demands(demands)
    failures.inject_partition(cut_link_ids=["l_ep1_sw1"], step=1)

    rec_event = recovery.recover(demands, step=1, active_failure_count=1)
    assert rec_event.status in {RecoveryStatus.PARTIAL, RecoveryStatus.NO_ALTERNATIVE}
    assert len(rec_event.unrecoverable_demands) >= 1
    assert rec_event.validation_passed is False
