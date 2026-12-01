"""In-memory and database-backed runtime state coordinator for AEGISNET API."""

from __future__ import annotations

import json
from threading import RLock
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from aegisnet.analytics.metrics import ResilienceAnalyticsEngine, ResilienceSummary
from aegisnet.core.config import Settings, get_settings
from aegisnet.core.enums import RoutingMetric
from aegisnet.database.models import (
    ExperimentRunRecord,
    FailureEventRecord,
    RecoveryEventRecord,
)
from aegisnet.database.session import build_engine, create_session_factory, init_db
from aegisnet.digital_twin.twin import NetworkDigitalTwin
from aegisnet.experiments.runner import ExperimentOutcome, ExperimentRunner
from aegisnet.fault_detection.detector import (
    AnomalyPrediction,
    DetectionEvaluationReport,
    PredictiveFaultDetector,
)
from aegisnet.monitoring.health import NetworkHealthEngine, NetworkHealthSnapshot
from aegisnet.recovery.engine import AutonomousRecoveryEngine, RecoveryEvent
from aegisnet.routing.engine import RoutingEngine
from aegisnet.simulation.failures import FailureEvent, FailureSimulator
from aegisnet.simulation.traffic import (
    FlowAllocationSummary,
    TrafficDemand,
    TrafficSimulator,
    build_default_demands,
)
from aegisnet.topology.engine import TopologyEngine
from aegisnet.topology.presets import build_preset_topology


