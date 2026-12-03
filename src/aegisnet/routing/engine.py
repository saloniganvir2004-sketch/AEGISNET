"""Routing Intelligence Engine: shortest-path, k-shortest, ECMP, and algorithm comparison."""

from __future__ import annotations

from itertools import islice

import networkx as nx
from pydantic import BaseModel, Field

from aegisnet.core.enums import OperationalState, RoutingMetric
from aegisnet.core.exceptions import NodeNotFoundError, NoPathAvailableError
from aegisnet.core.logging import get_logger
from aegisnet.routing.metrics import MetricWeights, compute_link_weight
from aegisnet.topology.engine import TopologyEngine

logger = get_logger("routing.engine")


class RouteResult(BaseModel):
    """Detailed path computation outcome and end-to-end path metrics."""

    source: str
    target: str
    metric: RoutingMetric
    path: list[str]
    link_ids: list[str]
    hop_count: int
    total_cost: float
    total_latency_ms: float
    bottleneck_bandwidth_mbps: float
    cumulative_packet_loss_pct: float
    max_utilization_pct: float


class RouteComparison(BaseModel):
    """Comparison across multiple routing metrics for a single source-target pair."""

    source: str
    target: str
    results: dict[str, RouteResult | None] = Field(default_factory=dict)
    errors: dict[str, str] = Field(default_factory=dict)


class ForwardingEntry(BaseModel):
    """Single destination entry in a node's forwarding information base (FIB)."""

    destination: str
    next_hop: str | None
    outgoing_link_id: str | None
    path: list[str]
    total_cost: float
    total_latency_ms: float


