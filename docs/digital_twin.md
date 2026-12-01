# Network Digital Twin

`NetworkDigitalTwin` (`src/aegisnet/digital_twin/twin.py`) maintains an isolated virtual replica of the active `TopologyEngine` to validate failure impact and compare candidate recovery strategies safely before mutating live state.

## Isolation & Forking Architecture

```mermaid
flowchart TB
    LIVE["Live TopologyEngine"] -->|"clone() Snapshot"| TWIN["Digital Twin Replica"]
    TWIN --> BASE["Baseline Flow Allocation"]
    BASE --> FAULT["Inject Hypothetical Faults + Traffic Scale"]
    FAULT --> IMPACT["Capture Impacted Snapshot"]
    IMPACT --> F1["Fork: HOPS"]
    IMPACT --> F2["Fork: LATENCY"]
    IMPACT --> F3["Fork: COMPOSITE"]
    IMPACT --> F4["Fork: CONGESTION_AWARE"]
    F1 & F2 & F3 & F4 --> CMP["Rank Strategies (Availability -> Loss -> Latency)"]
```

## Strategy Ranking Criterion

Each candidate strategy executes `AutonomousRecoveryEngine.recover()` on an identical post-fault snapshot fork. Strategies are ranked lexicographically by:

1. Highest post-recovery flow availability (`post_health.availability_pct`)
2. Lowest post-recovery packet loss (`post_health.packet_loss_pct`)
3. Lowest post-recovery mean end-to-end latency (`post_health.mean_latency_ms`)

Each `TwinStrategyResult` records `availability_delta_pct`, `latency_delta_ms`, `rerouted_flow_count`, explicit `changed_routes` (`from` -> `to`), and non-UP elements.
