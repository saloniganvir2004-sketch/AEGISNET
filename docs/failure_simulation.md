# Failure Simulation Methodology

`FailureSimulator` (`src/aegisnet/simulation/failures.py`) injects deterministic, reversible network faults and records immutable `FailureEvent` entries.

## Supported Fault Types

1. **Link Failure (`link_down`)**: Transitions a target `NetworkLink` to `OperationalState.DOWN`, removing it from $G_{\text{active}}$.
2. **Router/Node Failure (`node_down`)**: Transitions the target `NetworkNode` to `OperationalState.DOWN` and cascades outage state to all incident links.
3. **Congestion (`congestion`)**: Adds synthetic background traffic (`injected_load_mbps`), propagation latency penalty (`extra_latency_ms`), and packet loss (`extra_loss_pct`), marking the link `DEGRADED`. Baseline values are saved so `clear_congestion()` restores exact pre-fault attributes.
4. **Network Partition (`partition`)**: Fails either explicit `cut_link_ids` or automatically computes a minimum edge-cut (`networkx.minimum_edge_cut`) to split the active graph into $\ge 2$ disconnected components.

## Pre-Recovery Impact Measurement

To accurately measure service interruption *before* autonomous recovery reroutes flows, `TrafficSimulator.allocate_demands(..., preserve_existing_paths=True)` checks whether each demand's previously assigned `active_path` remains operational:

- If operational, the demand stays on its current path (observing any increased queuing delay or congestion drops).
- If any node or link along `active_path` is `DOWN`, the demand is marked `connected = False` with `100%` loss while retaining the broken `active_path` reference so `AutonomousRecoveryEngine` can diagnose the exact failed element (`link_down:<id>` or `node_down:<id>`) and log accurate `old_path -> new_path` transitions.
