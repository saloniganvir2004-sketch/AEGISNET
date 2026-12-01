# System Design

## Runtime State Coordination

`PlatformState` (`src/aegisnet/api/state.py`) coordinates an active `TopologyEngine`, `RoutingEngine`, `TrafficSimulator`, `FailureSimulator`, `NetworkHealthEngine`, `AutonomousRecoveryEngine`, `NetworkDigitalTwin`, `PredictiveFaultDetector`, `ResilienceAnalyticsEngine`, and `ExperimentRunner` under a re-entrant lock (`threading.RLock`).

### Request & Telemetry Flow

```mermaid
sequenceDiagram
    participant Client as Dashboard / REST Client
    participant API as FastAPI Router
    participant Fail as FailureSimulator
    participant Traf as TrafficSimulator
    participant Health as NetworkHealthEngine
    participant Rec as AutonomousRecoveryEngine
    participant DB as SQLAlchemy Store

    Client->>API: POST /api/v1/failures/link
    API->>Fail: inject_link_failure(link_id)
    API->>DB: persist_failure(event)
    API->>Traf: allocate_demands(preserve_existing_paths=True)
    Traf-->>API: FlowAllocationSummary (broken flows marked DOWN)
    API->>Health: evaluate(topology, summary)
    Health-->>API: NetworkHealthSnapshot (degraded/critical)
    API-->>Client: FailureEvent + Impacted Health

    Client->>API: POST /api/v1/recovery/run
    API->>Rec: recover(demands, metric=congestion_aware)
    Rec->>Rec: detect_impacted_demands() -> reroute -> validate
    Rec-->>API: RecoveryEvent (recovery_time_ms, route_changes)
    API->>DB: persist_recovery(event)
    API-->>Client: RecoveryEvent + Restored Health
```

## Persistence Schema

Relational persistence is managed via SQLAlchemy 2.0 ORM (`src/aegisnet/database/models.py`) and Alembic migrations (`src/aegisnet/database/migrations/`):

- **`failure_events`**: Stores `event_id`, `failure_type`, `targets_json`, `description`, `injected_step`, `resolved_step`, `active`, `created_at`.
- **`recovery_events`**: Stores `event_id`, `status`, `metric_used`, `recovery_time_ms`, `pre_availability_pct`, `post_availability_pct`, `validation_passed`, `details_json`, `created_at`.
- **`experiment_runs`**: Stores `scenario_id`, `scenario_name`, `topology_preset`, `status`, `summary_json`, `result_path`, `created_at`.

SQLite (`sqlite:///./aegisnet.db`) is configured as the zero-dependency local default, while PostgreSQL (`postgresql+psycopg2://...`) is enabled via `AEGISNET_DATABASE_URL` and `docker-compose.yml`.

## Configuration & Observability

- **Configuration**: `Settings` (`pydantic-settings`) loads environment variables prefixed with `AEGISNET_` and `.env`.
- **Structured Logging**: `StructuredFormatter` emits ISO-8601 UTC timestamps, log levels, logger namespaces, and structured `key=value` or JSON context fields.
- **Prometheus Metrics**: `/metrics` exposes `aegisnet_availability_pct`, `aegisnet_mean_latency_ms`, `aegisnet_packet_loss_pct`, `aegisnet_throughput_mbps`, `aegisnet_max_link_utilization_pct`, `aegisnet_active_failures`, `aegisnet_recoveries_total`, and `aegisnet_recovery_duration_ms`.
