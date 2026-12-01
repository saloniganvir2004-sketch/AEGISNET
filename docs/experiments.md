# Reproducible Experiments (Scenarios 1–10)

All 10 scenarios are defined declaratively in `experiments/scenarios/*.yaml` and executed via:

```bash
python scripts/run_experiments.py --scenario all
```

Every run writes a self-contained JSON report to `experiments/results/<scenario_id>.json` containing the initial topology, scenario configuration, injected failures, health state transitions, routing decisions, recovery outcomes, and computed resilience KPIs.

## Observed Results Summary (Seed 42)

| Scenario | Description | Availability | Mean Latency | Packet Loss | MTTR | Recovery Rate | Failures / Recoveries |
|---|---|---:|---:|---:|---:|---:|---:|
| `exp01_normal_operation` | Nominal core-mesh baseline | `100.00%` | `12.566 ms` | `0.000%` | `N/A` | `N/A` | `0 / 0` |
| `exp02_single_link_failure` | Fail `l_r1_r2`, recover, restore | `87.50%` | `12.713 ms` | `14.655%` | `0.3601 ms` | `100.0%` | `1 / 1` |
| `exp03_router_failure` | Fail router `r2`, recover, restore | `75.00%` | `13.426 ms` | `23.546%` | `0.3335 ms` | `50.0%` | `1 / 2` |
| `exp04_multi_link_failure` | Concurrent `l_r1_r2` & `l_r3_r4` failures | `90.00%` | `14.271 ms` | `11.724%` | `0.3455 ms` | `100.0%` | `2 / 1` |
| `exp05_network_congestion` | `+950 Mbps`, `+35 ms`, `+4% loss` on `l_r1_r2` | `100.00%` | `21.117 ms` | `0.468%` | `0.3861 ms` | `100.0%` | `1 / 1` |
| `exp06_network_partition` | Cut `l_ep1_sw1` isolating `ep1` | `75.00%` | `11.001 ms` | `29.310%` | `0.3011 ms` | `0.0%` | `1 / 1` |
| `exp07_autonomous_recovery` | WAN Digital Twin + `w_use_euc` outage | `95.83%` | `55.623 ms` | `2.857%` | `0.5700 ms` | `100.0%` | `1 / 1` |
| `exp08_routing_vs_rl` | PPO vs Hop/Latency/Congestion baselines | `100.00%` | `12.566 ms` | `0.000%` | `N/A` | `93.20%` (PPO) | `0 / 0` |
| `exp09_anomaly_detection` | IsolationForest + RandomForest evaluation | `100.00%` | `12.566 ms` | `0.000%` | `N/A` | `N/A` | `0 / 0` |
| `exp10_repeated_failures` | 5 sequential/overlapping faults (`MTBF=1.75` steps) | `81.82%` | `12.354 ms` | `19.570%` | `0.3653 ms` | `75.0%` | `5 / 4` |

> **Note on `exp03_router_failure`**: When router `r2` itself goes `DOWN`, transit flows (`ep1 -> ep2`, `ep2 -> ep1`) successfully reroute via `r3 -> r4`, while `flow_r2_r3` (whose source is `r2`) is unrecoverable until `r2` is restored, yielding a `50.0%` full-recovery rate across the two recovery triggers (`partial` on failure, `success` on node restore).
