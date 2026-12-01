"""Reproducible Network Experiment Runner supporting YAML scenarios 1 through 10."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from pydantic import BaseModel, Field

from aegisnet.analytics.metrics import ResilienceAnalyticsEngine, ResilienceSummary
from aegisnet.core.enums import RoutingMetric
from aegisnet.core.exceptions import ExperimentError
from aegisnet.core.logging import get_logger
from aegisnet.digital_twin.twin import NetworkDigitalTwin, TwinFaultSpec
from aegisnet.fault_detection.detector import PredictiveFaultDetector
from aegisnet.fault_detection.features import generate_telemetry_dataset
from aegisnet.intelligence.rl_agent import train_and_benchmark_rl_agent
from aegisnet.monitoring.health import NetworkHealthEngine, NetworkHealthSnapshot
from aegisnet.recovery.engine import AutonomousRecoveryEngine, RecoveryEvent
from aegisnet.routing.engine import RoutingEngine
from aegisnet.simulation.failures import FailureEvent, FailureSimulator
from aegisnet.simulation.traffic import TrafficSimulator, build_default_demands
from aegisnet.topology.presets import build_preset_topology

logger = get_logger("experiments.runner")


class ExperimentScenarioConfig(BaseModel):
    """YAML-loaded configuration for a reproducible AEGISNET experiment."""

    scenario_id: str
    name: str
    description: str
    mode: str = "simulation"  # simulation | rl_benchmark | anomaly_detection | digital_twin
    topology_preset: str = "mesh_core"
    routing_metric: RoutingMetric = RoutingMetric.CONGESTION_AWARE
    auto_recover: bool = True
    seed: int = 42
    steps: list[dict[str, Any]] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)


class ExperimentOutcome(BaseModel):
    """Complete reproducible record of an executed experiment."""

    scenario_id: str
    name: str
    description: str
    mode: str
    executed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    configuration: ExperimentScenarioConfig
    initial_topology: dict[str, Any]
    final_topology: dict[str, Any]
    baseline_routing_comparison: dict[str, Any] = Field(default_factory=dict)
    failure_events: list[FailureEvent] = Field(default_factory=list)
    state_transitions: list[NetworkHealthSnapshot] = Field(default_factory=list)
    recovery_events: list[RecoveryEvent] = Field(default_factory=list)
    resilience_metrics: ResilienceSummary | None = None
    extra_results: dict[str, Any] = Field(default_factory=dict)
    result_file: str | None = None


class ExperimentRunner:
    """Loads YAML experiment scenarios, executes them deterministically, and persists JSON results."""

    def __init__(
        self,
        scenarios_dir: Path = Path("experiments/scenarios"),
        results_dir: Path = Path("experiments/results"),
        models_dir: Path = Path("models"),
    ) -> None:
        self.scenarios_dir = scenarios_dir
        self.results_dir = results_dir
        self.models_dir = models_dir

    def list_scenarios(self) -> list[ExperimentScenarioConfig]:
        if not self.scenarios_dir.exists():
            return []
        configs: list[ExperimentScenarioConfig] = []
        for path in sorted(self.scenarios_dir.glob("*.yaml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            configs.append(ExperimentScenarioConfig.model_validate(data))
        return configs

    def load_scenario(self, scenario_id: str) -> ExperimentScenarioConfig:
        for cfg in self.list_scenarios():
            if cfg.scenario_id == scenario_id:
                return cfg
        raise ExperimentError(f"Scenario '{scenario_id}' not found in {self.scenarios_dir}")

    def run_scenario(
        self,
        scenario_id: str,
        save_result: bool = True,
    ) -> ExperimentOutcome:
        cfg = self.load_scenario(scenario_id)
        logger.info("Starting experiment", extra={"context": {"scenario_id": cfg.scenario_id}})

        topo = build_preset_topology(cfg.topology_preset)
        initial_topology = topo.to_dict()
        routing = RoutingEngine(topo)
        traffic = TrafficSimulator(topo, routing)
        failures = FailureSimulator(topo)
        health = NetworkHealthEngine()
        recovery = AutonomousRecoveryEngine(topo, routing, traffic, health)
        analytics = ResilienceAnalyticsEngine()
        demands = build_default_demands(topo)

        # Baseline algorithm comparison between primary endpoints if available
        endpoints = [n.id for n in topo.list_nodes() if n.node_type.value == "endpoint"]
        baseline_cmp: dict[str, Any] = {}
        if len(endpoints) >= 2:
            cmp = routing.compare_algorithms(endpoints[0], endpoints[1])
            baseline_cmp = cmp.model_dump(mode="json")

        # Step 0: Initial steady-state allocation
        init_summary = traffic.allocate_demands(demands, metric=cfg.routing_metric)
        health.evaluate(topo, init_summary, step=0, record=True)

        extra_results: dict[str, Any] = {}

        if cfg.mode == "rl_benchmark":
            timesteps = int(cfg.parameters.get("total_timesteps", 6144))
            eval_eps = int(cfg.parameters.get("n_eval_episodes", 15))
            rl_report = train_and_benchmark_rl_agent(
                preset_name=cfg.topology_preset,
                total_timesteps=timesteps,
                n_eval_episodes=eval_eps,
                seed=cfg.seed,
                save_path=self.models_dir / f"{cfg.scenario_id}_ppo.zip",
            )
            extra_results["rl_benchmark"] = rl_report.model_dump(mode="json")

        elif cfg.mode == "anomaly_detection":
            n_normal = int(cfg.parameters.get("n_normal", 160))
            n_faulty = int(cfg.parameters.get("n_faulty", 100))
            contamination = float(cfg.parameters.get("contamination", 0.08))
            X, y_bin, y_labels = generate_telemetry_dataset(
                preset_name=cfg.topology_preset,
                n_normal=n_normal,
                n_faulty=n_faulty,
                seed=cfg.seed,
            )
            normal_idx = np.where(y_bin == 0)[0]
            fault_idx = np.where(y_bin == 1)[0]
            rng = np.random.default_rng(cfg.seed)
            rng.shuffle(normal_idx)
            rng.shuffle(fault_idx)

            split_n = int(len(normal_idx) * 0.7)
            split_f = int(len(fault_idx) * 0.6)
            train_normal = X[normal_idx[:split_n]]

            train_all_idx = np.concatenate([normal_idx[:split_n], fault_idx[:split_f]])
            test_all_idx = np.concatenate([normal_idx[split_n:], fault_idx[split_f:]])

            detector = PredictiveFaultDetector(contamination=contamination, random_state=cfg.seed)
            detector.fit_normal(train_normal)
            detector.fit_supervised(X[train_all_idx], [y_labels[i] for i in train_all_idx])
            detector.save(self.models_dir / f"{cfg.scenario_id}_detector.joblib")

            report = detector.evaluate(
                X[test_all_idx],
                y_bin[test_all_idx],
                [y_labels[i] for i in test_all_idx],
            )
            extra_results["anomaly_detection_evaluation"] = report.model_dump(mode="json")

        elif cfg.mode == "digital_twin":
            twin = NetworkDigitalTwin(topo)
            fault_specs = [TwinFaultSpec.model_validate(f) for f in cfg.parameters.get("twin_faults", [])]
            twin_report = twin.simulate_what_if(demands, fault_specs)
            extra_results["digital_twin_report"] = twin_report.model_dump(mode="json")

        # Execute timeline steps (simulation & recovery scenarios)
        for step_cfg in cfg.steps:
            step_num = int(step_cfg.get("step", 1))
            action = step_cfg.get("action")

            if action == "steady":
                summary = traffic.allocate_demands(demands, metric=cfg.routing_metric)
                health.evaluate(
                    topo,
                    summary,
                    step=step_num,
                    active_failure_count=len(failures.active_failures()),
                    record=True,
                )
            elif action == "fail_link":
                failures.inject_link_failure(str(step_cfg["target"]), step=step_num)
                self._post_fault_step(
                    topo, traffic, failures, health, recovery, demands, cfg, step_num
                )
            elif action == "fail_links":
                for target in step_cfg.get("targets", []):
                    failures.inject_link_failure(str(target), step=step_num)
                self._post_fault_step(
                    topo, traffic, failures, health, recovery, demands, cfg, step_num
                )
            elif action == "fail_node":
                failures.inject_node_failure(str(step_cfg["target"]), step=step_num)
                self._post_fault_step(
                    topo, traffic, failures, health, recovery, demands, cfg, step_num
                )
            elif action == "inject_congestion":
                failures.inject_congestion(
                    str(step_cfg["target"]),
                    injected_load_mbps=float(step_cfg.get("load_mbps", 900.0)),
                    extra_latency_ms=float(step_cfg.get("extra_latency_ms", 25.0)),
                    extra_loss_pct=float(step_cfg.get("extra_loss_pct", 3.0)),
                    step=step_num,
                )
                self._post_fault_step(
                    topo, traffic, failures, health, recovery, demands, cfg, step_num
                )
            elif action == "inject_partition":
                cut_links = step_cfg.get("cut_links")
                failures.inject_partition(cut_link_ids=cut_links, step=step_num)
                self._post_fault_step(
                    topo, traffic, failures, health, recovery, demands, cfg, step_num
                )
            elif action == "restore_link":
                failures.restore_link(str(step_cfg["target"]), step=step_num)
                if cfg.auto_recover:
                    recovery.recover(
                        demands,
                        metric=cfg.routing_metric,
                        step=step_num,
                        active_failure_count=len(failures.active_failures()),
                    )
            elif action == "restore_node":
                failures.restore_node(str(step_cfg["target"]), step=step_num)
                if cfg.auto_recover:
                    recovery.recover(
                        demands,
                        metric=cfg.routing_metric,
                        step=step_num,
                        active_failure_count=len(failures.active_failures()),
                    )
            elif action == "restore_all":
                failures.restore_all(step=step_num)
                summary = traffic.allocate_demands(demands, metric=cfg.routing_metric)
                health.evaluate(
                    topo, summary, step=step_num, active_failure_count=0, record=True
                )

        resilience_summary = analytics.compute_summary(
            topo, demands, health.history, failures.events, recovery.history
        )

        outcome = ExperimentOutcome(
            scenario_id=cfg.scenario_id,
            name=cfg.name,
            description=cfg.description,
            mode=cfg.mode,
            configuration=cfg,
            initial_topology=initial_topology,
            final_topology=topo.to_dict(),
            baseline_routing_comparison=baseline_cmp,
            failure_events=failures.events,
            state_transitions=health.history,
            recovery_events=recovery.history,
            resilience_metrics=resilience_summary,
            extra_results=extra_results,
        )

        if save_result:
            self.results_dir.mkdir(parents=True, exist_ok=True)
            out_path = self.results_dir / f"{cfg.scenario_id}.json"
            out_path.write_text(
                json.dumps(outcome.model_dump(mode="json"), indent=2),
                encoding="utf-8",
            )
            outcome.result_file = str(out_path)

        return outcome

    @staticmethod
    def _post_fault_step(
        topo: Any,
        traffic: TrafficSimulator,
        failures: FailureSimulator,
        health: NetworkHealthEngine,
        recovery: AutonomousRecoveryEngine,
        demands: list[Any],
        cfg: ExperimentScenarioConfig,
        step_num: int,
    ) -> None:
        # Measure immediate fault impact prior to recovery
        impact_summary = traffic.allocate_demands(
            demands, metric=cfg.routing_metric, preserve_existing_paths=True
        )
        health.evaluate(
            topo,
            impact_summary,
            step=step_num,
            active_failure_count=len(failures.active_failures()),
            record=True,
        )
        if cfg.auto_recover:
            recovery.recover(
                demands,
                metric=cfg.routing_metric,
                step=step_num,
                active_failure_count=len(failures.active_failures()),
            )
