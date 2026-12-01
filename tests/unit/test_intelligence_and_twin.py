"""Unit tests for Level 2C RL Routing Environment and Level 2D Network Digital Twin."""

from aegisnet.core.enums import FailureType, RoutingMetric
from aegisnet.digital_twin import NetworkDigitalTwin, TwinFaultSpec
from aegisnet.intelligence import NetworkRoutingEnv, train_and_benchmark_rl_agent
from aegisnet.simulation import build_default_demands
from aegisnet.topology import build_mesh_core_topology


def test_network_routing_env_step_and_reset() -> None:
    env = NetworkRoutingEnv(preset_name="mesh_core", max_steps=6, seed=42)
    obs, info = env.reset(seed=42)
    assert env.observation_space.contains(obs)
    assert "failed_link" in info

    total_reward = 0.0
    terminated = False
    steps = 0
    while not terminated:
        action = env.action_space.sample()
        obs, reward, terminated, truncated, step_info = env.step(action)
        assert env.observation_space.contains(obs)
        assert truncated is False
        assert "delivered" in step_info
        total_reward += reward
        steps += 1
    assert steps == 6
    assert isinstance(total_reward, float)


def test_rl_agent_trains_and_benchmarks_cleanly() -> None:
    report = train_and_benchmark_rl_agent(
        preset_name="mesh_core",
        total_timesteps=1024,
        n_eval_episodes=5,
        seed=42,
    )
    assert len(report.policies) == 4
    names = {p.policy_name for p in report.policies}
    assert "PPO (RL)" in names
    assert "Static Shortest-Hop" in names
    assert report.training_time_seconds >= 0.0


def test_digital_twin_does_not_mutate_live_topology() -> None:
    live_topo = build_mesh_core_topology()
    demands = build_default_demands(live_topo)
    twin = NetworkDigitalTwin(live_topo)

    report = twin.simulate_what_if(
        demands,
        faults=[
            TwinFaultSpec(failure_type=FailureType.LINK_DOWN, target_id="l_r1_r2"),
            TwinFaultSpec(
                failure_type=FailureType.CONGESTION,
                target_id="l_r3_r4",
                injected_load_mbps=850.0,
            ),
        ],
        strategies=[RoutingMetric.HOPS, RoutingMetric.LATENCY, RoutingMetric.CONGESTION_AWARE],
    )
    assert len(report.strategy_results) == 3
    assert report.recommended_strategy in {
        RoutingMetric.HOPS,
        RoutingMetric.LATENCY,
        RoutingMetric.CONGESTION_AWARE,
    }
    # Live topology must remain completely untouched
    assert live_topo.is_connected() is True
    assert live_topo.get_link("l_r1_r2").state.value == "up"
