"""Traffic generation and network failure injection modules."""

from aegisnet.simulation.failures import FailureEvent, FailureSimulator
from aegisnet.simulation.traffic import (
    FlowAllocationSummary,
    TrafficDemand,
    TrafficSimulator,
    build_default_demands,
    sample_traffic_burst,
)

__all__ = [
    "FailureEvent",
    "FailureSimulator",
    "FlowAllocationSummary",
    "TrafficDemand",
    "TrafficSimulator",
    "build_default_demands",
    "sample_traffic_burst",
]
