"""Unit tests for Level 1B Routing Intelligence."""

import pytest

from aegisnet.core.enums import OperationalState, RoutingMetric
from aegisnet.core.exceptions import NoPathAvailableError
from aegisnet.routing import RoutingEngine
from aegisnet.topology import build_mesh_core_topology


def test_shortest_and_k_shortest_paths() -> None:
    topo = build_mesh_core_topology()
    routing = RoutingEngine(topo)

    best = routing.shortest_path("ep1", "ep2", metric=RoutingMetric.LATENCY)
    assert best.path[0] == "ep1"
    assert best.path[-1] == "ep2"
    assert best.hop_count >= 3
    assert best.total_latency_ms > 0.0

    k_paths = routing.k_shortest_paths("ep1", "ep2", k=4, metric=RoutingMetric.LATENCY)
    assert len(k_paths) == 4
    costs = [r.total_cost for r in k_paths]
    assert costs == sorted(costs)


def test_congestion_aware_avoids_saturated_link() -> None:
    topo = build_mesh_core_topology()
    routing = RoutingEngine(topo)

    baseline = routing.shortest_path("ep1", "ep2", metric=RoutingMetric.CONGESTION_AWARE)
    first_core_link = baseline.link_ids[2]  # e.g. l_r1_r2

    # Saturate that core link to 95% utilization
    link = topo.get_link(first_core_link)
    topo.update_link_metrics(first_core_link, traffic_mbps=link.bandwidth_mbps * 0.95)

    rerouted = routing.shortest_path("ep1", "ep2", metric=RoutingMetric.CONGESTION_AWARE)
    assert first_core_link not in rerouted.link_ids


def test_compare_algorithms_and_fib() -> None:
    topo = build_mesh_core_topology()
    routing = RoutingEngine(topo)

    cmp = routing.compare_algorithms("ep1", "ep2")
    assert set(cmp.results.keys()) == {m.value for m in RoutingMetric}
    assert all(res is not None for res in cmp.results.values())

    fib = routing.compute_routing_table("r1", metric=RoutingMetric.LATENCY)
    assert len(fib) == len(topo.list_nodes()) - 1
    assert all(entry.next_hop is not None for entry in fib)


def test_no_path_raises_when_endpoint_isolated() -> None:
    topo = build_mesh_core_topology()
    topo.update_link_state("l_ep2_sw2", OperationalState.DOWN)
    routing = RoutingEngine(topo)
    with pytest.raises(NoPathAvailableError):
        routing.shortest_path("ep1", "ep2")
