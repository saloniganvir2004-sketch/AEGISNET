"""Reinforcement-learning routing agent (Stable-Baselines3 PPO) and baseline comparator."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel
from stable_baselines3 import PPO

from aegisnet.core.logging import get_logger
from aegisnet.intelligence.env import NetworkRoutingEnv

logger = get_logger("intelligence.rl_agent")


class PolicyEvaluationMetrics(BaseModel):
    """Measured evaluation metrics for one routing policy over identical episodes."""

    policy_name: str
    episodes: int
    mean_episode_reward: float
    delivery_rate_pct: float
    mean_latency_ms: float
    mean_packet_loss_pct: float
    failure_recovery_rate_pct: float | None


class RLBenchmarkReport(BaseModel):
    """Comparison of trained PPO agent against conventional routing baselines."""

    preset_name: str
    total_timesteps: int
    training_time_seconds: float
    model_path: str | None = None
    policies: list[PolicyEvaluationMetrics]


def _select_baseline_action(
    env: NetworkRoutingEnv,
    strategy: Literal["shortest_hop", "lowest_latency", "congestion_aware"],
) -> int:
    diags = env.current_candidate_diagnostics()
    if strategy == "shortest_hop":
        # Candidate paths are pre-sorted by nominal cost/hops; static shortest-hop picks index 0
        return 0

    valid = [d for d in diags if d["operational"]]
    if not valid:
        return 0
    if strategy == "lowest_latency":
        best = min(valid, key=lambda d: float(d["latency_ms"]))
        return int(best["action"])
    # congestion_aware
    best = min(
        valid,
        key=lambda d: float(d["latency_ms"]) * (1.0 + float(d["max_util_ratio"]) ** 2 * 3.0),
    )
    return int(best["action"])


def evaluate_policy(
    policy_name: str,
    env: NetworkRoutingEnv,
    *,
    ppo_model: PPO | None = None,
    baseline_strategy: Literal["shortest_hop", "lowest_latency", "congestion_aware"] | None = None,
    n_episodes: int = 20,
    eval_seed: int = 1042,
) -> PolicyEvaluationMetrics:
    """Evaluate a PPO model or conventional routing baseline on deterministic episodes."""
    episode_rewards: list[float] = []
    delivered_flags: list[bool] = []
    latencies: list[float] = []
    losses: list[float] = []
    recovery_opportunities = 0
    recovery_successes = 0

    for ep in range(n_episodes):
        obs, _ = env.reset(seed=eval_seed + ep)
        done = False
        ep_reward = 0.0
        while not done:
            if ppo_model is not None:
                action_arr, _ = ppo_model.predict(obs, deterministic=True)
                action = int(action_arr)
            elif baseline_strategy is not None:
                action = _select_baseline_action(env, baseline_strategy)
            else:
                raise ValueError("Provide either ppo_model or baseline_strategy.")

            obs, reward, terminated, truncated, info = env.step(action)
            ep_reward += reward
            delivered_flags.append(bool(info["delivered"]))
            if info["latency_ms"] is not None:
                latencies.append(float(info["latency_ms"]))
            losses.append(float(info["packet_loss_pct"]))
            if info["had_failure"] and info["any_valid_path"]:
                recovery_opportunities += 1
                if info["recovered_fault"]:
                    recovery_successes += 1
            done = terminated or truncated
        episode_rewards.append(ep_reward)

    rec_rate = (
        round((recovery_successes / recovery_opportunities) * 100.0, 2)
        if recovery_opportunities > 0
        else None
    )
    return PolicyEvaluationMetrics(
        policy_name=policy_name,
        episodes=n_episodes,
        mean_episode_reward=round(float(np.mean(episode_rewards)), 4),
        delivery_rate_pct=round((sum(delivered_flags) / len(delivered_flags)) * 100.0, 2),
        mean_latency_ms=round(float(np.mean(latencies)), 3) if latencies else 0.0,
        mean_packet_loss_pct=round(float(np.mean(losses)), 3),
        failure_recovery_rate_pct=rec_rate,
    )


def train_and_benchmark_rl_agent(
    preset_name: str = "mesh_core",
    total_timesteps: int = 8192,
    n_eval_episodes: int = 20,
    seed: int = 42,
    save_path: Path | None = None,
) -> RLBenchmarkReport:
    """Train a PPO agent on NetworkRoutingEnv and benchmark against conventional baselines."""
    train_env = NetworkRoutingEnv(preset_name=preset_name, seed=seed)
    t0 = time.perf_counter()
    model = PPO(
        "MlpPolicy",
        train_env,
        verbose=0,
        seed=seed,
        device="cpu",
        n_steps=256,
        batch_size=64,
        learning_rate=3e-4,
    )
    model.learn(total_timesteps=total_timesteps)
    training_seconds = round(time.perf_counter() - t0, 3)

    saved_str: str | None = None
    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        model.save(str(save_path))
        saved_str = str(save_path)

    eval_env = NetworkRoutingEnv(preset_name=preset_name, seed=seed + 1000)
    ppo_metrics = evaluate_policy("PPO (RL)", eval_env, ppo_model=model, n_episodes=n_eval_episodes)
    hop_metrics = evaluate_policy(
        "Static Shortest-Hop",
        eval_env,
        baseline_strategy="shortest_hop",
        n_episodes=n_eval_episodes,
    )
    lat_metrics = evaluate_policy(
        "Dynamic Lowest-Latency",
        eval_env,
        baseline_strategy="lowest_latency",
        n_episodes=n_eval_episodes,
    )
    cong_metrics = evaluate_policy(
        "Congestion-Aware Heuristic",
        eval_env,
        baseline_strategy="congestion_aware",
        n_episodes=n_eval_episodes,
    )

    logger.info(
        "Completed RL routing benchmark",
        extra={
            "context": {
                "timesteps": total_timesteps,
                "train_s": training_seconds,
                "ppo_reward": ppo_metrics.mean_episode_reward,
            }
        },
    )

    return RLBenchmarkReport(
        preset_name=preset_name,
        total_timesteps=total_timesteps,
        training_time_seconds=training_seconds,
        model_path=saved_str,
        policies=[ppo_metrics, hop_metrics, lat_metrics, cong_metrics],
    )