class RoutingEngine:
    """Computes optimal and alternative paths over a TopologyEngine instance."""

    def __init__(
        self,
        topology: TopologyEngine,
        weights: MetricWeights | None = None,
    ) -> None:
        self.topology = topology
        self.weights = weights or MetricWeights()

    def _weighted_graph(self, metric: RoutingMetric) -> nx.Graph:
        g = self.topology.active_graph()
        for u, v, data in g.edges(data=True):
            link = data["link"]
            data["weight"] = compute_link_weight(link, metric, self.weights)
            # Include node processing delay for latency-sensitive metrics
            if metric in {
                RoutingMetric.LATENCY,
                RoutingMetric.COMPOSITE,
                RoutingMetric.CONGESTION_AWARE,
            }:
                proc_u = self.topology.get_node(u).processing_delay_ms
                proc_v = self.topology.get_node(v).processing_delay_ms
                data["weight"] += (proc_u + proc_v) * 0.05
        return g

    def _validate_endpoints(self, source: str, target: str) -> None:
        src_node = self.topology.get_node(source)
        dst_node = self.topology.get_node(target)
        if src_node.state == OperationalState.DOWN:
            raise NoPathAvailableError(f"Source node '{source}' is DOWN.")
        if dst_node.state == OperationalState.DOWN:
            raise NoPathAvailableError(f"Target node '{target}' is DOWN.")

    def compute_path_stats(
        self,
        path: list[str],
        metric: RoutingMetric = RoutingMetric.LATENCY,
    ) -> RouteResult:
        """Compute physical and cost statistics along an explicit node sequence."""
        if len(path) < 1:
            raise ValueError("Path must contain at least one node.")
        if len(path) == 1:
            node = self.topology.get_node(path[0])
            return RouteResult(
                source=path[0],
                target=path[0],
                metric=metric,
                path=path,
                link_ids=[],
                hop_count=0,
                total_cost=0.0,
                total_latency_ms=node.processing_delay_ms,
                bottleneck_bandwidth_mbps=node.capacity_gbps * 1000.0,
                cumulative_packet_loss_pct=0.0,
                max_utilization_pct=0.0,
            )

        link_ids: list[str] = []
        total_latency = 0.0
        total_cost = 0.0
        bottleneck_bw = float("inf")
        survival_prob = 1.0
        max_util = 0.0

        for idx in range(len(path) - 1):
            u, v = path[idx], path[idx + 1]
            node_u = self.topology.get_node(u)
            link = self.topology.get_link_between(u, v)
            if link.state == OperationalState.DOWN or node_u.state == OperationalState.DOWN:
                raise NoPathAvailableError(
                    f"Path {path} traverses inactive element at hop '{u}'->'{v}'."
                )
            link_ids.append(link.id)
            total_latency += link.effective_latency_ms + node_u.processing_delay_ms
            total_cost += compute_link_weight(link, metric, self.weights)
            bottleneck_bw = min(bottleneck_bw, link.bandwidth_mbps)
            survival_prob *= max(0.0, 1.0 - (link.packet_loss_pct / 100.0))
            max_util = max(max_util, link.utilization_pct)

        total_latency += self.topology.get_node(path[-1]).processing_delay_ms
        cumulative_loss = round((1.0 - survival_prob) * 100.0, 4)

        return RouteResult(
            source=path[0],
            target=path[-1],
            metric=metric,
            path=path,
            link_ids=link_ids,
            hop_count=len(path) - 1,
            total_cost=round(total_cost, 4),
            total_latency_ms=round(total_latency, 4),
            bottleneck_bandwidth_mbps=round(bottleneck_bw, 4),
            cumulative_packet_loss_pct=cumulative_loss,
            max_utilization_pct=round(max_util, 4),
        )

    def shortest_path(
        self,
        source: str,
        target: str,
        metric: RoutingMetric = RoutingMetric.CONGESTION_AWARE,
    ) -> RouteResult:
        """Compute the lowest-cost simple path using Dijkstra's algorithm."""
        try:
            self._validate_endpoints(source, target)
        except NodeNotFoundError:
            raise
        if source == target:
            return self.compute_path_stats([source], metric=metric)

        g = self._weighted_graph(metric)
        if not nx.has_path(g, source, target):
            raise NoPathAvailableError(f"No active path between '{source}' and '{target}'.")
        path = nx.shortest_path(g, source=source, target=target, weight="weight")
        return self.compute_path_stats(list(path), metric=metric)

    def k_shortest_paths(
        self,
        source: str,
        target: str,
        k: int = 4,
        metric: RoutingMetric = RoutingMetric.LATENCY,
    ) -> list[RouteResult]:
        """Compute up to k simple paths ordered by metric cost (Yen's algorithm)."""
        self._validate_endpoints(source, target)
        if source == target:
            return [self.compute_path_stats([source], metric=metric)]
        g = self._weighted_graph(metric)
        if not nx.has_path(g, source, target):
            return []
        paths = list(islice(nx.shortest_simple_paths(g, source, target, weight="weight"), k))
        return [self.compute_path_stats(list(p), metric=metric) for p in paths]

    def ecmp_paths(
        self,
        source: str,
        target: str,
        metric: RoutingMetric = RoutingMetric.IGP_COST,
        tolerance_ratio: float = 0.05,
        max_paths: int = 4,
    ) -> list[RouteResult]:
        """Return Equal-Cost (or near-equal within tolerance_ratio) Multi-Path candidates."""
        candidates = self.k_shortest_paths(source, target, k=max_paths * 2, metric=metric)
        if not candidates:
            return []
        best_cost = candidates[0].total_cost
        threshold = best_cost * (1.0 + tolerance_ratio)
        return [c for c in candidates if c.total_cost <= threshold][:max_paths]

    def compare_algorithms(
        self,
        source: str,
        target: str,
        metrics: list[RoutingMetric] | None = None,
    ) -> RouteComparison:
        """Compare paths chosen by multiple routing metrics on the same topology state."""
        selected_metrics = metrics or list(RoutingMetric)
        comparison = RouteComparison(source=source, target=target)
        for m in selected_metrics:
            try:
                comparison.results[m.value] = self.shortest_path(source, target, metric=m)
            except NoPathAvailableError as exc:
                comparison.results[m.value] = None
                comparison.errors[m.value] = str(exc)
        return comparison

    def compute_routing_table(
        self,
        node_id: str,
        metric: RoutingMetric = RoutingMetric.CONGESTION_AWARE,
    ) -> list[ForwardingEntry]:
        """Compute the next-hop forwarding table (FIB) from node_id to all reachable nodes."""
        self.topology.get_node(node_id)
        entries: list[ForwardingEntry] = []
        for dst in self.topology.list_nodes():
            if dst.id == node_id:
                continue
            try:
                route = self.shortest_path(node_id, dst.id, metric=metric)
                next_hop = route.path[1] if len(route.path) > 1 else None
                out_link = route.link_ids[0] if route.link_ids else None
                entries.append(
                    ForwardingEntry(
                        destination=dst.id,
                        next_hop=next_hop,
                        outgoing_link_id=out_link,
                        path=route.path,
                        total_cost=route.total_cost,
                        total_latency_ms=route.total_latency_ms,
                    )
                )
            except NoPathAvailableError:
                entries.append(
                    ForwardingEntry(
                        destination=dst.id,
                        next_hop=None,
                        outgoing_link_id=None,
                        path=[],
                        total_cost=float("inf"),
                        total_latency_ms=float("inf"),
                    )
                )
        return entries
