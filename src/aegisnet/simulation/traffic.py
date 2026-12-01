"""Traffic demand modeling and flow-level allocation across topology links."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from pydantic import BaseModel, Field

from aegisnet.core.enums import OperationalState, RoutingMetric
from aegisnet.core.exceptions import NoPathAvailableError
from aegisnet.routing.engine import RoutingEngine
from aegisnet.topology.engine import TopologyEngine


class TrafficDemand(BaseModel):
    """Represents a directed end-to-end traffic flow requirement."""

    id: str = Field(min_length=1, max_length=64)
    source: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=64)
    demand_mbps: float = Field(gt=0.0)
    priority: int = Field(default=1, ge=1, le=5)
    active_path: list[str] = Field(default_factory=list)
    active_link_ids: list[str] = Field(default_factory=list)
    connected: bool = False
    delivered_mbps: float = 0.0
    dropped_mbps: float = 0.0
    latency_ms: float = 0.0
    packet_loss_pct: float = 0.0


@dataclass
class FlowAllocationSummary:
    """Aggregate result of routing and accounting a list of traffic demands."""

    demands: list[TrafficDemand] = field(default_factory=list)
    total_demanded_mbps: float = 0.0
    total_delivered_mbps: float = 0.0
    total_dropped_mbps: float = 0.0
    connected_demands: int = 0
    disconnected_demands: int = 0
    route_details: dict[str, dict[str, Any]] = field(default_factory=dict)


class TrafficSimulator:
    """Routes traffic demands over TopologyEngine and computes real link loads & drops."""

    def __init__(self, topology: TopologyEngine, routing: RoutingEngine | None = None) -> None:
        self.topology = topology
        self.routing = routing or RoutingEngine(topology)

    def allocate_demands(
        self,
        demands: list[TrafficDemand],
        metric: RoutingMetric = RoutingMetric.CONGESTION_AWARE,
        preserve_existing_paths: bool = False,
        base_background_load: dict[str, float] | None = None,
    ) -> FlowAllocationSummary:
        """Route demands sequentially (unless preserving existing paths) and compute link telemetry.

        When preserve_existing_paths=True, demands keep their previously assigned paths if all
        nodes/links along those paths remain operational; broken paths stay disconnected until
        recovery reroutes them. This accurately models failure impact prior to recovery.
        """
        self.topology.reset_traffic()
        if base_background_load:
            for link_id, load in base_background_load.items():
                if link_id in {lnk.id for lnk in self.topology.list_links()}:
                    self.topology.update_link_metrics(link_id, traffic_mbps=load)

        # Pass 1: Determine path for each demand and accumulate offered load on links
        ordered = sorted(demands, key=lambda d: d.priority, reverse=True)
        for demand in ordered:
            chosen_path: list[str] | None = None
            if preserve_existing_paths:
                if demand.active_path and self._is_path_operational(demand.active_path):
                    chosen_path = demand.active_path
            else:
                try:
                    route = self.routing.shortest_path(demand.source, demand.target, metric=metric)
                    chosen_path = route.path
                except NoPathAvailableError:
                    chosen_path = None

            if not chosen_path:
                if not preserve_existing_paths:
                    demand.active_path = []
                    demand.active_link_ids = []
                demand.connected = False
                demand.delivered_mbps = 0.0
                demand.dropped_mbps = demand.demand_mbps
                demand.latency_ms = float("inf")
                demand.packet_loss_pct = 100.0
                continue

            demand.active_path = chosen_path
            link_ids: list[str] = []
            for idx in range(len(chosen_path) - 1):
                link = self.topology.get_link_between(chosen_path[idx], chosen_path[idx + 1])
                link_ids.append(link.id)
                link.traffic_mbps += demand.demand_mbps
            demand.active_link_ids = link_ids
            demand.connected = True

        # Pass 2: Compute actual delivered throughput, congestion tail-drops, and latency per demand
        total_demanded = 0.0
        total_delivered = 0.0
        total_dropped = 0.0
        connected_count = 0
        disconnected_count = 0
        details: dict[str, dict[str, Any]] = {}

        for demand in demands:
            total_demanded += demand.demand_mbps
            if not demand.connected:
                total_dropped += demand.demand_mbps
                disconnected_count += 1
                details[demand.id] = {
                    "connected": False,
                    "path": [],
                    "delivered_mbps": 0.0,
                    "loss_pct": 100.0,
                }
                continue

            connected_count += 1
            stats = self.routing.compute_path_stats(demand.active_path, metric=metric)

            # Calculate congestion drop ratio on any oversubscribed link along the path
            delivery_factor = 1.0
            for link_id in demand.active_link_ids:
                link = self.topology.get_link(link_id)
                if link.traffic_mbps > link.bandwidth_mbps:
                    link_accept_ratio = link.bandwidth_mbps / link.traffic_mbps
                    delivery_factor = min(delivery_factor, link_accept_ratio)

            # Also apply explicit link packet loss
            explicit_survival = max(0.0, 1.0 - (stats.cumulative_packet_loss_pct / 100.0))
            combined_survival = delivery_factor * explicit_survival
            demand.delivered_mbps = round(demand.demand_mbps * combined_survival, 4)
            demand.dropped_mbps = round(demand.demand_mbps - demand.delivered_mbps, 4)
            demand.latency_ms = stats.total_latency_ms
            demand.packet_loss_pct = round((1.0 - combined_survival) * 100.0, 4)

            total_delivered += demand.delivered_mbps
            total_dropped += demand.dropped_mbps
            details[demand.id] = {
                "connected": True,
                "path": demand.active_path,
                "latency_ms": demand.latency_ms,
                "delivered_mbps": demand.delivered_mbps,
                "loss_pct": demand.packet_loss_pct,
            }

        return FlowAllocationSummary(
            demands=demands,
            total_demanded_mbps=round(total_demanded, 4),
            total_delivered_mbps=round(total_delivered, 4),
            total_dropped_mbps=round(total_dropped, 4),
            connected_demands=connected_count,
            disconnected_demands=disconnected_count,
            route_details=details,
        )

    def _is_path_operational(self, path: list[str]) -> bool:
        if len(path) < 1:
            return False
        for node_id in path:
            if self.topology.get_node(node_id).state == OperationalState.DOWN:
                return False
        for idx in range(len(path) - 1):
            link = self.topology.get_link_between(path[idx], path[idx + 1])
            if link.state == OperationalState.DOWN:
                return False
        return True


def build_default_demands(topology: TopologyEngine) -> list[TrafficDemand]:
    """Generate deterministic baseline traffic demands matching the topology's endpoints/core."""
    endpoints = [n.id for n in topology.list_nodes() if n.node_type.value == "endpoint"]
    routers = [n.id for n in topology.list_nodes() if n.node_type.value == "router"]

    demands: list[TrafficDemand] = []
    if len(endpoints) >= 2:
        for idx in range(len(endpoints)):
            src = endpoints[idx]
            dst = endpoints[(idx + 1) % len(endpoints)]
            if src != dst:
                demands.append(
                    TrafficDemand(
                        id=f"flow_{src}_{dst}",
                        source=src,
                        target=dst,
                        demand_mbps=280.0 + (idx * 35.0),
                        priority=3,
                    )
                )
    if len(routers) >= 2:
        demands.append(
            TrafficDemand(
                id=f"flow_{routers[0]}_{routers[-1]}",
                source=routers[0],
                target=routers[-1],
                demand_mbps=220.0,
                priority=2,
            )
        )
        if len(routers) >= 4:
            demands.append(
                TrafficDemand(
                    id=f"flow_{routers[1]}_{routers[2]}",
                    source=routers[1],
                    target=routers[2],
                    demand_mbps=200.0,
                    priority=2,
                )
            )
    if not demands:
        nodes = [n.id for n in topology.list_nodes()]
        if len(nodes) >= 2:
            demands.append(
                TrafficDemand(
                    id=f"flow_{nodes[0]}_{nodes[-1]}",
                    source=nodes[0],
                    target=nodes[-1],
                    demand_mbps=200.0,
                    priority=2,
                )
            )
    return demands


def sample_traffic_burst(
    demands: list[TrafficDemand],
    rng: np.random.Generator,
    scale_min: float = 0.85,
    scale_max: float = 1.15,
) -> list[TrafficDemand]:
    """Return a copy of demands with bounded stochastic load variation."""
    varied: list[TrafficDemand] = []
    for d in demands:
        factor = float(rng.uniform(scale_min, scale_max))
        varied.append(
            TrafficDemand(
                id=d.id,
                source=d.source,
                target=d.target,
                demand_mbps=round(max(10.0, d.demand_mbps * factor), 2),
                priority=d.priority,
            )
        )
    return varied
