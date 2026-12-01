# Routing Engine Methodology

`RoutingEngine` (`src/aegisnet/routing/engine.py`) computes optimal, backup, and multi-path routes over the active operational subgraph $G_{\text{active}}$.

## Configurable Link Cost Functions

Implemented in `src/aegisnet/routing/metrics.py`:

1. **`hops`**: Uniform unit weight $w_e = 1.0$ (minimum hop count).
2. **`latency`**: Effective queuing-adjusted latency $w_e = d_{\text{eff}}(e)$.
3. **`igp_cost`**: OSPF-style reference-bandwidth cost with 100 Gbps reference:
   $$w_e = \frac{100{,}000}{B_e(\text{Mbps})} \cdot \gamma_{\text{degraded}}$$
4. **`composite`**: Weighted normalized combination of latency, inverse spare bandwidth, explicit packet loss, and link utilization:
   $$w_e = \left(\beta_1 \frac{d_{\text{eff}}(e)}{10} + \beta_2 \frac{1000}{\max(10, B_e - T_e)} + \beta_3 p_e(\%) + \beta_4 \frac{u_e(\%)}{100}\right) \cdot \gamma_{\text{degraded}}$$
5. **`congestion_aware`**: Applies a quadratic utilization penalty plus an accelerated penalty above 85% utilization so new flows actively avoid congested hotspots:
   $$w_e = \frac{d_{\text{eff}}(e)}{10} \cdot \left(1 + 3\rho_e^2 + \mathbb{1}_{\rho_e \ge 0.85} (10(\rho_e - 0.85))^2\right) \cdot (1 + 0.5 p_e(\%)) \cdot \gamma_{\text{degraded}}$$

## Algorithms

- **Shortest-Path Routing**: Dijkstra's algorithm (`networkx.shortest_path`) over weighted $G_{\text{active}}$.
- **Alternative Path Selection**: Yen's $k$-shortest simple paths (`networkx.shortest_simple_paths`).
- **ECMP**: Selects up to $m$ candidate paths whose total cost lies within $(1 + \tau) \cdot c_{\min}$ (default $\tau = 0.05$).
- **FIB Generation**: Computes destination-indexed forwarding tables (`destination`, `next_hop`, `outgoing_link_id`, `path`, `total_cost`, `total_latency_ms`) for any node.
