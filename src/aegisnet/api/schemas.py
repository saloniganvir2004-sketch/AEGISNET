"""Pydantic request and response schemas for the AEGISNET REST API."""

from pydantic import BaseModel, Field

from aegisnet.core.enums import FailureType, OperationalState, RoutingMetric
from aegisnet.digital_twin.twin import TwinFaultSpec


class PresetLoadRequest(BaseModel):
    preset_name: str = "mesh_core"


class StateUpdateRequest(BaseModel):
    state: OperationalState


class RouteQueryRequest(BaseModel):
    source: str
    target: str
    metric: RoutingMetric = RoutingMetric.CONGESTION_AWARE
    k: int = Field(default=3, ge=1, le=10)


class LinkFailureRequest(BaseModel):
    link_id: str


class NodeFailureRequest(BaseModel):
    node_id: str


class CongestionRequest(BaseModel):
    link_id: str
    injected_load_mbps: float = Field(default=900.0, gt=0.0)
    extra_latency_ms: float = Field(default=25.0, ge=0.0)
    extra_loss_pct: float = Field(default=3.0, ge=0.0, le=100.0)


class PartitionRequest(BaseModel):
    cut_link_ids: list[str] | None = None


class RecoveryRequest(BaseModel):
    metric: RoutingMetric = RoutingMetric.CONGESTION_AWARE


class FaultDetectorTrainRequest(BaseModel):
    preset_name: str = "mesh_core"
    n_normal: int = Field(default=160, ge=20, le=1000)
    n_faulty: int = Field(default=100, ge=20, le=1000)
    contamination: float = Field(default=0.08, gt=0.0, lt=0.5)
    seed: int = 42


class DigitalTwinRequest(BaseModel):
    faults: list[TwinFaultSpec]
    strategies: list[RoutingMetric] | None = None
    traffic_scale: float = Field(default=1.0, gt=0.1, le=5.0)


class RLBenchmarkRequest(BaseModel):
    preset_name: str = "mesh_core"
    total_timesteps: int = Field(default=4096, ge=512, le=100000)
    n_eval_episodes: int = Field(default=10, ge=3, le=50)
    seed: int = 42


class FailureInjectionQuickRequest(BaseModel):
    failure_type: FailureType
    target_id: str | None = None
    cut_link_ids: list[str] | None = None
    injected_load_mbps: float = 900.0
    extra_latency_ms: float = 25.0
    extra_loss_pct: float = 3.0
