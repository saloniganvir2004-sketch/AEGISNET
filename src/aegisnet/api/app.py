"""FastAPI application exposing Level 1 & Level 2 AEGISNET services and Prometheus metrics."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import desc, select

from aegisnet import __version__
from aegisnet.api.schemas import (
    CongestionRequest,
    DigitalTwinRequest,
    FaultDetectorTrainRequest,
    LinkFailureRequest,
    NodeFailureRequest,
    PartitionRequest,
    PresetLoadRequest,
    RecoveryRequest,
    RLBenchmarkRequest,
    RouteQueryRequest,
    StateUpdateRequest,
)
from aegisnet.api.state import PlatformState
from aegisnet.core.exceptions import (
    AegisNetError,
    DuplicateEntityError,
    ExperimentError,
    LinkNotFoundError,
    NodeNotFoundError,
    NoPathAvailableError,
)
from aegisnet.core.logging import configure_logging, get_logger
from aegisnet.database.models import ExperimentRunRecord
from aegisnet.fault_detection.detector import PredictiveFaultDetector
from aegisnet.fault_detection.features import generate_telemetry_dataset
from aegisnet.intelligence.rl_agent import train_and_benchmark_rl_agent
from aegisnet.monitoring.prometheus_metrics import render_prometheus_metrics
from aegisnet.topology.models import NetworkLink, NetworkNode
from aegisnet.topology.presets import PRESET_BUILDERS

logger = get_logger("api.app")


def create_app(database_url: str | None = None) -> FastAPI:
    """Create and configure a FastAPI AEGISNET instance."""
    configure_logging()
    app = FastAPI(
        title="AEGISNET API",
        description="Autonomous Network Resilience and Intelligence Platform",
        version=__version__,
    )
    state = PlatformState(database_url=database_url)
    app.state.platform = state

    @app.exception_handler(NodeNotFoundError)
    @app.exception_handler(LinkNotFoundError)
    @app.exception_handler(ExperimentError)
    async def not_found_handler(_request: Any, exc: AegisNetError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(DuplicateEntityError)
    async def conflict_handler(_request: Any, exc: DuplicateEntityError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})

    @app.exception_handler(NoPathAvailableError)
    @app.exception_handler(AegisNetError)
    async def domain_error_handler(_request: Any, exc: AegisNetError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content={"detail": str(exc)})

    @app.get("/health")
    def healthcheck() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "topology": state.topology.name,
            "step": state.step,
            "network_health": state.last_health.health_status.value,
        }

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(content=render_prometheus_metrics(), media_type="text/plain; version=0.0.4")

    # ---------------- Level 1A: Topology ----------------
    @app.get("/api/v1/topology")
    def get_topology() -> dict[str, Any]:
        return {
            "preset": state.preset_name,
            "available_presets": sorted(PRESET_BUILDERS.keys()),
            "topology": state.topology.to_dict(),
            "demands": [d.model_dump(mode="json") for d in state.demands],
        }

    @app.post("/api/v1/topology/preset")
    def load_preset(payload: PresetLoadRequest) -> dict[str, Any]:
        topo_dict = state.load_preset(payload.preset_name)
        return {"preset": payload.preset_name, "topology": topo_dict}

    @app.post("/api/v1/topology/nodes", status_code=status.HTTP_201_CREATED)
    def add_node(node: NetworkNode) -> dict[str, Any]:
        created = state.topology.add_node(node)
        state.refresh_telemetry(preserve_existing_paths=True)
        return created.model_dump(mode="json")

    @app.patch("/api/v1/topology/nodes/{node_id}/state")
    def update_node_state(node_id: str, payload: StateUpdateRequest) -> dict[str, Any]:
        updated = state.topology.update_node_state(node_id, payload.state)
        state.refresh_telemetry(preserve_existing_paths=True)
        return updated.model_dump(mode="json")

    @app.delete("/api/v1/topology/nodes/{node_id}")
    def delete_node(node_id: str) -> dict[str, str]:
        state.topology.remove_node(node_id)
        state.refresh_telemetry(preserve_existing_paths=True)
        return {"deleted_node": node_id}

    @app.post("/api/v1/topology/links", status_code=status.HTTP_201_CREATED)
    def add_link(link: NetworkLink) -> dict[str, Any]:
        created = state.topology.add_link(link)
        state.refresh_telemetry(preserve_existing_paths=True)
        return created.model_dump(mode="json")

    @app.patch("/api/v1/topology/links/{link_id}/state")
    def update_link_state(link_id: str, payload: StateUpdateRequest) -> dict[str, Any]:
        updated = state.topology.update_link_state(link_id, payload.state)
        state.refresh_telemetry(preserve_existing_paths=True)
        return updated.model_dump(mode="json")

    @app.delete("/api/v1/topology/links/{link_id}")
    def delete_link(link_id: str) -> dict[str, str]:
        state.topology.remove_link(link_id)
        state.refresh_telemetry(preserve_existing_paths=True)
        return {"deleted_link": link_id}

    # ---------------- Level 1B: Routing ----------------
    @app.post("/api/v1/routing/shortest-path")
    def compute_shortest_path(payload: RouteQueryRequest) -> dict[str, Any]:
        res = state.routing.shortest_path(payload.source, payload.target, metric=payload.metric)
        return res.model_dump(mode="json")

    @app.post("/api/v1/routing/k-shortest")
    def compute_k_shortest_paths(payload: RouteQueryRequest) -> dict[str, Any]:
        paths = state.routing.k_shortest_paths(
            payload.source, payload.target, k=payload.k, metric=payload.metric
        )
        return {"paths": [p.model_dump(mode="json") for p in paths]}

    @app.post("/api/v1/routing/compare")
    def compare_routing(payload: RouteQueryRequest) -> dict[str, Any]:
        cmp = state.routing.compare_algorithms(payload.source, payload.target)
        return cmp.model_dump(mode="json")

    @app.get("/api/v1/routing/fib/{node_id}")
    def get_fib(node_id: str) -> dict[str, Any]:
        fib = state.routing.compute_routing_table(node_id, metric=state.settings.default_metric)
        return {"node_id": node_id, "entries": [e.model_dump(mode="json") for e in fib]}

    # ---------------- Level 1C: Failure Simulation ----------------
    @app.get("/api/v1/failures")
    def list_failures() -> dict[str, Any]:
        return {
            "active_count": len(state.failures.active_failures()),
            "events": [e.model_dump(mode="json") for e in state.failures.events],
        }

    @app.post("/api/v1/failures/link")
    def inject_link_failure(payload: LinkFailureRequest) -> dict[str, Any]:
        event = state.failures.inject_link_failure(payload.link_id, step=state.step + 1)
        state.persist_failure(event)
        health = state.refresh_telemetry(preserve_existing_paths=True)
        return {"event": event.model_dump(mode="json"), "health": health.model_dump(mode="json")}

    @app.post("/api/v1/failures/node")
    def inject_node_failure(payload: NodeFailureRequest) -> dict[str, Any]:
        event = state.failures.inject_node_failure(payload.node_id, step=state.step + 1)
        state.persist_failure(event)
        health = state.refresh_telemetry(preserve_existing_paths=True)
        return {"event": event.model_dump(mode="json"), "health": health.model_dump(mode="json")}

    @app.post("/api/v1/failures/congestion")
    def inject_congestion(payload: CongestionRequest) -> dict[str, Any]:
        event = state.failures.inject_congestion(
            payload.link_id,
            injected_load_mbps=payload.injected_load_mbps,
            extra_latency_ms=payload.extra_latency_ms,
            extra_loss_pct=payload.extra_loss_pct,
            step=state.step + 1,
        )
        state.persist_failure(event)
        health = state.refresh_telemetry(preserve_existing_paths=True)
        return {"event": event.model_dump(mode="json"), "health": health.model_dump(mode="json")}

    @app.post("/api/v1/failures/partition")
    def inject_partition(payload: PartitionRequest) -> dict[str, Any]:
        event = state.failures.inject_partition(cut_link_ids=payload.cut_link_ids, step=state.step + 1)
        state.persist_failure(event)
        health = state.refresh_telemetry(preserve_existing_paths=True)
        return {"event": event.model_dump(mode="json"), "health": health.model_dump(mode="json")}

    @app.post("/api/v1/failures/restore-all")
    def restore_all_failures() -> dict[str, Any]:
        restored = state.failures.restore_all(step=state.step + 1)
        health = state.refresh_telemetry(preserve_existing_paths=False)
        return {"restored_elements": restored, "health": health.model_dump(mode="json")}

    # ---------------- Level 1D: Monitoring ----------------
    @app.get("/api/v1/monitoring/health")
    def get_health() -> dict[str, Any]:
        return {
            "current": state.last_health.model_dump(mode="json"),
            "history": [h.model_dump(mode="json") for h in state.health.history[-50:]],
        }

    # ---------------- Level 2A: Autonomous Recovery ----------------
    @app.post("/api/v1/recovery/run")
    def run_recovery(payload: RecoveryRequest) -> dict[str, Any]:
        state.step += 1
        event = state.recovery.recover(
            state.demands,
            metric=payload.metric,
            step=state.step,
            active_failure_count=len(state.failures.active_failures()),
        )
        state.persist_recovery(event)
        state.last_health = state.health.history[-1]
        return {
            "recovery_event": event.model_dump(mode="json"),
            "health": state.last_health.model_dump(mode="json"),
        }

    @app.get("/api/v1/recovery/history")
    def get_recovery_history() -> dict[str, Any]:
        return {"events": [e.model_dump(mode="json") for e in state.recovery.history]}

    # ---------------- Level 2B: Predictive Fault Detection ----------------
    @app.post("/api/v1/fault-detection/train")
    def train_fault_detector(payload: FaultDetectorTrainRequest) -> dict[str, Any]:
        X, y_bin, y_labels = generate_telemetry_dataset(
            preset_name=payload.preset_name,
            n_normal=payload.n_normal,
            n_faulty=payload.n_faulty,
            seed=payload.seed,
        )
        normal_idx = np.where(y_bin == 0)[0]
        fault_idx = np.where(y_bin == 1)[0]
        rng = np.random.default_rng(payload.seed)
        rng.shuffle(normal_idx)
        rng.shuffle(fault_idx)
        split_n = int(len(normal_idx) * 0.7)
        split_f = int(len(fault_idx) * 0.6)
        train_all = np.concatenate([normal_idx[:split_n], fault_idx[:split_f]])
        test_all = np.concatenate([normal_idx[split_n:], fault_idx[split_f:]])

        detector = PredictiveFaultDetector(
            contamination=payload.contamination,
            random_state=payload.seed,
        )
        detector.fit_normal(X[normal_idx[:split_n]])
        detector.fit_supervised(X[train_all], [y_labels[i] for i in train_all])
        report = detector.evaluate(
            X[test_all], y_bin[test_all], [y_labels[i] for i in test_all]
        )
        state.detector = detector
        state.last_detection_report = report
        return {"evaluation": report.model_dump(mode="json")}

    @app.get("/api/v1/fault-detection/status")
    def fault_detection_status() -> dict[str, Any]:
        prediction = state.predict_current_anomaly()
        return {
            "is_fitted": state.detector.is_fitted,
            "current_prediction": prediction.model_dump(mode="json") if prediction else None,
            "last_evaluation": (
                state.last_detection_report.model_dump(mode="json")
                if state.last_detection_report
                else None
            ),
        }

    # ---------------- Level 2C: RL Routing Benchmark ----------------
    @app.post("/api/v1/intelligence/rl-benchmark")
    def run_rl_benchmark(payload: RLBenchmarkRequest) -> dict[str, Any]:
        report = train_and_benchmark_rl_agent(
            preset_name=payload.preset_name,
            total_timesteps=payload.total_timesteps,
            n_eval_episodes=payload.n_eval_episodes,
            seed=payload.seed,
            save_path=state.settings.models_dir / "api_ppo_routing.zip",
        )
        return report.model_dump(mode="json")

    # ---------------- Level 2D: Digital Twin ----------------
    @app.post("/api/v1/digital-twin/simulate")
    def simulate_digital_twin(payload: DigitalTwinRequest) -> dict[str, Any]:
        report = state.digital_twin.simulate_what_if(
            state.demands,
            faults=payload.faults,
            strategies=payload.strategies,
            traffic_scale=payload.traffic_scale,
        )
        return report.model_dump(mode="json")

    # ---------------- Level 2E: Resilience Analytics ----------------
    @app.get("/api/v1/analytics/summary")
    def get_analytics_summary() -> dict[str, Any]:
        return state.get_resilience_summary().model_dump(mode="json")

    # ---------------- Level 1E / Experiments ----------------
    @app.get("/api/v1/experiments/scenarios")
    def list_experiment_scenarios() -> dict[str, Any]:
        scenarios = state.experiments.list_scenarios()
        return {"scenarios": [s.model_dump(mode="json") for s in scenarios]}

    @app.post("/api/v1/experiments/run/{scenario_id}")
    def run_experiment(scenario_id: str) -> dict[str, Any]:
        outcome = state.experiments.run_scenario(scenario_id, save_result=True)
        state.persist_experiment(outcome)
        return outcome.model_dump(mode="json")

    @app.get("/api/v1/experiments/results")
    def list_experiment_results() -> dict[str, Any]:
        with state.session_factory() as db:
            rows = db.scalars(
                select(ExperimentRunRecord).order_by(desc(ExperimentRunRecord.created_at)).limit(25)
            ).all()
            db_runs = [
                {
                    "scenario_id": r.scenario_id,
                    "scenario_name": r.scenario_name,
                    "topology_preset": r.topology_preset,
                    "status": r.status,
                    "summary": json.loads(r.summary_json),
                    "result_path": r.result_path,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        # Also include saved JSON files on disk if present
        results_dir = state.experiments.results_dir
        disk_files = (
            sorted(p.name for p in results_dir.glob("*.json")) if results_dir.exists() else []
        )
        return {"runs": db_runs, "saved_result_files": disk_files}

    @app.get("/api/v1/experiments/results/{scenario_id}")
    def get_experiment_result_file(scenario_id: str) -> dict[str, Any]:
        target = state.experiments.results_dir / f"{scenario_id}.json"
        if not target.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Saved result for '{scenario_id}' not found.",
            )
        data: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
        return data

    return app

