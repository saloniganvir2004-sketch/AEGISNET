# Network Fundamentals

## Graph Representation

AEGISNET models an autonomous network topology as an undirected weighted graph $G = (V, E)$, where:

- $V$ is the set of `NetworkNode` vertices (`router`, `switch`, `endpoint`, `controller`).
- $E$ is the set of `NetworkLink` edges connecting distinct node pairs $(u, v)$.

Each node tracks IPv4 (`ipaddress.ip_interface` validated), optional IPv6 (`fd00:...`), optional BGP Autonomous System Number (`asn`), `zone`, `capacity_gbps`, `processing_delay_ms`, and `OperationalState` (`up`, `degraded`, `down`).

## Link Delay & Queuing Model

For each active link $e \in E$ with bandwidth $B_e$ (Mbps), offered traffic $T_e$ (Mbps), and base propagation latency $d_{0,e}$ (ms):

$$\rho_e = \min\left(0.98, \frac{T_e}{B_e}\right)$$

$$d_{\text{eff}}(e) = d_{0,e} \cdot \left(1 + 0.5 \cdot \frac{\rho_e^2}{\max(0.02, 1 - \rho_e)}\right) \cdot \gamma_{\text{state}}$$

where $\gamma_{\text{state}} = 1.5$ when `state == degraded` and $1.0$ when `state == up`. This M/M/1-inspired queuing curve increases latency non-linearly as utilization approaches saturation while keeping graph edge weights strictly positive and finite.

## Congestion Tail-Drop & End-to-End Packet Loss

When offered traffic on a link exceeds capacity ($T_e > B_e$), the link acceptance ratio is $a_e = B_e / T_e$. Along an end-to-end path $P = (e_1, \dots, e_m)$ with explicit link packet loss rates $p_i \in [0, 1]$, total end-to-end delivery survival probability is:

$$S(P) = \min_{e \in P}\left(\min\left(1, \frac{B_e}{T_e}\right)\right) \cdot \prod_{i=1}^{m} (1 - p_i)$$

Effective packet loss percentage is $(1 - S(P)) \times 100$.

## Structural Resilience Primitives

- **Articulation Points**: Cut vertices computed via `networkx.articulation_points` identifying single-point-of-failure routers or switches.
- **Bridges**: Cut edges computed via `networkx.bridges` identifying links whose failure partitions the topology.
- **Reachable Pairs Ratio**: Fraction of unordered node pairs $\binom{|V|}{2}$ belonging to the same connected component of the active subgraph.