class PlatformState:
    """Thread-safe service state uniting Level 1 and Level 2 engines."""

    def __init__(self, settings: Settings | None = None, database_url: str | None = None) -> None:
        self.settings = settings or get_settings()
        self._lock = RLock()
        self.db_engine = build_engine(database_url or self.settings.database_url)
        init_db(self.db_engine)
        self.session_factory: sessionmaker[Session] = create_session_factory(self.db_engine)

        self.step: int = 0
        self.preset_name: str = "mesh_core"
        self.topology: TopologyEngine = build_preset_topology(self.preset_name)
        self.routing = RoutingEngine(self.topology)
        self.traffic = TrafficSimulator(self.topology, self.routing)
        self.failures = FailureSimulator(self.topology)
        self.health = NetworkHealthEngine(
            sla_latency_ms=self.settings.sla_max_latency_ms,
            sla_loss_pct=self.settings.sla_max_loss_pct,
            congestion_threshold_pct=self.settings.sla_max_utilization_pct,
        )
        self.recovery = AutonomousRecoveryEngine(
            self.topology,
            self.routing,
            self.traffic,
            self.health,
            sla_max_latency_ms=self.settings.sla_max_latency_ms,
            sla_max_loss_pct=self.settings.sla_max_loss_pct,
            sla_max_utilization_pct=self.settings.sla_max_utilization_pct,
        )
        self.digital_twin = NetworkDigitalTwin(self.topology)
        self.analytics = ResilienceAnalyticsEngine()
        self.detector = PredictiveFaultDetector(
            contamination=self.settings.anomaly_contamination,
            random_state=self.settings.random_seed,
        )
        self.last_detection_report: DetectionEvaluationReport | None = None
        self.experiments = ExperimentRunner(
            scenarios_dir=self.settings.experiments_dir / "scenarios",
            results_dir=self.settings.experiments_dir / "results",
            models_dir=self.settings.models_dir,
        )
        self.demands: list[TrafficDemand] = build_default_demands(self.topology)
        self.last_flow_summary: FlowAllocationSummary = self.traffic.allocate_demands(
            self.demands, metric=self.settings.default_metric
        )
        self.last_health: NetworkHealthSnapshot = self.health.evaluate(
            self.topology, self.last_flow_summary, step=self.step, record=True
        )

    def load_preset(self, preset_name: str) -> dict[str, Any]:
        with self._lock:
            self.preset_name = preset_name
            self.step = 0
            self.topology = build_preset_topology(preset_name)
            self.routing = RoutingEngine(self.topology)
            self.traffic = TrafficSimulator(self.topology, self.routing)
            self.failures = FailureSimulator(self.topology)
            self.health = NetworkHealthEngine(
                sla_latency_ms=self.settings.sla_max_latency_ms,
                sla_loss_pct=self.settings.sla_max_loss_pct,
                congestion_threshold_pct=self.settings.sla_max_utilization_pct,
            )
            self.recovery = AutonomousRecoveryEngine(
                self.topology,
                self.routing,
                self.traffic,
                self.health,
                sla_max_latency_ms=self.settings.sla_max_latency_ms,
                sla_max_loss_pct=self.settings.sla_max_loss_pct,
                sla_max_utilization_pct=self.settings.sla_max_utilization_pct,
            )
            self.digital_twin = NetworkDigitalTwin(self.topology)
            self.demands = build_default_demands(self.topology)
            self.last_flow_summary = self.traffic.allocate_demands(
                self.demands, metric=self.settings.default_metric
            )
            self.last_health = self.health.evaluate(
                self.topology, self.last_flow_summary, step=self.step, record=True
            )
            return self.topology.to_dict()

    def refresh_telemetry(
        self,
        *,
        metric: RoutingMetric | None = None,
        preserve_existing_paths: bool = True,
        increment_step: bool = True,
    ) -> NetworkHealthSnapshot:
        with self._lock:
            if increment_step:
                self.step += 1
            chosen_metric = metric or self.settings.default_metric
            self.last_flow_summary = self.traffic.allocate_demands(
                self.demands,
                metric=chosen_metric,
                preserve_existing_paths=preserve_existing_paths,
            )
            self.last_health = self.health.evaluate(
                self.topology,
                self.last_flow_summary,
                step=self.step,
                active_failure_count=len(self.failures.active_failures()),
                record=True,
            )
            return self.last_health

    def persist_failure(self, event: FailureEvent) -> None:
        with self.session_factory() as db:
            db.add(
                FailureEventRecord(
                    event_id=event.event_id,
                    failure_type=event.failure_type.value,
                    targets_json=json.dumps(event.target_ids),
                    description=event.description,
                    injected_step=event.injected_step,
                    resolved_step=event.resolved_step,
                    active=event.active,
                )
            )
            db.commit()

    def persist_recovery(self, event: RecoveryEvent) -> None:
        with self.session_factory() as db:
            db.add(
                RecoveryEventRecord(
                    event_id=event.event_id,
                    status=event.status.value,
                    metric_used=event.metric_used.value,
                    recovery_time_ms=event.recovery_time_ms,
                    pre_availability_pct=event.pre_availability_pct,
                    post_availability_pct=event.post_availability_pct,
                    validation_passed=event.validation_passed,
                    details_json=json.dumps(event.model_dump(mode="json")),
                )
            )
            db.commit()

    def persist_experiment(self, outcome: ExperimentOutcome) -> None:
        with self.session_factory() as db:
            db.add(
                ExperimentRunRecord(
                    scenario_id=outcome.scenario_id,
                    scenario_name=outcome.name,
                    topology_preset=outcome.configuration.topology_preset,
                    status="completed",
                    summary_json=json.dumps(
                        outcome.resilience_metrics.model_dump(mode="json")
                        if outcome.resilience_metrics
                        else {}
                    ),
                    result_path=outcome.result_file,
                )
            )
            db.commit()

    def get_resilience_summary(self) -> ResilienceSummary:
        with self._lock:
            return self.analytics.compute_summary(
                self.topology,
                self.demands,
                self.health.history,
                self.failures.events,
                self.recovery.history,
            )

    def predict_current_anomaly(self) -> AnomalyPrediction | None:
        with self._lock:
            if not self.detector.is_fitted:
                return None
            prev = self.health.history[-2] if len(self.health.history) >= 2 else None
            return self.detector.detect_snapshot(self.last_health, prev)
