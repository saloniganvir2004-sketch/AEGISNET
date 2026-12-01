"""Core configuration, logging, enums, and exceptions."""

from aegisnet.core.config import Settings, get_settings
from aegisnet.core.enums import (
    FailureType,
    HealthStatus,
    NodeType,
    OperationalState,
    RecoveryStatus,
    RoutingMetric,
)
from aegisnet.core.exceptions import (
    AegisNetError,
    DuplicateEntityError,
    ExperimentError,
    LinkNotFoundError,
    NodeNotFoundError,
    NoPathAvailableError,
    RecoveryError,
    RoutingError,
    SimulationError,
    TopologyError,
)
from aegisnet.core.logging import configure_logging, get_logger

__all__ = [
    "AegisNetError",
    "DuplicateEntityError",
    "ExperimentError",
    "FailureType",
    "HealthStatus",
    "LinkNotFoundError",
    "NoPathAvailableError",
    "NodeNotFoundError",
    "NodeType",
    "OperationalState",
    "RecoveryError",
    "RecoveryStatus",
    "RoutingError",
    "RoutingMetric",
    "Settings",
    "SimulationError",
    "TopologyError",
    "configure_logging",
    "get_logger",
    "get_settings",
]
