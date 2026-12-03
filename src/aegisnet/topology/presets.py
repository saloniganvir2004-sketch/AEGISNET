"""Reference network topologies and Containerlab YAML interoperability."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from aegisnet.core.enums import NodeType
from aegisnet.core.exceptions import TopologyError
from aegisnet.topology.engine import TopologyEngine
from aegisnet.topology.models import NetworkLink, NetworkNode


def build_mesh_core_topology() -> TopologyEngine:
    """Build an 8-node redundant core-mesh + dual-homed access topology.

    Structure:
      - Core routers (r1, r2, r3, r4) in partial mesh with cross-links for multi-path resilience
      - Distribution switches (sw1, sw2) dual-homed to core routers
      - Endpoints (ep1, ep2) attached to switches
    """
    topo = TopologyEngine(name="aegisnet-core-mesh")
    nodes = [
        NetworkNode(
            id="r1",
            name="Core-Router-North",
            node_type=NodeType.ROUTER,
            ip_address="10.0.1.1/24",
            ipv6_address="fd00:1::1/64",
            asn=65001,
            zone="core-north",
            capacity_gbps=100.0,
            x=1.5,
            y=3.0,
        ),
        NetworkNode(
            id="r2",
            name="Core-Router-East",
            node_type=NodeType.ROUTER,
            ip_address="10.0.2.1/24",
            ipv6_address="fd00:2::1/64",
            asn=65002,
            zone="core-east",
            capacity_gbps=100.0,
            x=3.5,
            y=3.0,
        ),
        NetworkNode(
            id="r3",
            name="Core-Router-South",
            node_type=NodeType.ROUTER,
            ip_address="10.0.3.1/24",
            ipv6_address="fd00:3::1/64",
            asn=65003,
            zone="core-south",
            capacity_gbps=100.0,
            x=1.5,
            y=1.0,
        ),
        NetworkNode(
            id="r4",
            name="Core-Router-West",
            node_type=NodeType.ROUTER,
            ip_address="10.0.4.1/24",
            ipv6_address="fd00:4::1/64",
            asn=65004,
            zone="core-west",
            capacity_gbps=100.0,
            x=3.5,
            y=1.0,
        ),
        NetworkNode(
            id="sw1",
            name="Dist-Switch-West",
            node_type=NodeType.SWITCH,
            ip_address="10.10.1.1/24",
            zone="access-west",
            capacity_gbps=40.0,
            x=0.4,
            y=2.0,
        ),
        NetworkNode(
            id="sw2",
            name="Dist-Switch-East",
            node_type=NodeType.SWITCH,
            ip_address="10.10.2.1/24",
            zone="access-east",
            capacity_gbps=40.0,
            x=4.6,
            y=2.0,
        ),
        NetworkNode(
            id="ep1",
            name="Service-Cluster-A",
            node_type=NodeType.ENDPOINT,
            ip_address="10.20.1.10/24",
            ipv6_address="fd00:20:1::10/64",
            zone="access-west",
            capacity_gbps=10.0,
            x=-0.7,
            y=2.0,
        ),
        NetworkNode(
            id="ep2",
            name="Service-Cluster-B",
            node_type=NodeType.ENDPOINT,
            ip_address="10.20.2.10/24",
            ipv6_address="fd00:20:2::10/64",
            zone="access-east",
            capacity_gbps=10.0,
            x=5.7,
            y=2.0,
        ),
    ]
    for node in nodes:
        topo.add_node(node)

    links = [
        NetworkLink(
            id="l_r1_r2", source="r1", target="r2", bandwidth_mbps=1000.0, base_latency_ms=4.0
        ),
        NetworkLink(
            id="l_r1_r3", source="r1", target="r3", bandwidth_mbps=1000.0, base_latency_ms=5.0
        ),
        NetworkLink(
            id="l_r1_r4", source="r1", target="r4", bandwidth_mbps=800.0, base_latency_ms=9.0
        ),
        NetworkLink(
            id="l_r2_r4", source="r2", target="r4", bandwidth_mbps=1000.0, base_latency_ms=4.5
        ),
        NetworkLink(
            id="l_r2_r3", source="r2", target="r3", bandwidth_mbps=800.0, base_latency_ms=8.5
        ),
        NetworkLink(
            id="l_r3_r4", source="r3", target="r4", bandwidth_mbps=1000.0, base_latency_ms=5.5
        ),
        NetworkLink(
            id="l_sw1_r1", source="sw1", target="r1", bandwidth_mbps=1000.0, base_latency_ms=2.0
        ),
        NetworkLink(
            id="l_sw1_r3", source="sw1", target="r3", bandwidth_mbps=1000.0, base_latency_ms=2.5
        ),
        NetworkLink(
            id="l_sw2_r2", source="sw2", target="r2", bandwidth_mbps=1000.0, base_latency_ms=2.0
        ),
        NetworkLink(
            id="l_sw2_r4", source="sw2", target="r4", bandwidth_mbps=1000.0, base_latency_ms=2.5
        ),
        NetworkLink(
            id="l_ep1_sw1", source="ep1", target="sw1", bandwidth_mbps=1000.0, base_latency_ms=1.0
        ),
        NetworkLink(
            id="l_ep2_sw2", source="ep2", target="sw2", bandwidth_mbps=1000.0, base_latency_ms=1.0
        ),
    ]
    for link in links:
        topo.add_link(link)

    return topo


def build_enterprise_wan_topology() -> TopologyEngine:
    """Build a 12-node multi-region enterprise WAN topology with dual-core PoPs."""
    topo = TopologyEngine(name="aegisnet-enterprise-wan")
    nodes = [
        NetworkNode(
            id="pop_us_w",
            name="PoP-US-West",
            node_type=NodeType.ROUTER,
            ip_address="10.1.0.1/24",
            asn=65101,
            zone="us-west",
            x=0.5,
            y=3.0,
        ),
        NetworkNode(
            id="pop_us_e",
            name="PoP-US-East",
            node_type=NodeType.ROUTER,
            ip_address="10.1.1.1/24",
            asn=65102,
            zone="us-east",
            x=2.5,
            y=3.0,
        ),
        NetworkNode(
            id="pop_eu_c",
            name="PoP-EU-Central",
            node_type=NodeType.ROUTER,
            ip_address="10.1.2.1/24",
            asn=65103,
            zone="eu-central",
            x=4.5,
            y=3.0,
        ),
        NetworkNode(
            id="pop_ap_s",
            name="PoP-AP-South",
            node_type=NodeType.ROUTER,
            ip_address="10.1.3.1/24",
            asn=65104,
            zone="ap-south",
            x=6.5,
            y=2.0,
        ),
        NetworkNode(
            id="core_dc1",
            name="Core-DC1",
            node_type=NodeType.ROUTER,
            ip_address="10.2.0.1/24",
            asn=65110,
            zone="us-west",
            x=1.5,
            y=1.5,
        ),
        NetworkNode(
            id="core_dc2",
            name="Core-DC2",
            node_type=NodeType.ROUTER,
            ip_address="10.2.1.1/24",
            asn=65111,
            zone="eu-central",
            x=4.5,
            y=1.2,
        ),
        NetworkNode(
            id="sw_hq",
            name="Switch-HQ",
            node_type=NodeType.SWITCH,
            ip_address="10.3.0.1/24",
            zone="us-east",
            x=2.5,
            y=4.2,
        ),
        NetworkNode(
            id="sw_branch",
            name="Switch-Branch-EU",
            node_type=NodeType.SWITCH,
            ip_address="10.3.1.1/24",
            zone="eu-central",
            x=5.5,
            y=4.0,
        ),
        NetworkNode(
            id="ep_hq",
            name="Endpoint-HQ",
            node_type=NodeType.ENDPOINT,
            ip_address="10.4.0.10/24",
            zone="us-east",
            x=2.5,
            y=5.2,
        ),
        NetworkNode(
            id="ep_db",
            name="Endpoint-DataLake",
            node_type=NodeType.ENDPOINT,
            ip_address="10.4.1.10/24",
            zone="us-west",
            x=0.5,
            y=1.0,
        ),
        NetworkNode(
            id="ep_eu",
            name="Endpoint-EU-App",
            node_type=NodeType.ENDPOINT,
            ip_address="10.4.2.10/24",
            zone="eu-central",
            x=6.2,
            y=4.8,
        ),
        NetworkNode(
            id="ep_ap",
            name="Endpoint-AP-Edge",
            node_type=NodeType.ENDPOINT,
            ip_address="10.4.3.10/24",
            zone="ap-south",
            x=7.5,
            y=1.2,
        ),
    ]
    for node in nodes:
        topo.add_node(node)

    links = [
        NetworkLink(
            id="w_usw_use",
            source="pop_us_w",
            target="pop_us_e",
            bandwidth_mbps=2000.0,
            base_latency_ms=22.0,
        ),
        NetworkLink(
            id="w_use_euc",
            source="pop_us_e",
            target="pop_eu_c",
            bandwidth_mbps=2000.0,
            base_latency_ms=38.0,
        ),
        NetworkLink(
            id="w_euc_aps",
            source="pop_eu_c",
            target="pop_ap_s",
            bandwidth_mbps=1500.0,
            base_latency_ms=45.0,
        ),
        NetworkLink(
            id="w_usw_dc1",
            source="pop_us_w",
            target="core_dc1",
            bandwidth_mbps=2500.0,
            base_latency_ms=6.0,
        ),
        NetworkLink(
            id="w_use_dc1",
            source="pop_us_e",
            target="core_dc1",
            bandwidth_mbps=2000.0,
            base_latency_ms=18.0,
        ),
        NetworkLink(
            id="w_dc1_dc2",
            source="core_dc1",
            target="core_dc2",
            bandwidth_mbps=2000.0,
            base_latency_ms=42.0,
        ),
        NetworkLink(
            id="w_euc_dc2",
            source="pop_eu_c",
            target="core_dc2",
            bandwidth_mbps=2500.0,
            base_latency_ms=5.0,
        ),
        NetworkLink(
            id="w_dc2_aps",
            source="core_dc2",
            target="pop_ap_s",
            bandwidth_mbps=1500.0,
            base_latency_ms=48.0,
        ),
        NetworkLink(
            id="w_usw_aps",
            source="pop_us_w",
            target="pop_ap_s",
            bandwidth_mbps=1000.0,
            base_latency_ms=65.0,
        ),
        NetworkLink(
            id="w_swhq_use",
            source="sw_hq",
            target="pop_us_e",
            bandwidth_mbps=1000.0,
            base_latency_ms=1.5,
        ),
        NetworkLink(
            id="w_swhq_dc1",
            source="sw_hq",
            target="core_dc1",
            bandwidth_mbps=1000.0,
            base_latency_ms=16.0,
        ),
        NetworkLink(
            id="w_swbr_euc",
            source="sw_branch",
            target="pop_eu_c",
            bandwidth_mbps=1000.0,
            base_latency_ms=2.0,
        ),
        NetworkLink(
            id="w_swbr_dc2",
            source="sw_branch",
            target="core_dc2",
            bandwidth_mbps=1000.0,
            base_latency_ms=6.0,
        ),
        NetworkLink(
            id="w_ephq_swhq",
            source="ep_hq",
            target="sw_hq",
            bandwidth_mbps=1000.0,
            base_latency_ms=0.8,
        ),
        NetworkLink(
            id="w_epdb_dc1",
            source="ep_db",
            target="core_dc1",
            bandwidth_mbps=1000.0,
            base_latency_ms=1.0,
        ),
        NetworkLink(
            id="w_epeu_swbr",
            source="ep_eu",
            target="sw_branch",
            bandwidth_mbps=1000.0,
            base_latency_ms=1.0,
        ),
        NetworkLink(
            id="w_epap_aps",
            source="ep_ap",
            target="pop_ap_s",
            bandwidth_mbps=1000.0,
            base_latency_ms=1.2,
        ),
    ]
    for link in links:
        topo.add_link(link)
    return topo


def build_ring_access_topology() -> TopologyEngine:
    """Build a 6-node resilient ring topology with dual-homed endpoints."""
    topo = TopologyEngine(name="aegisnet-ring-access")
    nodes = [
        NetworkNode(
            id="r1",
            name="Ring-Router-1",
            node_type=NodeType.ROUTER,
            ip_address="10.30.1.1/24",
            x=1.0,
            y=3.0,
        ),
        NetworkNode(
            id="r2",
            name="Ring-Router-2",
            node_type=NodeType.ROUTER,
            ip_address="10.30.2.1/24",
            x=3.0,
            y=3.0,
        ),
        NetworkNode(
            id="r3",
            name="Ring-Router-3",
            node_type=NodeType.ROUTER,
            ip_address="10.30.3.1/24",
            x=3.0,
            y=1.0,
        ),
        NetworkNode(
            id="r4",
            name="Ring-Router-4",
            node_type=NodeType.ROUTER,
            ip_address="10.30.4.1/24",
            x=1.0,
            y=1.0,
        ),
        NetworkNode(
            id="ep_a",
            name="Client-A",
            node_type=NodeType.ENDPOINT,
            ip_address="10.30.10.10/24",
            x=0.0,
            y=2.0,
        ),
        NetworkNode(
            id="ep_b",
            name="Client-B",
            node_type=NodeType.ENDPOINT,
            ip_address="10.30.20.10/24",
            x=4.0,
            y=2.0,
        ),
    ]
    for node in nodes:
        topo.add_node(node)

    links = [
        NetworkLink(
            id="ring_12", source="r1", target="r2", bandwidth_mbps=1000.0, base_latency_ms=3.0
        ),
        NetworkLink(
            id="ring_23", source="r2", target="r3", bandwidth_mbps=1000.0, base_latency_ms=3.0
        ),
        NetworkLink(
            id="ring_34", source="r3", target="r4", bandwidth_mbps=1000.0, base_latency_ms=3.0
        ),
        NetworkLink(
            id="ring_41", source="r4", target="r1", bandwidth_mbps=1000.0, base_latency_ms=3.0
        ),
        NetworkLink(
            id="acc_a1", source="ep_a", target="r1", bandwidth_mbps=1000.0, base_latency_ms=1.0
        ),
        NetworkLink(
            id="acc_a4", source="ep_a", target="r4", bandwidth_mbps=1000.0, base_latency_ms=1.5
        ),
        NetworkLink(
            id="acc_b2", source="ep_b", target="r2", bandwidth_mbps=1000.0, base_latency_ms=1.0
        ),
        NetworkLink(
            id="acc_b3", source="ep_b", target="r3", bandwidth_mbps=1000.0, base_latency_ms=1.5
        ),
    ]
    for link in links:
        topo.add_link(link)
    return topo


PRESET_BUILDERS = {
    "mesh_core": build_mesh_core_topology,
    "enterprise_wan": build_enterprise_wan_topology,
    "ring_access": build_ring_access_topology,
}


def build_preset_topology(preset_name: str) -> TopologyEngine:
    """Instantiate one of the built-in reference topologies by name."""
    if preset_name not in PRESET_BUILDERS:
        available = ", ".join(sorted(PRESET_BUILDERS))
        raise TopologyError(f"Unknown topology preset '{preset_name}'. Available: {available}")
    return PRESET_BUILDERS[preset_name]()


def export_containerlab_yaml(topo: TopologyEngine, output_path: Path | None = None) -> str:
    """Export a TopologyEngine graph to a Containerlab-compatible YAML definition."""
    nodes_cfg: dict[str, Any] = {}
    for node in topo.list_nodes():
        kind = "linux" if node.node_type == NodeType.ENDPOINT else "frrouting/frr"
        image = (
            "alpine:3.20" if node.node_type == NodeType.ENDPOINT else "quay.io/frrouting/frr:10.2.1"
        )
        nodes_cfg[node.id] = {
            "kind": "linux",
            "image": image,
            "labels": {
                "aegisnet.role": node.node_type.value,
                "aegisnet.ip": node.ip_address,
                "aegisnet.zone": node.zone,
            },
        }
        if kind == "frrouting/frr":
            nodes_cfg[node.id]["labels"]["aegisnet.nos"] = "frr"

    links_cfg = []
    iface_counters: dict[str, int] = {}
    for link in topo.list_links():
        src_idx = iface_counters.get(link.source, 1)
        dst_idx = iface_counters.get(link.target, 1)
        iface_counters[link.source] = src_idx + 1
        iface_counters[link.target] = dst_idx + 1
        links_cfg.append(
            {
                "endpoints": [f"{link.source}:eth{src_idx}", f"{link.target}:eth{dst_idx}"],
                "vars": {
                    "link_id": link.id,
                    "bandwidth_mbps": link.bandwidth_mbps,
                    "base_latency_ms": link.base_latency_ms,
                },
            }
        )

    doc = {
        "name": topo.name,
        "topology": {
            "nodes": nodes_cfg,
            "links": links_cfg,
        },
    }
    rendered = str(yaml.safe_dump(doc, sort_keys=False))
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered, encoding="utf-8")
    return rendered


def load_containerlab_yaml(path: Path) -> TopologyEngine:
    """Load a Containerlab YAML topology into a TopologyEngine instance."""
    if not path.exists():
        raise TopologyError(f"Containerlab YAML file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    topo_section = data.get("topology", {})
    topo = TopologyEngine(name=data.get("name", path.stem))

    raw_nodes = topo_section.get("nodes", {})
    for idx, (node_id, cfg) in enumerate(raw_nodes.items()):
        labels = cfg.get("labels", {})
        role_str = labels.get("aegisnet.role", "router")
        try:
            role = NodeType(role_str)
        except ValueError:
            role = NodeType.ROUTER
        topo.add_node(
            NetworkNode(
                id=node_id,
                name=node_id,
                node_type=role,
                ip_address=labels.get("aegisnet.ip", f"10.0.{idx + 1}.1/24"),
                zone=labels.get("aegisnet.zone", "default"),
            )
        )

    for idx, raw_link in enumerate(topo_section.get("links", [])):
        endpoints = raw_link.get("endpoints", [])
        if len(endpoints) != 2:
            continue
        src = str(endpoints[0]).split(":", maxsplit=1)[0]
        dst = str(endpoints[1]).split(":", maxsplit=1)[0]
        vars_cfg = raw_link.get("vars", {})
        topo.add_link(
            NetworkLink(
                id=vars_cfg.get("link_id", f"clab_link_{idx + 1}"),
                source=src,
                target=dst,
                bandwidth_mbps=float(vars_cfg.get("bandwidth_mbps", 1000.0)),
                base_latency_ms=float(vars_cfg.get("base_latency_ms", 2.0)),
            )
        )
    return topo
