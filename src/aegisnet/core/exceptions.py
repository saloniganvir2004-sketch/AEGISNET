"""Typed domain exceptions for AEGISNET."""


class AegisNetError(Exception):
    """Base exception for all AEGISNET errors."""


class TopologyError(AegisNetError):
    """Raised on invalid topology definitions or mutations."""


class NodeNotFoundError(TopologyError):
    """Raised when a referenced network node does not exist."""


class LinkNotFoundError(TopologyError):
    """Raised when a referenced network link does not exist."""


class DuplicateEntityError(TopologyError):
    """Raised when attempting to add a node or link that already exists."""


class RoutingError(AegisNetError):
    """Raised when route computation fails."""


class NoPathAvailableError(RoutingError):
    """Raised when no operational path exists between source and target."""


class SimulationError(AegisNetError):
    """Raised when traffic or failure simulation fails."""


class RecoveryError(AegisNetError):
    """Raised when autonomous recovery encounters an unrecoverable error."""


class ExperimentError(AegisNetError):
    """Raised when loading or running an experiment fails."""
