"""Data models for network nodes, links, and topology snapshots."""

import ipaddress
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from aegisnet.core.enums import NodeType, OperationalState


class NetworkNode(BaseModel):
    """Represents a router, switch, endpoint, or SDN controller in the topology."""

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    node_type: NodeType = NodeType.ROUTER
    ip_address: str = Field(default="10.0.0.1")
    ipv6_address: str | None = Field(default=None)
    asn: int | None = Field(default=None, ge=1, le=4294967295)
    zone: str = Field(default="core")
    capacity_gbps: float = Field(default=40.0, gt=0.0)
    processing_delay_ms: float = Field(default=0.2, ge=0.0)
    state: OperationalState = OperationalState.UP
    x: float = 0.0
    y: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("ip_address")
    @classmethod
    def validate_ipv4_or_ip(cls, value: str) -> str:
        ipaddress.ip_interface(value)
        return value

    @field_validator("ipv6_address")
    @classmethod
    def validate_ipv6(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = ipaddress.ip_interface(value)
        if parsed.version != 6:
            raise ValueError(f"Expected IPv6 address, got IPv{parsed.version}: {value}")
        return value


class NetworkLink(BaseModel):
    """Represents a physical or logical link connecting two network nodes."""

    id: str = Field(min_length=1, max_length=64)
    source: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=64)
    bandwidth_mbps: float = Field(default=1000.0, gt=0.0)
    base_latency_ms: float = Field(default=2.0, gt=0.0)
    jitter_ms: float = Field(default=0.1, ge=0.0)
    packet_loss_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    traffic_mbps: float = Field(default=0.0, ge=0.0)
    igp_cost: float | None = Field(default=None, gt=0.0)
    state: OperationalState = OperationalState.UP
    is_bidirectional: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_endpoints_and_cost(self) -> "NetworkLink":
        if self.source == self.target:
            raise ValueError("Self-loop links are not supported in topology graph.")
        if self.igp_cost is None:
            # Standard reference-bandwidth OSPF-style cost (100 Gbps reference)
            self.igp_cost = round(max(1.0, 100_000.0 / self.bandwidth_mbps), 4)
        return self

    @property
    def utilization_pct(self) -> float:
        """Current link utilization percentage (can exceed 100% when oversubscribed)."""
        return round((self.traffic_mbps / self.bandwidth_mbps) * 100.0, 4)

    @property
    def available_bandwidth_mbps(self) -> float:
        """Remaining spare capacity before saturation."""
        return max(0.0, self.bandwidth_mbps - self.traffic_mbps)

    @property
    def effective_latency_ms(self) -> float:
        """Base propagation delay plus M/M/1-inspired queuing penalty under load."""
        if self.state == OperationalState.DOWN:
            return float("inf")
        rho = min(0.98, self.traffic_mbps / self.bandwidth_mbps)
        queuing_factor = 1.0 + (rho * rho) / max(0.02, 1.0 - rho) * 0.5
        degraded_penalty = 1.5 if self.state == OperationalState.DEGRADED else 1.0
        return round(self.base_latency_ms * queuing_factor * degraded_penalty, 4)


class TopologySnapshot(BaseModel):
    """Serializable point-in-time snapshot of the full network topology."""

    name: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    nodes: list[NetworkNode]
    links: list[NetworkLink]
    metadata: dict[str, Any] = Field(default_factory=dict)
