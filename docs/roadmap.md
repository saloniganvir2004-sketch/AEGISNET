# Roadmap (Level 3 — Future Work)

Per the two-level implementation boundary, AEGISNET stops at **Level 2**. The following Level 3 capabilities are intentionally deferred for future phases:

1. **Live Containerlab & FRRouting Telemetry Bridge**:
   - Stream real interface counters, BGP/OSPF adjacency states, and `tc netem` impairment hooks from Linux Containerlab topologies into `PlatformState` via gNMI/NETCONF or FRR `vtysh` exporters.

2. **Distributed Multi-Controller & Consensus Control Plane**:
   - Partition-tolerant controller clustering (Raft/etcd) for multi-region SDN resilience without a single-controller bottleneck.

3. **Data-Plane Programmability (eBPF / XDP / P4)**:
   - Sub-millisecond fast-reroute (FRR) and in-band network telemetry (INT) backed by Linux eBPF/XDP programs.

4. **Multi-Agent & Graph Neural Network RL Policies**:
   - Topology-agnostic Graph Neural Network (GNN) policy encoders and Multi-Agent Reinforcement Learning (MARL) across larger ISP topologies (50–500 nodes) with packet-level validation in `ns-3` or `Mininet`.
