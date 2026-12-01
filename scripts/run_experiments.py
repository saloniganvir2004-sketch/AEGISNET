"""CLI entry point to execute reproducible AEGISNET experiment scenarios."""

from __future__ import annotations

import argparse
from pathlib import Path

from aegisnet.experiments import ExperimentRunner


def main() -> None:
    parser = argparse.ArgumentParser(description="Run AEGISNET reproducible experiment scenarios.")
    parser.add_argument(
        "--scenario",
        default="all",
        help="Scenario ID (e.g., exp01_normal_operation) or 'all' to run scenarios 1-10.",
    )
    parser.add_argument(
        "--scenarios-dir",
        type=Path,
        default=Path("experiments/scenarios"),
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path("experiments/results"),
    )
    parser.add_argument(
        "--models-dir",
        type=Path,
        default=Path("models"),
    )
    args = parser.parse_args()

    runner = ExperimentRunner(
        scenarios_dir=args.scenarios_dir,
        results_dir=args.results_dir,
        models_dir=args.models_dir,
    )
    scenarios = runner.list_scenarios()
    targets = (
        [s.scenario_id for s in scenarios] if args.scenario == "all" else [args.scenario]
    )

    for sid in targets:
        outcome = runner.run_scenario(sid, save_result=True)
        kpi = outcome.resilience_metrics
        print(
            f"[OK] {outcome.scenario_id}: availability={kpi.availability_pct if kpi else 'N/A'}% "
            f"mttr_ms={kpi.mttr_ms if kpi else None} "
            f"failures={len(outcome.failure_events)} recoveries={len(outcome.recovery_events)} "
            f"-> {outcome.result_file}"
        )


if __name__ == "__main__":
    main()
