# Machine Learning & Reinforcement Learning Methodology

AEGISNET implements two distinct ML subsystems: **Predictive Fault Detection** (`src/aegisnet/fault_detection/`) and **Reinforcement-Learning Routing** (`src/aegisnet/intelligence/`).

## 1. Predictive Fault Intelligence

### Feature Vector (`FEATURE_NAMES`)

Each telemetry snapshot produces a 10-dimensional feature vector:

1. `availability_pct`
2. `mean_latency_ms`
3. `p95_latency_ms`
4. `packet_loss_pct`
5. `delivery_ratio_pct`
6. `max_link_utilization_pct`
7. `mean_link_utilization_pct`
8. `congested_link_count`
9. `active_links_ratio`
10. `latency_delta_ms` (first-order difference from prior telemetry tick)

### Models

- **Unsupervised Anomaly Detector**: `StandardScaler` + `IsolationForest` (`n_estimators=150`, configurable `contamination`) fitted **exclusively on normal-operation telemetry samples** produced by running `TrafficSimulator` + `NetworkHealthEngine` under stochastic traffic bursts.
- **Supervised Fault Classifier (Optional)**: When labeled fault episodes (`normal`, `congestion`, `link_failure`, `node_failure`) are supplied, a `StandardScaler` + `RandomForestClassifier` (`n_estimators=120`, `class_weight="balanced"`) classifies the specific fault mode.

### Observed Evaluation (Experiment 9, Seed 42)

Evaluated on held-out simulator samples (`55` normal, `48` faulty):

- **Isolation Forest (Binary Anomaly Detection)**:
  - Precision: `0.9149` | Recall: `0.8958` | F1: `0.9053` | ROC-AUC: `0.9761`
  - Confusion Matrix: `TP=43`, `FP=4`, `TN=51`, `FN=5`
  - False Positive Rate (FPR): `0.0727` | False Negative Rate (FNR): `0.1042`
- **Supervised RandomForest Fault Typing**:
  - Multiclass Accuracy: `0.9709`

## 2. Reinforcement-Learning Routing (`NetworkRoutingEnv`)

### MDP Formulation

- **State Space**: `Box(0, 10, shape=(3 * |E| + 1 + 3 * K,))` containing per-link `[utilization_ratio, normalized_latency, is_up]`, normalized demand bandwidth, and per-candidate-path `[is_up, normalized_latency, max_utilization]`.
- **Action Space**: `Discrete(K)` ($K = 4$ precomputed simple paths for the active flow pair).
- **Reward Function**:
  $$R = 2.0 + \mathbb{1}_{\text{fault avoided}} \cdot 1.0 - 0.04 \cdot d_{\text{path}} - 3.0 \cdot \max(0, \rho_{\max} - 0.85) - 0.5 \cdot \text{loss}(\%)$$
  Broken path selections receive $-6.0$ when a valid alternative existed, or $-1.0$ during unavoidable outages.

### Benchmark Results vs Conventional Baselines (Experiment 8, 8,192 PPO Timesteps, 20 Eval Episodes)

| Policy | Mean Episode Reward | Delivery Rate | Mean Latency | Packet Loss | Failure Recovery Rate |
|---|---:|---:|---:|---:|---:|
| **PPO (RL)** (3.60 s CPU train) | `34.6129` | `98.54%` | `16.04 ms` | `1.458%` | `93.20%` |
| **Static Shortest-Hop** | `24.7230` | `93.33%` | `15.48 ms` | `6.667%` | `68.93%` |
| **Dynamic Lowest-Latency** | `38.5628` | `100.00%` | `15.035 ms` | `0.000%` | `100.00%` |
| **Congestion-Aware Heuristic** | `38.4868` | `100.00%` | `15.125 ms` | `0.000%` | `100.00%` |

**Engineering Interpretation**: PPO improves failure recovery by `+24.27` percentage points over static shortest-hop routing after just ~3.6 seconds of CPU training, whereas deterministic graph heuristics with full global link-state visibility still achieve `100%` delivery without stochastic policy variance.
