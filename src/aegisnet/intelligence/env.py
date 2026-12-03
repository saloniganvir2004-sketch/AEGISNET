"""Gymnasium reinforcement-learning environment for resilient network routing."""

from __future__ import annotations

from typing import Any, cast

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from aegisnet.core.enums import OperationalState
from aegisnet.routing.engine import RoutingEngine
from aegisnet.topology.engine import TopologyEngine
from aegisnet.topology.presets import build_preset_topology


class NetworkRoutingEnv(gym.Env[np.ndarray, int]):
    """MDP modeling resilient path selection under dynamic traffic and link failures."""

    def __init__(
        self,
        preset_name: str = "mesh_core",
        k_paths: int = 4,
        max_steps: int = 24,
        failure_prob: float = 0.25,
        seed: int = 42,
    ) -> None:
        super().__init__()
        self.metadata = {"render_modes": ["ansi"]}
        self.preset_name = preset_name
        self.k_paths = k_paths
        self.max_steps = max_steps
        self.failure_prob = failure_prob
        self._base_seed = seed
        self._rng = np.random.default_rng(seed)

        self.base_topology: TopologyEngine = build_preset_topology(preset_name)
        self.topology: TopologyEngine = self.base_topology.clone()
        self.routing = RoutingEngine(self.topology)

        self.link_ids = [link.id for link in self.base_topology.list_links()]
        self.num_links = len(self.link_ids)

        # Build candidate paths between endpoint/core pairs
        endpoints = [
            n.id for n in self.base_topology.list_nodes() if n.node_type.value == "endpoint"
        ]
        routers = [n.id for n in self.base_topology.list_nodes() if n.node_type.value == "router"]
        self.flow_pairs: list[tuple[str, str]] = []
        if len(endpoints) >= 2:
            for i in range(len(endpoints)):
                for j in range(i + 1, len(endpoints)):
                    self.flow_pairs.append((endpoints[i], endpoints[j]))
                    self.flow_pairs.append((endpoints[j], endpoints[i]))
        if len(routers) >= 2:
            self.flow_pairs.append((routers[0], routers[-1]))
            self.flow_pairs.append((routers[-1], routers[0]))

        self._candidate_cache: dict[tuple[str, str], list[list[str]]] = {}
        base_routing = RoutingEngine(self.base_topology)
        for src, dst in self.flow_pairs:
            routes = base_routing.k_shortest_paths(src, dst, k=self.k_paths)
            paths = [r.path for r in routes]
            while len(paths) < self.k_paths and paths:
                paths.append(paths[-1])
            self._candidate_cache[(src, dst)] = paths

        # Observation features:
        # - Per-link: [util_ratio, norm_latency, is_up] -> 3 * num_links
        # - Current demand norm_mbps -> 1
        # - Per-candidate-path: [is_up, norm_latency, max_util] -> 3 * k_paths
        obs_dim = 3 * self.num_links + 1 + 3 * self.k_paths
        self.observation_space = spaces.Box(low=0.0, high=10.0, shape=(obs_dim,), dtype=np.float32)
        self.action_space = cast(spaces.Space[int], spaces.Discrete(self.k_paths))

        self._step_idx = 0
        self._current_pair = self.flow_pairs[0]
        self._current_demand_mbps = 250.0
        self._active_failed_link: str | None = None

    def _sample_step_context(self) -> None:
        self.topology.restore_snapshot(self.base_topology.snapshot())
        self.routing = RoutingEngine(self.topology)

        # Apply baseline background utilization across links
        for link_id in self.link_ids:
            bg = float(self._rng.uniform(120.0, 520.0))
            self.topology.update_link_metrics(link_id, traffic_mbps=bg)

        # Optionally inject a single-link failure (avoiding terminal access links to endpoints if possible)
        self._active_failed_link = None
        if float(self._rng.random()) < self.failure_prob:
            core_links = [
                lnk.id
                for lnk in self.topology.list_links()
                if not (lnk.source.startswith("ep") or lnk.target.startswith("ep"))
            ]
            pool = core_links if core_links else self.link_ids
            failed_id = str(self._rng.choice(pool))
            self.topology.update_link_state(failed_id, OperationalState.DOWN)
            self._active_failed_link = failed_id

        pair_idx = int(self._rng.integers(0, len(self.flow_pairs)))
        self._current_pair = self.flow_pairs[pair_idx]
        self._current_demand_mbps = float(self._rng.uniform(180.0, 420.0))

    def _evaluate_candidate(self, path: list[str]) -> tuple[bool, float, float, float]:
        """Return (is_operational, latency_ms, max_util_ratio, packet_loss_pct)."""
        if not path:
            return False, 100.0, 1.0, 100.0
        total_lat = 0.0
        max_util = 0.0
        survival = 1.0
        for node_id in path:
            if self.topology.get_node(node_id).state == OperationalState.DOWN:
                return False, 100.0, 1.0, 100.0
        for idx in range(len(path) - 1):
            link = self.topology.get_link_between(path[idx], path[idx + 1])
            if link.state == OperationalState.DOWN:
                return False, 100.0, 1.0, 100.0
            proj_load = link.traffic_mbps + self._current_demand_mbps
            proj_util = proj_load / link.bandwidth_mbps
            rho = min(0.98, proj_util)
            queuing_lat = link.base_latency_ms * (1.0 + (rho * rho) / max(0.02, 1.0 - rho) * 0.5)
            total_lat += queuing_lat
            max_util = max(max_util, proj_util)
            drop_ratio = (
                max(0.0, 1.0 - (link.bandwidth_mbps / proj_load))
                if proj_load > link.bandwidth_mbps
                else 0.0
            )
            explicit_loss = link.packet_loss_pct / 100.0
            survival *= max(0.0, 1.0 - drop_ratio) * max(0.0, 1.0 - explicit_loss)
        packet_loss_pct = (1.0 - survival) * 100.0
        return True, total_lat, max_util, packet_loss_pct

    def _build_obs(self) -> np.ndarray:
        obs_parts: list[float] = []
        for link_id in self.link_ids:
            link = self.topology.get_link(link_id)
            is_up = 1.0 if link.state != OperationalState.DOWN else 0.0
            util = min(2.0, link.traffic_mbps / link.bandwidth_mbps) if is_up else 2.0
            norm_lat = min(10.0, link.effective_latency_ms / 25.0) if is_up else 10.0
            obs_parts.extend([util, norm_lat, is_up])

        obs_parts.append(min(5.0, self._current_demand_mbps / 1000.0))

        candidates = self._candidate_cache[self._current_pair]
        for path in candidates:
            ok, lat, max_util, _ = self._evaluate_candidate(path)
            obs_parts.extend([1.0 if ok else 0.0, min(10.0, lat / 50.0), min(3.0, max_util)])

        return np.array(obs_parts, dtype=np.float32)

    def current_candidate_diagnostics(self) -> list[dict[str, Any]]:
        """Expose current candidate path evaluations for baseline policy comparisons."""
        results: list[dict[str, Any]] = []
        for idx, path in enumerate(self._candidate_cache[self._current_pair]):
            ok, lat, max_util, loss = self._evaluate_candidate(path)
            results.append(
                {
                    "action": idx,
                    "path": path,
                    "operational": ok,
                    "latency_ms": lat,
                    "max_util_ratio": max_util,
                    "packet_loss_pct": loss,
                }
            )
        return results

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[np.ndarray, dict[str, Any]]:
        super().reset(seed=seed)
        if seed is not None:
            self._rng = np.random.default_rng(seed)
        self._step_idx = 0
        self._sample_step_context()
        return self._build_obs(), {"failed_link": self._active_failed_link}

    def step(self, action: int) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        candidates = self._candidate_cache[self._current_pair]
        chosen_path = candidates[int(action)]
        diag = [self._evaluate_candidate(p) for p in candidates]
        any_broken = any(not d[0] for d in diag)
        any_valid = any(d[0] for d in diag)

        ok, latency_ms, max_util, loss_pct = diag[int(action)]

        if ok:
            # Delivery + recovery bonus minus latency, congestion, and loss penalties
            reward = 2.0
            if any_broken:
                reward += 1.0  # Successful failure avoidance / recovery
            reward -= 0.04 * latency_ms
            reward -= 3.0 * max(0.0, max_util - 0.85)
            reward -= 0.5 * loss_pct
            delivered = True
            recovered_fault = any_broken
        else:
            reward = -6.0 if any_valid else -1.0
            delivered = False
            recovered_fault = False

        info: dict[str, Any] = {
            "delivered": delivered,
            "latency_ms": latency_ms if ok else None,
            "packet_loss_pct": loss_pct,
            "max_util_ratio": max_util,
            "had_failure": any_broken,
            "any_valid_path": any_valid,
            "recovered_fault": recovered_fault,
            "chosen_path": chosen_path,
        }

        self._step_idx += 1
        terminated = self._step_idx >= self.max_steps
        if not terminated:
            self._sample_step_context()
        obs = self._build_obs()
        return obs, float(reward), terminated, False, info
