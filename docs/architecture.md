# AEGISNET Architecture Overview

AEGISNET is structured as a two-level modular network resilience platform separating foundational graph networking (Level 1) from closed-loop autonomous intelligence, machine-learning fault detection, reinforcement-learning routing, and digital-twin validation (Level 2).

## High-Level System Architecture

```mermaid
flowchart TB
    subgraph UI["Presentation & Observability"]
        ST["Streamlit Engineering Dashboard (9 Tabs, Plotly)"]
        PROM["Prometheus Metrics (/metrics)"]
        GRAF["Grafana Dashboards"]
    end

    subgraph API["Control Plane API (FastAPI + Uvicorn)"]
        FAST["REST API (/api/v1/*)"]
        STATE["PlatformState Coordinator"]
        DB["SQLAlchemy ORM (SQLite / PostgreSQL + Alembic)"]
    end

    subgraph L2["Level 2: Intelligent Network Resilience"]
        REC["Autonomous Recovery Engine"]
        FD["Predictive Fault Detector (IsolationForest + RandomForest)"]
        RL["RL Routing Environment (Gymnasium + SB3 PPO)"]
        DT["Network Digital Twin (Isolated What-If Forks)"]
        ANA["Resilience Analytics (MTTR, MTBF, Availability, Efficiency)"]
    end

    subgraph L1["Level 1: Core Network Engineering"]
        TOPO["Topology Engine (NetworkX Graph + Snapshots)"]
        ROUTE["Routing Engine (Dijkstra, Yen K-Shortest, ECMP)"]
        SIM["Failure & Traffic Simulator (Link, Node, Congestion, Partition)"]
        MON["Network Health Engine (Availability, Latency, Loss, Throughput)"]
        EXP["Experiment Runner (YAML Scenarios 1-10)"]
    end

    subgraph LAB["Optional Linux Kernel Lab (Linux Host / VM)"]
        CLAB["Containerlab + FRRouting (OSPF / BGP / BFD)"]
        NETNS["iproute2 Network Namespaces + tc netem"]
    end

    ST --> FAST
    PROM --> FAST
    GRAF --> PROM
    FAST --> STATE
    STATE --> DB
    STATE --> L2
    STATE --> L1
    L2 --> L1
    TOPO -. "Containerlab YAML Export" .-> CLAB
    SIM -. "Equivalent Fault Semantics" .-> NETNS
```

## Two-Level Architectural Boundary

| Level | Responsibility | Implemented Modules |
|---|---|---|
| **Level 1** | Core graph topology, multi-metric routing, traffic & fault simulation, health telemetry, and reproducible experimentation | `topology`, `routing`, `simulation`, `monitoring`, `experiments` |
| **Level 2** | Closed-loop recovery, ML anomaly detection, Gymnasium/PPO routing benchmarks, isolated digital twin, and resilience analytics | `recovery`, `fault_detection`, `intelligence`, `digital_twin`, `analytics` |
| **Level 3 (Roadmap Only)** | Distributed multi-controller consensus, live eBPF/XDP data-plane programming, carrier-scale multi-region BGP control | Documented in `docs/roadmap.md` (not implemented) |

## Dependency Direction

1. `core` defines domain enums, exceptions, settings, and structured logging with zero upward dependencies.
2. Level 1 packages (`topology`, `routing`, `simulation`, `monitoring`) depend only on `core` and lower Level 1 layers.
3. Level 2 packages (`recovery`, `fault_detection`, `intelligence`, `digital_twin`, `analytics`) compose Level 1 engines cleanly without monkey-patching or circular imports.
4. `api` and `dashboard` act strictly as orchestration and presentation layers over `aegisnet` services.
