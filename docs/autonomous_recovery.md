# Autonomous Recovery Engine

`AutonomousRecoveryEngine` (`src/aegisnet/recovery/engine.py`) implements a closed-loop Detect → Reroute → Validate → Record pipeline.

## Closed-Loop Workflow

```mermaid
flowchart LR
    A["1. Pre-Recovery Snapshot"] --> B["2. Detect Impacted Flows (Down / Congestion / SLA Breach)"]
    B -->|"None Impacted"| N["Record NO_ACTION_NEEDED"]
    B -->|"Impacted Flows Found"| C["3. Priority-Ordered Rerouting on Active Graph"]
    C --> D["4. Post-Recovery Traffic & Health Evaluation"]
    D --> E["5. Loop-Freedom & Connectivity Validation"]
    E --> F["6. Record RecoveryEvent + Update Prometheus Metrics"]
```

## Detection Criteria

`detect_impacted_demands()` flags any flow satisfying one or more conditions:

- Flow is disconnected (`not connected` or empty `active_path`)
- Any node or link on `active_path` has `state == DOWN`
- Any link on `active_path` exceeds `sla_max_utilization_pct` (default `85.0%`)
- End-to-end latency exceeds `sla_max_latency_ms` (default `80.0 ms`)
- Packet loss exceeds `sla_max_loss_pct` (default `2.0%`)

## Validation & Outcomes

After priority-ordered path recomputation, the engine verifies:

1. **Loop freedom**: `len(path) == len(set(path))` for every connected flow.
2. **Recoverability**:
   - `success`: All impacted demands rerouted and loop-free.
   - `partial`: Some impacted demands rerouted, while others remain unreachable (e.g., an endpoint or destination router itself failed).
   - `no_alternative`: No surviving path exists for any impacted demand (e.g., topological partition).
3. **Timing**: Wall-clock decision + reallocation + validation duration is measured via `time.perf_counter()` in milliseconds and recorded in `RecoveryEvent.recovery_time_ms` and Prometheus histogram `aegisnet_recovery_duration_ms`.
