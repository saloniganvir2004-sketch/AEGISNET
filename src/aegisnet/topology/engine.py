"""Graph-based Network Topology Engine built on NetworkX."""

from __future__ import annotations

from copy import deepcopy
from itertools import islice
from typing import Any

import networkx as nx

from aegisnet.core.enums import NodeType, OperationalState
from aegisnet.core.exceptions import (
    DuplicateEntityError,
    LinkNotFoundError,
    NodeNotFoundError,
    TopologyError,
)
from aegisnet.core.logging import get_logger
from aegisnet.topology.models import NetworkLink, NetworkNode, TopologySnapshot

logger = get_logger("topology.engine")


class TopologyEngine:
    """Manages network nodes, links, dynamic modifications, and graph connectivity analysis."""

    def __init__(self, name: str = "aegisnet-default") -> None:
        self.name = name
        self._graph: nx.Graph = nx.Graph()
        self._nodes: dict[str, NetworkNode] = {}
        self._links: dict[str, NetworkLink] = {}
        self._edge_to_link_id: dict[tuple[str, str], str] = {}

    @staticmethod
    def _edge_key(u: str, v: str) -> tuple[str, str]:
        return (u, v) if u <= v else (v, u)

    def add_node(self, node: NetworkNode) -> NetworkNode:
        if node.id in self._nodes:
            raise DuplicateEntityError(f"Node '{node.id}' already exists.")
        self._nodes[node.id] = node
        self._graph.add_node(node.id, model=node)
        logger.debug("Added node", extra={"context": {"node_id": node.id, "type": node.node_type}})
        return node

    def remove_node(self, node_id: str) -> None:
        if node_id not in self._nodes:
            raise NodeNotFoundError(f"Node '{node_id}' does not exist.")
        incident_links = [
            link.id
            for link in self._links.values()
            if link.source == node_id or link.target == node_id
        ]
        for link_id in incident_links:
            self.remove_link(link_id)
        del self._nodes[node_id]
        self._graph.remove_node(node_id)
        logger.debug("Removed node", extra={"context": {"node_id": node_id}})

    def get_node(self, node_id: str) -> NetworkNode:
        if node_id not in self._nodes:
            raise NodeNotFoundError(f"Node '{node_id}' does not exist.")
        return self._nodes[node_id]

    def list_nodes(self, node_type: NodeType | None = None) -> list[NetworkNode]:
        nodes = list(self._nodes.values())
        if node_type is not None:
            nodes = [n for n in nodes if n.node_type == node_type]
        return nodes

    def update_node_state(self, node_id: str, state: OperationalState) -> NetworkNode:
        node = self.get_node(node_id)
        node.state = state
        return node

    def add_link(self, link: NetworkLink) -> NetworkLink:
        if link.id in self._links:
            raise DuplicateEntityError(f"Link '{link.id}' already exists.")
        if link.source not in self._nodes:
            raise NodeNotFoundError(f"Source node '{link.source}' does not exist.")
        if link.target not in self._nodes:
            raise NodeNotFoundError(f"Target node '{link.target}' does not exist.")
        edge_key = self._edge_key(link.source, link.target)
        if edge_key in self._edge_to_link_id:
            existing_id = self._edge_to_link_id[edge_key]
            raise DuplicateEntityError(
                f"Edge between '{link.source}' and '{link.target}' already exists as link '{existing_id}'."
            )
        self._links[link.id] = link
        self._edge_to_link_id[edge_key] = link.id
        self._graph.add_edge(link.source, link.target, link_id=link.id)
        logger.debug(
            "Added link",
            extra={"context": {"link_id": link.id, "src": link.source, "dst": link.target}},
        )
        return link

    def remove_link(self, link_id: str) -> None:
        if link_id not in self._links:
            raise LinkNotFoundError(f"Link '{link_id}' does not exist.")
        link = self._links.pop(link_id)
        edge_key = self._edge_key(link.source, link.target)
        self._edge_to_link_id.pop(edge_key, None)
        if self._graph.has_edge(link.source, link.target):
            self._graph.remove_edge(link.source, link.target)
        logger.debug("Removed link", extra={"context": {"link_id": link_id}})

    def get_link(self, link_id: str) -> NetworkLink:
        if link_id not in self._links:
            raise LinkNotFoundError(f"Link '{link_id}' does not exist.")
        return self._links[link_id]

    def get_link_between(self, u: str, v: str) -> NetworkLink:
        edge_key = self._edge_key(u, v)
        link_id = self._edge_to_link_id.get(edge_key)
        if link_id is None:
            raise LinkNotFoundError(f"No link between '{u}' and '{v}'.")
        return self._links[link_id]

    def list_links(self) -> list[NetworkLink]:
        return list(self._links.values())

    def update_link_state(self, link_id: str, state: OperationalState) -> NetworkLink:
        link = self.get_link(link_id)
        link.state = state
        return link

    def update_link_metrics(
        self,
        link_id: str,
        *,
        traffic_mbps: float | None = None,
        base_latency_ms: float | None = None,
        packet_loss_pct: float | None = None,
        bandwidth_mbps: float | None = None,
    ) -> NetworkLink:
        link = self.get_link(link_id)
        if traffic_mbps is not None:
            if traffic_mbps < 0.0:
                raise TopologyError("traffic_mbps cannot be negative.")
            link.traffic_mbps = traffic_mbps
        if base_latency_ms is not None:
            if base_latency_ms <= 0.0:
                raise TopologyError("base_latency_ms must be positive.")
            link.base_latency_ms = base_latency_ms
        if packet_loss_pct is not None:
            if not 0.0 <= packet_loss_pct <= 100.0:
                raise TopologyError("packet_loss_pct must be between 0 and 100.")
            link.packet_loss_pct = packet_loss_pct
        if bandwidth_mbps is not None:
            if bandwidth_mbps <= 0.0:
                raise TopologyError("bandwidth_mbps must be positive.")
            link.bandwidth_mbps = bandwidth_mbps
        return link

    def reset_traffic(self) -> None:
        """Reset all per-link traffic counters to zero before a fresh allocation pass."""
        for link in self._links.values():
            link.traffic_mbps = 0.0

    def active_graph(self) -> nx.Graph:
        """Return a NetworkX Graph containing only operational (UP/DEGRADED) nodes and links."""
        g = nx.Graph()
        for node_id, node in self._nodes.items():
            if node.state != OperationalState.DOWN:
                g.add_node(node_id, model=node)
        for link in self._links.values():
            if (
                link.state != OperationalState.DOWN
                and link.source in g
                and link.target in g
            ):
                g.add_edge(link.source, link.target, link_id=link.id, link=link)
        return g

    def full_graph(self) -> nx.Graph:
        """Return the underlying full NetworkX graph regardless of operational state."""
        return self._graph.copy()

    def is_connected(self, active_only: bool = True) -> bool:
        """Check whether all considered nodes form a single connected component."""
        g = self.active_graph() if active_only else self._graph
        if g.number_of_nodes() == 0:
            return False
        if active_only and len(g.nodes) < len(self._nodes):
            # If any node is DOWN, check both whether remaining active nodes are connected
            # AND report false if the topology as a whole lost nodes when checking full reachability.
            return bool(nx.is_connected(g)) and len(self.get_disconnected_nodes()) == 0
        return bool(nx.is_connected(g))

    def get_connected_components(self, active_only: bool = True) -> list[list[str]]:
        """Return sorted connected components of node IDs."""
        g = self.active_graph() if active_only else self._graph
        components = [sorted(list(comp)) for comp in nx.connected_components(g)]
        components.sort(key=len, reverse=True)
        return components

    def get_disconnected_nodes(self) -> list[str]:
        """Return nodes that are DOWN or isolated outside the largest active component."""
        down_nodes = [
            n_id for n_id, node in self._nodes.items() if node.state == OperationalState.DOWN
        ]
        components = self.get_connected_components(active_only=True)
        if not components:
            return sorted(self._nodes.keys())
        primary = set(components[0])
        isolated_active = [
            n_id
            for n_id, node in self._nodes.items()
            if node.state != OperationalState.DOWN and n_id not in primary
        ]
        return sorted(set(down_nodes + isolated_active))

    def reachable_pairs_ratio(self) -> float:
        """Compute the fraction of all unordered node pairs that can currently communicate."""
        n = len(self._nodes)
        if n < 2:
            return 1.0 if n == 1 and next(iter(self._nodes.values())).state != OperationalState.DOWN else 0.0
        total_pairs = n * (n - 1) // 2
        g = self.active_graph()
        reachable_pairs = 0
        for comp in nx.connected_components(g):
            c = len(comp)
            reachable_pairs += c * (c - 1) // 2
        return round(reachable_pairs / total_pairs, 6)

    def detect_alternative_paths(
        self, source: str, target: str, k: int = 5, active_only: bool = True
    ) -> list[list[str]]:
        """Find up to k simple paths between source and target ordered by hop count."""
        if source not in self._nodes:
            raise NodeNotFoundError(f"Source node '{source}' does not exist.")
        if target not in self._nodes:
            raise NodeNotFoundError(f"Target node '{target}' does not exist.")
        g = self.active_graph() if active_only else self._graph
        if source not in g or target not in g or not nx.has_path(g, source, target):
            return []
        return list(islice(nx.shortest_simple_paths(g, source, target), k))

    def articulation_points(self, active_only: bool = True) -> list[str]:
        """Identify single-point-of-failure nodes whose removal disconnects the graph."""
        g = self.active_graph() if active_only else self._graph
        return sorted(nx.articulation_points(g))

    def bridges(self, active_only: bool = True) -> list[str]:
        """Identify critical bridge link IDs whose failure disconnects part of the network."""
        g = self.active_graph() if active_only else self._graph
        bridge_ids: list[str] = []
        for u, v in nx.bridges(g):
            bridge_ids.append(self.get_link_between(u, v).id)
        return sorted(bridge_ids)

    def snapshot(self) -> TopologySnapshot:
        """Create a deep-copied immutable snapshot of the current topology state."""
        return TopologySnapshot(
            name=self.name,
            nodes=[deepcopy(n) for n in self._nodes.values()],
            links=[deepcopy(link) for link in self._links.values()],
            metadata={
                "node_count": len(self._nodes),
                "link_count": len(self._links),
                "reachable_pairs_ratio": self.reachable_pairs_ratio(),
            },
        )

    def restore_snapshot(self, snap: TopologySnapshot) -> None:
        """Restore the topology engine to a previously captured TopologySnapshot."""
        self.name = snap.name
        self._graph = nx.Graph()
        self._nodes = {}
        self._links = {}
        self._edge_to_link_id = {}
        for node in snap.nodes:
            self.add_node(deepcopy(node))
        for link in snap.links:
            self.add_link(deepcopy(link))

    def clone(self) -> TopologyEngine:
        """Return an independent deep copy of this TopologyEngine."""
        cloned = TopologyEngine(name=self.name)
        cloned.restore_snapshot(self.snapshot())
        return cloned

    def to_dict(self) -> dict[str, Any]:
        """Serialize topology state and structural metrics to a JSON-compatible dictionary."""
        snap = self.snapshot()
        return {
            "name": snap.name,
            "created_at": snap.created_at.isoformat(),
            "nodes": [n.model_dump(mode="json") for n in snap.nodes],
            "links": [
                {
                    **link.model_dump(mode="json"),
                    "utilization_pct": link.utilization_pct,
                    "effective_latency_ms": (
                        None if link.state == OperationalState.DOWN else link.effective_latency_ms
                    ),
                }
                for link in snap.links
            ],
            "summary": {
                "node_count": len(self._nodes),
                "link_count": len(self._links),
                "connected": self.is_connected(active_only=True),
                "components": self.get_connected_components(active_only=True),
                "disconnected_nodes": self.get_disconnected_nodes(),
                "reachable_pairs_ratio": self.reachable_pairs_ratio(),
                "articulation_points": self.articulation_points(active_only=True),
                "bridges": self.bridges(active_only=True),
            },
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> TopologyEngine:
        """Reconstruct a TopologyEngine from serialized dictionary output."""
        engine = cls(name=payload.get("name", "aegisnet-restored"))
        for raw_node in payload.get("nodes", []):
            engine.add_node(NetworkNode.model_validate(raw_node))
        for raw_link in payload.get("links", []):
            clean = {
                k: v
                for k, v in raw_link.items()
                if k not in {"utilization_pct", "effective_latency_ms"}
            }
            engine.add_link(NetworkLink.model_validate(clean))
        return engine
