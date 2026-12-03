"""Telemetry feature extraction and simulator-backed dataset generation."""

from __future__ import annotations

import numpy as np

from aegisnet.core.enums import RoutingMetric
from aegisnet.monitoring.health import NetworkHealthEngine, NetworkHealthSnapshot
from aegisnet.routing.engine import RoutingEngine
from aegisnet.simulation.failures import FailureSimulator
from aegisnet.simulation.traffic import (
    TrafficSimulator,
    build_default_demands,
    sample_traffic_burst,
)
from aegisnet.topology.presets import build_preset_topology

FEATURE_NAMES: list[str] = [
    "availability_pct",
    "mean_latency_ms",
    "p95_latency_ms",
    "packet_loss_pct",
    "delivery_ratio_pct",
    "max_link_utilization_pct",
    "mean_link_utilization_pct",
    "congested_link_count",
    "active_links_ratio",
    "latency_delta_ms",
]


def extract_features(
    snapshot: NetworkHealthSnapshot,
    previous: NetworkHealthSnapshot | None = None,
) -> np.ndarray:
    """Convert a NetworkHealthSnapshot (and optional previous snapshot) into a 1D feature vector."""
    active_links_ratio = (
        snapshot.active_links / snapshot.total_links if snapshot.total_links > 0 else 0.0
    )
    latency_delta = (
        snapshot.mean_latency_ms - previous.mean_latency_ms if previous is not None else 0.0
    )
    return np.array(
        [
            snapshot.availability_pct,
            snapshot.mean_latency_ms,
            snapshot.p95_latency_ms,
            snapshot.packet_loss_pct,
            snapshot.delivery_ratio_pct,
            snapshot.max_link_utilization_pct,
            snapshot.mean_link_utilization_pct,
            float(snapshot.congested_link_count),
            active_links_ratio,
            latency_delta,
        ],
        dtype=np.float64,
    )


def generate_telemetry_dataset(
    preset_name: str = "mesh_core",
    n_normal: int = 180,
    n_faulty: int = 120,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Generate labeled feature vectors by running the actual network simulator.

    Returns:
      - X: shape (n_samples, len(FEATURE_NAMES))
      - y_binary: 0 = normal, 1 = anomaly/fault
      - y_labels: descriptive fault class strings ('normal', 'congestion', 'link_failure', 'node_failure')
    """
    rng = np.random.default_rng(seed)
    base_topo = build_preset_topology(preset_name)
    base_demands = build_default_demands(base_topo)
    link_ids = [lnk.id for lnk in base_topo.list_links()]
    router_ids = [n.id for n in base_topo.list_nodes() if n.node_type.value == "router"]

    features_list: list[np.ndarray] = []
    y_binary: list[int] = []
    y_labels: list[str] = []

    prev_snap: NetworkHealthSnapshot | None = None
    for step in range(n_normal):
        topo = base_topo.clone()
        routing = RoutingEngine(topo)
        traffic = TrafficSimulator(topo, routing)
        health = NetworkHealthEngine()
        demands = sample_traffic_burst(base_demands, rng, scale_min=0.80, scale_max=1.15)
        summary = traffic.allocate_demands(demands, metric=RoutingMetric.CONGESTION_AWARE)
        snap = health.evaluate(topo, summary, step=step, record=False)
        features_list.append(extract_features(snap, prev_snap))
        y_binary.append(0)
        y_labels.append("normal")
        prev_snap = snap

    fault_modes = ["congestion", "link_failure", "node_failure"]
    for idx in range(n_faulty):
        topo = base_topo.clone()
        routing = RoutingEngine(topo)
        traffic = TrafficSimulator(topo, routing)
        failures = FailureSimulator(topo)
        health = NetworkHealthEngine()

        demands = sample_traffic_burst(base_demands, rng, scale_min=0.90, scale_max=1.20)
        # Establish pre-failure active paths first
        baseline_summary = traffic.allocate_demands(demands, metric=RoutingMetric.LATENCY)
        baseline_snap = health.evaluate(topo, baseline_summary, step=0, record=False)

        mode = fault_modes[idx % len(fault_modes)]
        if mode == "congestion":
            target_link = str(rng.choice(link_ids))
            extra_load = float(rng.uniform(750.0, 1400.0))
            extra_lat = float(rng.uniform(18.0, 55.0))
            extra_loss = float(rng.uniform(2.0, 8.0))
            failures.inject_congestion(
                target_link,
                injected_load_mbps=extra_load,
                extra_latency_ms=extra_lat,
                extra_loss_pct=extra_loss,
                step=1,
            )
        elif mode == "link_failure":
            target_link = str(rng.choice(link_ids))
            failures.inject_link_failure(target_link, step=1)
        else:
            target_node = (
                str(rng.choice(router_ids))
                if router_ids
                else str(rng.choice([n.id for n in topo.list_nodes()]))
            )
            failures.inject_node_failure(target_node, step=1)

        fault_summary = traffic.allocate_demands(demands, preserve_existing_paths=True)
        fault_snap = health.evaluate(
            topo, fault_summary, step=1, active_failure_count=1, record=False
        )
        features_list.append(extract_features(fault_snap, baseline_snap))
        y_binary.append(1)
        y_labels.append(mode)

    return np.vstack(features_list), np.array(y_binary, dtype=np.int64), y_labels
