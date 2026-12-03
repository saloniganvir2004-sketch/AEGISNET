"""Unit tests for Level 1A Network Topology Engine and presets."""

from pathlib import Path

import pytest

from aegisnet.core.enums import NodeType, OperationalState
from aegisnet.core.exceptions import (
    DuplicateEntityError,
    LinkNotFoundError,
    NodeNotFoundError,
)
from aegisnet.topology import (
    NetworkLink,
    NetworkNode,
    TopologyEngine,
    build_enterprise_wan_topology,
    build_mesh_core_topology,
    build_ring_access_topology,
    export_containerlab_yaml,
    load_containerlab_yaml,
)


def test_add_remove_nodes_and_links() -> None:
    topo = TopologyEngine(name="unit-topo")
    r1 = topo.add_node(
        NetworkNode(id="r1", name="R1", node_type=NodeType.ROUTER, ip_address="10.0.0.1/24")
    )
    r2 = topo.add_node(
        NetworkNode(
            id="r2",
            name="R2",
            node_type=NodeType.ROUTER,
            ip_address="10.0.0.2/24",
            ipv6_address="fd00::2/64",
        )
    )
    assert r1.id == "r1"
    assert r2.ipv6_address == "fd00::2/64"

    link = topo.add_link(
        NetworkLink(id="l12", source="r1", target="r2", bandwidth_mbps=1000.0, base_latency_ms=2.0)
    )
    assert link.utilization_pct == 0.0
    assert topo.is_connected() is True
    assert topo.bridges() == ["l12"]

    topo.remove_node("r1")
    with pytest.raises(NodeNotFoundError):
        topo.get_node("r1")
    with pytest.raises(LinkNotFoundError):
        topo.get_link("l12")


def test_duplicate_node_and_link_rejected() -> None:
    topo = build_ring_access_topology()
    with pytest.raises(DuplicateEntityError):
        topo.add_node(NetworkNode(id="r1", name="dup", ip_address="10.0.0.99/24"))
    with pytest.raises(DuplicateEntityError):
        topo.add_link(NetworkLink(id="dup_link", source="r1", target="r2"))


def test_connectivity_partition_and_alternative_paths() -> None:
    topo = build_mesh_core_topology()
    assert topo.is_connected() is True
    assert topo.reachable_pairs_ratio() == 1.0
    alt_paths = topo.detect_alternative_paths("ep1", "ep2", k=5)
    assert len(alt_paths) >= 2

    # Failing ep1-sw1 isolates ep1
    topo.update_link_state("l_ep1_sw1", OperationalState.DOWN)
    assert topo.is_connected() is False
    assert "ep1" in topo.get_disconnected_nodes()
    assert topo.reachable_pairs_ratio() < 1.0


def test_snapshot_restore_and_containerlab_roundtrip(tmp_path: Path) -> None:
    topo = build_enterprise_wan_topology()
    snap = topo.snapshot()
    topo.update_node_state("pop_us_e", OperationalState.DOWN)
    assert topo.is_connected() is False

    topo.restore_snapshot(snap)
    assert topo.is_connected() is True

    clab_path = tmp_path / "topo.clab.yml"
    export_containerlab_yaml(topo, output_path=clab_path)
    loaded = load_containerlab_yaml(clab_path)
    assert len(loaded.list_nodes()) == len(topo.list_nodes())
    assert len(loaded.list_links()) == len(topo.list_links())
