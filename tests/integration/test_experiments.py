"""Integration tests for reproducible YAML experiment scenarios."""

from pathlib import Path

from aegisnet.experiments import ExperimentRunner


def test_experiment_runner_lists_all_ten_scenarios() -> None:
    runner = ExperimentRunner(
        scenarios_dir=Path("/Users/saloniganvir/.gemini/antigravity/scratch/AEGISNET/experiments/scenarios"),
    )
    scenarios = runner.list_scenarios()
    assert len(scenarios) == 10
    ids = [s.scenario_id for s in scenarios]
    assert ids[0] == "exp01_normal_operation"
    assert ids[-1] == "exp10_repeated_failures"


def test_run_single_link_failure_scenario(tmp_path: Path) -> None:
    runner = ExperimentRunner(
        scenarios_dir=Path("/Users/saloniganvir/.gemini/antigravity/scratch/AEGISNET/experiments/scenarios"),
        results_dir=tmp_path / "results",
        models_dir=tmp_path / "models",
    )
    outcome = runner.run_scenario("exp02_single_link_failure", save_result=True)
    assert outcome.resilience_metrics is not None
    assert outcome.resilience_metrics.total_failures == 1
    assert len(outcome.recovery_events) >= 1
    assert Path(outcome.result_file).exists()
