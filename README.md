# AEGISNET — Autonomous Network Resilience and Intelligence Platform

AEGISNET is an engineering platform for modeling distributed network topologies, simulating faults and congestion, computing multi-metric routing decisions, executing closed-loop autonomous recovery, evaluating ML anomaly detection and RL routing policies, and running isolated Digital Twin simulations.

## Dashboard Preview

![AEGISNET Dashboard](assets/screenshots/dashboard.png)

## Project Creator

**Created and developed by Saloni Ganvir**
GitHub: [saloniganvir2004-sketch](https://github.com/saloniganvir2004-sketch)



---

## 1. Problem Statement & Engineering Objectives

Modern enterprise WANs and data-center backbones experience link cuts, router outages, microburst congestion, and topological partitions. Conventional static or single-metric shortest-path routing reacts slowly or routes traffic onto saturated paths.

AEGISNET addresses this across two strictly verified engineering levels:
- **Level 1 (Core Network Engineering)**: Graph-based topology engine (`NetworkX`), multi-metric routing (`hops`, `latency`, `igp_cost`, `composite`, `congestion_aware`), traffic & failure simulation, health monitoring, and reproducible YAML experimentation.
- **Level 2 (Intelligent Network Resilience)**: Closed-loop autonomous recovery, unsupervised/supervised fault detection (`IsolationForest` + `RandomForest`), Gymnasium/Stable-Baselines3 PPO routing benchmarks, an isolated Network Digital Twin, and resilience KPI analytics (`Availability`, `MTTR`, `MTBF`, `Recovery Rate`, `Routing Efficiency`).

---

## 2. Key Technical Contributions

1. **Physically Grounded Flow & Failure Simulator**: Preserves pre-fault flow paths when measuring outage impact, models M/M/1-style queuing delay ($\rho^2 / (1-\rho)$) and oversubscription tail-drops, and computes exact minimum edge-cuts for network partitions.
2. **Closed-Loop Autonomous Recovery**: Detects down paths and SLA breaches (`latency`, `loss`, `utilization`), recomputes congestion-aware priority routes, validates loop-freedom, and logs wall-clock recovery time.
3. **Honest ML & RL Evaluation**: Trains `IsolationForest` strictly on normal telemetry (`ROC-AUC = 0.9761`, `FPR = 0.0727`, `FNR = 0.1042`) and benchmarks `PPO` against `Static Shortest-Hop`, `Dynamic Lowest-Latency`, and `Congestion-Aware` baselines on identical seeded episodes.
4. **Isolated Digital Twin**: Forks post-fault snapshots to compare recovery strategies side-by-side without mutating live network state.
5. **Full Stack Observability & Reproducibility**: FastAPI REST control plane, SQLAlchemy + Alembic persistence (SQLite default, PostgreSQL ready), Prometheus `/metrics`, interactive Streamlit + Plotly dashboard, Containerlab/FRRouting Linux lab definitions, and 10 reproducible YAML experiment scenarios.

---

## 3. Architecture Overview

```mermaid
flowchart TB
    Dashboard["Streamlit + Plotly Dashboard (:8501)"] --> API["FastAPI Control Plane (:8000)"]
    Prometheus["Prometheus (:9090) & Grafana (:3000)"] --> API
    API --> State["PlatformState + SQLAlchemy/Alembic DB"]
    State --> L2["Level 2: Recovery | Fault Detection | RL Env | Digital Twin | Analytics"]
    State --> L1["Level 1: Topology | Routing | Failure & Traffic Sim | Health | Experiments"]
    L1 -. "Containerlab YAML & FRR/netns Lab" .-> LinuxLab["network_lab/ (Linux Host / VM)"]
```

Detailed design docs are available in [`docs/architecture.md`](docs/architecture.md) and [`docs/system_design.md`](docs/system_design.md).

---

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| **Networking & Graph** | NetworkX `3.7`, Python `ipaddress`, PyYAML `6.0.4`, Containerlab / FRRouting / `iproute2` lab configs |
| **ML & RL** | Scikit-learn `1.9.1`, Gymnasium `1.4.0`, Stable-Baselines3 `2.9.2`, PyTorch `2.15.0`, NumPy `2.5.5`, SciPy `1.18.1` |
| **Backend & Data** | FastAPI `0.165.0`, Pydantic `2.14.4`, Uvicorn `0.55.0`, SQLAlchemy `2.1.9`, Alembic `1.20.1`, PostgreSQL / SQLite |
| **Observability & UI** | Prometheus Client `0.26.0`, Grafana, Streamlit `1.67.0`, Plotly `7.2.0`, Pandas `3.1.2` |
| **Quality & Testing** | Pytest `9.2.0`, pytest-cov `7.1.0`, Ruff `0.17.6`, MyPy `2.4.1`, GitHub Actions |

---

## 5. Installation Instructions

### Local Python Environment (macOS Apple Silicon ARM64 / Linux)

```bash
git clone https://github.com/saloniganvir2004-sketch/AEGISNET.git
cd AEGISNET
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
cp .env.example .env
```

---

## 6. Execution Instructions

### Start the FastAPI Control Plane
```bash
uvicorn aegisnet.api.main:app --host 127.0.0.1 --port 8000 --reload
```
OpenAPI documentation: `http://127.0.0.1:8000/docs` | Prometheus metrics: `http://127.0.0.1:8000/metrics`

### Start the Streamlit Engineering Dashboard
```bash
streamlit run dashboard/app.py --server.port 8501
```

### Run All 10 Reproducible Experiments
```bash
python scripts/run_experiments.py --scenario all
```

### Docker Compose Stack (API + Dashboard + PostgreSQL + Prometheus + Grafana)
```bash
docker compose up --build
```

---

## 7. Network Topologies & Methodologies

- **Built-in Topologies**: `mesh_core` (8-node redundant core mesh + switches + dual-homed endpoints), `enterprise_wan` (12-node multi-region WAN), and `ring_access` (6-node resilient ring).
- **Routing Methodology**: Dijkstra shortest path, Yen's $k$-shortest paths, ECMP, and 5 configurable edge-cost functions ([`docs/routing_engine.md`](docs/routing_engine.md)).
- **Fault Detection & RL Methodology**: Simulator-backed 10-feature extraction, normal-only `IsolationForest`, optional `RandomForest` fault classifier, and `NetworkRoutingEnv` PPO benchmark ([`docs/machine_learning.md`](docs/machine_learning.md)).
- **Autonomous Recovery & Digital Twin**: Closed-loop SLA/outage detection with loop-free validation ([`docs/autonomous_recovery.md`](docs/autonomous_recovery.md)) and isolated what-if strategy ranking ([`docs/digital_twin.md`](docs/digital_twin.md)).

---

## 8. Experimental Validation (Scenarios 1–10)

All scenarios generate reproducible JSON reports under `experiments/results/`. See [`docs/experiments.md`](docs/experiments.md) for the complete table of observed metrics.

Key verified findings (seed `42`):
- **Single & Multi-Link Failures (`exp02`, `exp04`)**: `100.0%` recovery success rate with `0.34–0.36 ms` in-process rerouting convergence.
- **Congestion Avoidance (`exp05`)**: Rerouted impacted flows off saturated link `l_r1_r2`, maintaining `100.0%` flow availability and `0.468%` residual loss.
- **Repeated Failures (`exp10`)**: Across `5` sequential/overlapping faults (`MTBF = 1.75` steps), achieved `MTTR = 0.3653 ms` and `75.0%` recovery success rate.
- **RL vs Conventional Routing (`exp08`)**: PPO (`98.54%` delivery, `93.20%` fault recovery) beat `Static Shortest-Hop` (`93.33%` delivery, `68.93%` fault recovery), while global-state heuristics (`Dynamic Lowest-Latency`, `Congestion-Aware`) achieved `100.0%` delivery.
- **Anomaly Detection (`exp09`)**: Isolation Forest achieved `F1 = 0.9053`, `ROC-AUC = 0.9761`, `FPR = 0.0727`, `FNR = 0.1042`; supervised fault classification achieved `97.09%` accuracy.

---

## 9. Testing & Code Quality

```bash
ruff check src tests dashboard scripts
mypy src/aegisnet
pytest tests -v --cov=aegisnet --cov-report=term-missing
```

---

## 10. Limitations & Future Work

- **Limitations**: In-process flow simulation on macOS/Linux vs Linux-kernel `iproute2`/`FRRouting` lab execution; centralized controller timing vs distributed BGP/OSPF timer convergence. Detailed honestly in [`docs/limitations.md`](docs/limitations.md).
- **Future Directions (Level 3)**: Live Containerlab gNMI telemetry streaming, distributed Raft controller consensus, eBPF/XDP fast reroute, and GNN/MARL policies ([`docs/roadmap.md`](docs/roadmap.md)).

---

## 11. License & References

- Licensed under the [MIT License](LICENSE).
- References:
  - NetworkX Documentation: https://networkx.org/
  - Gymnasium & Stable-Baselines3: https://stable-baselines3.readthedocs.io/
  - Scikit-learn Isolation Forest: Liu et al., *Isolation Forest*, ICDM 2008.
  - FRRouting & Containerlab: https://containerlab.dev/ | https://frrouting.org/
