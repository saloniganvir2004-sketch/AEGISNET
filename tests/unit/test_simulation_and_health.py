"""Unit tests for Level 1C Failure Simulation and Level 1D Network Health Engine."""

from aegisnet.core.enums import FailureType, HealthStatus, RoutingMetric
from aegisnet.monitoring import NetworkHealthEngine, render_prometheus_metrics
from aegisnet.routing import RoutingEngine
from aegisnet.simulation import FailureSimulator, TrafficSimulator, build_default_demands
from aegisnet.topology import build_mesh_core_topology


def test_link_failure_preserves_broken_flow_until_reroute() -> None:
    topo = build_mesh_core_topology()
    routing = RoutingEngine(topo)
    traffic = TrafficSimulator(topo, routing)
    failures = FailureSimulator(topo)
    health = NetworkHealthEngine()

    demands = build_default_demands(topo)
    summary_ok = traffic.allocate_demands(demands, metric=RoutingMetric.LATENCY)
    snap_ok = health.evaluate(topo, summary_ok, step=0)
    assert snap_ok.health_status == HealthStatus.HEALTHY
    assert snap_ok.availability_pct == 100.0

    # Find an active core link carried by ep1->ep2 flow
    ep_flow = next(d for d in demands if d.source == "ep1" and d.target == "ep2")
    core_link_id = ep_flow.active_link_ids[2]
    event = failures.inject_link_failure(core_link_id, step=1)
    assert event.failure_type == FailureType.LINK_DOWN

    # Before reroute (preserve_existing_paths=True), broken flow loses connectivity
    summary_broken = traffic.allocate_demands(demands, preserve_existing_paths=True)
    snap_broken = health.evaluate(topo, summary_broken, step=1, active_failure_count=1)
    assert snap_broken.availability_pct < 100.0
    assert snap_broken.health_status in {HealthStatus.DEGRADED, HealthStatus.CRITICAL}

    # After fresh route allocation, redundant mesh restores 100% flow availability
    summary_rerouted = traffic.allocate_demands(demands, preserve_existing_paths=False)
    snap_rerouted = health.evaluate(topo, summary_rerouted, step=2, active_failure_count=1)
    assert snap_rerouted.availability_pct == 100.0


def test_node_failure_congestion_and_partition() -> None:
    topo = build_mesh_core_topology()
    traffic = TrafficSimulator(topo)
    failures = FailureSimulator(topo)
    health = NetworkHealthEngine()
    demands = build_default_demands(topo)

    # Inject congestion on l_r1_r2
    cong_ev = failures.inject_congestion(
        "l_r1_r2", injected_load_mbps=950.0, extra_latency_ms=30.0, extra_loss_pct=4.0, step=1
    )
    assert cong_ev.active is True
    failures.clear_congestion("l_r1_r2", step=2)
    assert cong_ev.active is False

    # Node failure
    node_ev = failures.inject_node_failure("r2", step=3)
    assert node_ev.metadata["incident_link_count"] >= 3
    failures.restore_node("r2", step=4)
    assert node_ev.active is False

    # Partition via minimum edge cut
    part_ev = failures.inject_partition(step=5)
    assert part_ev.metadata["component_count"] >= 2
    summary_part = traffic.allocate_demands(demands)
    snap_part = health.evaluate(topo, summary_part, step=5, active_failure_count=1)
    assert snap_part.health_status == HealthStatus.PARTITIONED

    prom_text = render_prometheus_metrics().decode("utf-8")
    assert "aegisnet_availability_pct" in prom_text
