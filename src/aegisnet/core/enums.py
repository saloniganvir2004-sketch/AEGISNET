"""Core domain enumerations for AEGISNET."""

from enum import StrEnum


class NodeType(StrEnum):
    """Supported network node roles."""

    ROUTER = "router"
    SWITCH = "switch"
    ENDPOINT = "endpoint"
    CONTROLLER = "controller"


class OperationalState(StrEnum):
    """Operational state of a network node or link."""

    UP = "up"
    DEGRADED = "degraded"
    DOWN = "down"


class RoutingMetric(StrEnum):
    """Link weight calculation modes for path selection."""

    HOPS = "hops"
    LATENCY = "latency"
    IGP_COST = "igp_cost"
    COMPOSITE = "composite"
    CONGESTION_AWARE = "congestion_aware"


class FailureType(StrEnum):
    """Types of injectable network faults."""

    LINK_DOWN = "link_down"
    NODE_DOWN = "node_down"
    CONGESTION = "congestion"
    PARTITION = "partition"


class RecoveryStatus(StrEnum):
    """Outcome of an autonomous recovery attempt."""

    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    NO_ALTERNATIVE = "no_alternative"
    NO_ACTION_NEEDED = "no_action_needed"


class HealthStatus(StrEnum):
    """Overall network health classification."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    CRITICAL = "critical"
    PARTITIONED = "partitioned"
