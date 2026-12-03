"""Network Failure Simulation Engine for link, node, congestion, and partition faults."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import networkx as nx
from pydantic import BaseModel, Field

from aegisnet.core.enums import FailureType, OperationalState
from aegisnet.core.exceptions import SimulationError
from aegisnet.core.logging import get_logger
from aegisnet.topology.engine import TopologyEngine

logger = get_logger("simulation.failures")


class FailureEvent(BaseModel):
    """Immutable audit record of an injected network failure and its resolution."""

    event_id: str = Field(default_factory=lambda: f"fail-{uuid.uuid4().hex[:8]}")
    failure_type: FailureType
    target_ids: list[str]
    description: str
    injected_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    resolved_at: datetime | None = None
    injected_step: int = 0
    resolved_step: int | None = None
    active: bool = True
    metadata: dict[str, float | int | str] = Field(default_factory=dict)

    @property
    def service_interruption_ms(self) -> float | None:
        if self.resolved_at is None:
            return None
        return round((self.resolved_at - self.injected_at).total_seconds() * 1000.0, 3)


class FailureSimulator:
    """Injects and clears reproducible network faults on a TopologyEngine."""

    def __init__(self, topology: TopologyEngine) -> None:
        self.topology = topology
        self.events: list[FailureEvent] = []
        self._congestion_baselines: dict[str, tuple[float, float, float, OperationalState]] = {}

    def active_failures(self) -> list[FailureEvent]:
        return [e for e in self.events if e.active]

    def inject_link_failure(self, link_id: str, step: int = 0) -> FailureEvent:
        link = self.topology.get_link(link_id)
        if link.state == OperationalState.DOWN:
            raise SimulationError(f"Link '{link_id}' is already DOWN.")
        self.topology.update_link_state(link_id, OperationalState.DOWN)
        event = FailureEvent(
            failure_type=FailureType.LINK_DOWN,
            target_ids=[link_id],
            description=f"Link {link_id} ({link.source}<->{link.target}) failed.",
            injected_step=step,
        )
        self.events.append(event)
        logger.warning(
            "Injected link failure", extra={"context": {"link_id": link_id, "step": step}}
        )
        return event

    def restore_link(self, link_id: str, step: int = 0) -> FailureEvent | None:
        self.topology.get_link(link_id)
        self.topology.update_link_state(link_id, OperationalState.UP)
        resolved_event: FailureEvent | None = None
        for event in reversed(self.events):
            if event.active and link_id in event.target_ids:
                event.active = False
                event.resolved_at = datetime.now(UTC)
                event.resolved_step = step
                resolved_event = event
                break
        logger.info("Restored link", extra={"context": {"link_id": link_id, "step": step}})
        return resolved_event

    def inject_node_failure(self, node_id: str, step: int = 0) -> FailureEvent:
        node = self.topology.get_node(node_id)
        if node.state == OperationalState.DOWN:
            raise SimulationError(f"Node '{node_id}' is already DOWN.")
        self.topology.update_node_state(node_id, OperationalState.DOWN)
        incident_links = [
            link.id
            for link in self.topology.list_links()
            if link.source == node_id or link.target == node_id
        ]
        for link_id in incident_links:
            self.topology.update_link_state(link_id, OperationalState.DOWN)
        event = FailureEvent(
            failure_type=FailureType.NODE_DOWN,
            target_ids=[node_id],
            description=f"Node {node_id} ({node.node_type.value}) failed; {len(incident_links)} incident links impacted.",
            injected_step=step,
            metadata={"incident_link_count": len(incident_links)},
        )
        self.events.append(event)
        logger.warning(
            "Injected node failure", extra={"context": {"node_id": node_id, "step": step}}
        )
        return event

    def restore_node(self, node_id: str, step: int = 0) -> FailureEvent | None:
        self.topology.get_node(node_id)
        self.topology.update_node_state(node_id, OperationalState.UP)
        for link in self.topology.list_links():
            if link.source == node_id or link.target == node_id:
                other_id = link.target if link.source == node_id else link.source
                if self.topology.get_node(other_id).state != OperationalState.DOWN:
                    self.topology.update_link_state(link.id, OperationalState.UP)
        resolved_event: FailureEvent | None = None
        for event in reversed(self.events):
            if (
                event.active
                and event.failure_type == FailureType.NODE_DOWN
                and node_id in event.target_ids
            ):
                event.active = False
                event.resolved_at = datetime.now(UTC)
                event.resolved_step = step
                resolved_event = event
                break
        logger.info("Restored node", extra={"context": {"node_id": node_id, "step": step}})
        return resolved_event

    def inject_congestion(
        self,
        link_id: str,
        injected_load_mbps: float,
        extra_latency_ms: float = 18.0,
        extra_loss_pct: float = 2.5,
        step: int = 0,
    ) -> FailureEvent:
        link = self.topology.get_link(link_id)
        if link.state == OperationalState.DOWN:
            raise SimulationError(f"Cannot inject congestion on DOWN link '{link_id}'.")
        if link_id not in self._congestion_baselines:
            self._congestion_baselines[link_id] = (
                link.traffic_mbps,
                link.base_latency_ms,
                link.packet_loss_pct,
                link.state,
            )
        self.topology.update_link_metrics(
            link_id,
            traffic_mbps=link.traffic_mbps + injected_load_mbps,
            base_latency_ms=link.base_latency_ms + extra_latency_ms,
            packet_loss_pct=min(100.0, link.packet_loss_pct + extra_loss_pct),
        )
        self.topology.update_link_state(link_id, OperationalState.DEGRADED)
        event = FailureEvent(
            failure_type=FailureType.CONGESTION,
            target_ids=[link_id],
            description=(
                f"Congestion injected on {link_id}: +{injected_load_mbps} Mbps, "
                f"+{extra_latency_ms} ms, +{extra_loss_pct}% loss."
            ),
            injected_step=step,
            metadata={
                "injected_load_mbps": injected_load_mbps,
                "extra_latency_ms": extra_latency_ms,
                "extra_loss_pct": extra_loss_pct,
            },
        )
        self.events.append(event)
        logger.warning("Injected congestion", extra={"context": {"link_id": link_id, "step": step}})
        return event

    def clear_congestion(self, link_id: str, step: int = 0) -> FailureEvent | None:
        self.topology.get_link(link_id)
        if link_id in self._congestion_baselines:
            traf, lat, loss, prev_state = self._congestion_baselines.pop(link_id)
            self.topology.update_link_metrics(
                link_id, traffic_mbps=traf, base_latency_ms=lat, packet_loss_pct=loss
            )
            self.topology.update_link_state(link_id, prev_state)
        resolved_event: FailureEvent | None = None
        for event in reversed(self.events):
            if (
                event.active
                and event.failure_type == FailureType.CONGESTION
                and link_id in event.target_ids
            ):
                event.active = False
                event.resolved_at = datetime.now(UTC)
                event.resolved_step = step
                resolved_event = event
                break
        return resolved_event

    def inject_partition(
        self,
        cut_link_ids: list[str] | None = None,
        step: int = 0,
    ) -> FailureEvent:
        """Partition the active topology by failing specified cut links or computing a min edge-cut."""
        g = self.topology.active_graph()
        if not nx.is_connected(g):
            raise SimulationError("Topology is already partitioned.")

        selected_links: list[str]
        if cut_link_ids:
            selected_links = list(cut_link_ids)
        else:
            edge_cut = nx.minimum_edge_cut(g)
            selected_links = [self.topology.get_link_between(u, v).id for u, v in edge_cut]

        for link_id in selected_links:
            self.topology.update_link_state(link_id, OperationalState.DOWN)

        components = self.topology.get_connected_components(active_only=True)
        event = FailureEvent(
            failure_type=FailureType.PARTITION,
            target_ids=selected_links,
            description=(
                f"Network partition induced by failing {len(selected_links)} cut links; "
                f"resulting components: {len(components)}."
            ),
            injected_step=step,
            metadata={"component_count": len(components)},
        )
        self.events.append(event)
        logger.warning(
            "Injected network partition",
            extra={"context": {"cut_links": selected_links, "components": len(components)}},
        )
        return event

    def restore_all(self, step: int = 0) -> int:
        """Restore all failed nodes, links, and congestion conditions."""
        restored = 0
        for node in self.topology.list_nodes():
            if node.state != OperationalState.UP:
                self.topology.update_node_state(node.id, OperationalState.UP)
                restored += 1
        for link_id in list(self._congestion_baselines.keys()):
            self.clear_congestion(link_id, step=step)
            restored += 1
        for link in self.topology.list_links():
            if link.state != OperationalState.UP:
                self.topology.update_link_state(link.id, OperationalState.UP)
                restored += 1
        for event in self.events:
            if event.active:
                event.active = False
                event.resolved_at = datetime.now(UTC)
                event.resolved_step = step
        return restored
