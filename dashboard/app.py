"""AEGISNET Streamlit Network Engineering Dashboard communicating with FastAPI backend."""

from __future__ import annotations

import os
from typing import Any

import httpx
import pandas as pd
import plotly.express as px
import streamlit as st

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.charts import build_health_history_figure, build_topology_figure

API_BASE_URL = os.getenv("AEGISNET_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

st.set_page_config(
    page_title="AEGISNET | Autonomous Network Resilience Platform",
    page_icon="🛡️",
    layout="wide",
)


def api_get(path: str) -> dict[str, Any]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{API_BASE_URL}{path}")
        resp.raise_for_status()
        return resp.json()


def api_post(path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    with httpx.Client(timeout=120.0) as client:
        resp = client.post(f"{API_BASE_URL}{path}", json=payload)
        resp.raise_for_status()
        return resp.json()


def main() -> None:
    st.title("AEGISNET — Autonomous Network Resilience & Intelligence Platform")
    st.caption(f"Connected API Endpoint: `{API_BASE_URL}`")

    try:
        health_api = api_get("/health")
    except Exception as exc:
        st.error(
            f"Backend API at `{API_BASE_URL}` is unreachable ({exc}). "
            "Start the backend with: `uvicorn aegisnet.api.main:app --reload`"
        )
        st.stop()

    # Load live topology, monitoring, and analytics data
    topo_payload = api_get("/api/v1/topology")
    monitoring_payload = api_get("/api/v1/monitoring/health")
    analytics_payload = api_get("/api/v1/analytics/summary")
    failures_payload = api_get("/api/v1/failures")
    recovery_payload = api_get("/api/v1/recovery/history")

    topology_dict = topo_payload["topology"]
    summary = topology_dict["summary"]
    current_health = monitoring_payload["current"]
    node_ids = [n["id"] for n in topology_dict["nodes"]]
    link_ids = [lnk["id"] for lnk in topology_dict["links"]]

    # Sidebar Controls
    with st.sidebar:
        st.header("Platform Controls")
        st.success(f"API Status: {health_api['status'].upper()} | v{health_api['version']}")
        presets = topo_payload.get("available_presets", ["mesh_core"])
        current_preset = topo_payload.get("preset", "mesh_core")
        selected_preset = st.selectbox(
            "Topology Preset",
            options=presets,
            index=presets.index(current_preset) if current_preset in presets else 0,
        )
        if st.button("Load Selected Preset", use_container_width=True):
            api_post("/api/v1/topology/preset", {"preset_name": selected_preset})
            st.rerun()

        if st.button("Refresh Telemetry", use_container_width=True):
            st.rerun()

        st.divider()
        st.markdown(f"**Topology:** `{topology_dict['name']}`")
        st.markdown(f"**Nodes:** {summary['node_count']} | **Links:** {summary['link_count']}")
        st.markdown(f"**Connected:** `{summary['connected']}`")
        st.markdown(f"**Active Failures:** `{failures_payload['active_count']}`")

    tabs = st.tabs(
        [
            "1. Overview & Topology",
            "2. Node & Link Status",
            "3. Routing Intelligence",
            "4. Failure Simulation",
            "5. Autonomous Recovery",
            "6. Anomaly Detection",
            "7. Digital Twin",
            "8. Experiments",
            "9. Resilience Analytics",
        ]
    )

    # 1. Overview & Interactive Network Topology
    with tabs[0]:
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Health Status", current_health["health_status"].upper())
        c2.metric("Availability", f"{current_health['availability_pct']:.2f}%")
        c3.metric("Mean Latency", f"{current_health['mean_latency_ms']:.2f} ms")
        c4.metric("Packet Loss", f"{current_health['packet_loss_pct']:.2f}%")
        c5.metric("Throughput", f"{current_health['throughput_mbps']:.1f} Mbps")
        c6.metric("Active Failures", failures_payload["active_count"])

        highlight = st.session_state.get("highlight_path", None)
        st.plotly_chart(
            build_topology_figure(topology_dict, highlight_path=highlight), use_container_width=True
        )

        col_a, col_b = st.columns(2)
        with col_a:
            st.subheader("Structural Resilience Indicators")
            st.write(
                {
                    "Connected Components": summary["components"],
                    "Reachable Pairs Ratio": summary["reachable_pairs_ratio"],
                    "Articulation Points (SPOF Nodes)": summary["articulation_points"],
                    "Critical Bridge Links": summary["bridges"],
                    "Disconnected Nodes": summary["disconnected_nodes"],
                }
            )
        with col_b:
            st.subheader("Active Traffic Demands")
            demands_df = pd.DataFrame(topo_payload.get("demands", []))
            if not demands_df.empty:
                st.dataframe(
                    demands_df[
                        [
                            "id",
                            "source",
                            "target",
                            "demand_mbps",
                            "delivered_mbps",
                            "latency_ms",
                            "packet_loss_pct",
                            "connected",
                        ]
                    ],
                    use_container_width=True,
                )

    # 2. Node and Link Status
    with tabs[1]:
        st.subheader("Network Nodes")
        nodes_df = pd.DataFrame(topology_dict["nodes"])
        if not nodes_df.empty:
            st.dataframe(
                nodes_df[
                    [
                        "id",
                        "name",
                        "node_type",
                        "ip_address",
                        "ipv6_address",
                        "asn",
                        "zone",
                        "capacity_gbps",
                        "state",
                    ]
                ],
                use_container_width=True,
            )

        st.subheader("Network Links")
        links_df = pd.DataFrame(topology_dict["links"])
        if not links_df.empty:
            st.dataframe(
                links_df[
                    [
                        "id",
                        "source",
                        "target",
                        "bandwidth_mbps",
                        "traffic_mbps",
                        "utilization_pct",
                        "base_latency_ms",
                        "effective_latency_ms",
                        "packet_loss_pct",
                        "igp_cost",
                        "state",
                    ]
                ],
                use_container_width=True,
            )

    # 3. Routing Intelligence
    with tabs[2]:
        st.subheader("Path Computation & Algorithm Comparison")
        r1, r2, r3, r4 = st.columns(4)
        src = r1.selectbox("Source Node", node_ids, index=0, key="route_src")
        dst = r2.selectbox("Target Node", node_ids, index=len(node_ids) - 1, key="route_dst")
        metric = r3.selectbox(
            "Routing Metric",
            ["congestion_aware", "latency", "composite", "igp_cost", "hops"],
            key="route_metric",
        )
        k_val = r4.slider("Alternative Paths (k)", min_value=1, max_value=6, value=3)

        b1, b2 = st.columns(2)
        if b1.button("Compute K-Shortest Paths", use_container_width=True):
            try:
                res = api_post(
                    "/api/v1/routing/k-shortest",
                    {"source": src, "target": dst, "metric": metric, "k": k_val},
                )
                paths = res.get("paths", [])
                if paths:
                    st.session_state["highlight_path"] = paths[0]["path"]
                    st.dataframe(pd.DataFrame(paths), use_container_width=True)
                else:
                    st.warning("No operational paths available between selected nodes.")
            except httpx.HTTPStatusError as exc:
                st.error(exc.response.json().get("detail", str(exc)))

        if b2.button("Compare All Routing Metrics", use_container_width=True):
            cmp_res = api_post(
                "/api/v1/routing/compare",
                {"source": src, "target": dst, "metric": metric},
            )
            rows = []
            for alg, info in cmp_res.get("results", {}).items():
                if info:
                    rows.append(
                        {
                            "algorithm": alg,
                            "path": " -> ".join(info["path"]),
                            "hops": info["hop_count"],
                            "cost": info["total_cost"],
                            "latency_ms": info["total_latency_ms"],
                            "bottleneck_mbps": info["bottleneck_bandwidth_mbps"],
                            "max_util_pct": info["max_utilization_pct"],
                        }
                    )
                else:
                    rows.append(
                        {"algorithm": alg, "path": cmp_res.get("errors", {}).get(alg, "No Path")}
                    )
            st.dataframe(pd.DataFrame(rows), use_container_width=True)

        st.subheader("Node Forwarding Table (FIB)")
        fib_node = st.selectbox("Inspect FIB for Node", node_ids, key="fib_node")
        if st.button("Load FIB"):
            fib_res = api_get(f"/api/v1/routing/fib/{fib_node}")
            st.dataframe(pd.DataFrame(fib_res["entries"]), use_container_width=True)

    # 4. Failure Simulation
    with tabs[3]:
        st.subheader("Fault Injection Controls")
        fc1, fc2, fc3 = st.columns(3)
        with fc1:
            fail_link = st.selectbox("Target Link", link_ids, key="fail_link_sel")
            if st.button("Inject Link Failure", use_container_width=True):
                try:
                    api_post("/api/v1/failures/link", {"link_id": fail_link})
                    st.rerun()
                except httpx.HTTPStatusError as exc:
                    st.error(exc.response.json().get("detail", str(exc)))

        with fc2:
            fail_node = st.selectbox("Target Node", node_ids, key="fail_node_sel")
            if st.button("Inject Router/Node Failure", use_container_width=True):
                try:
                    api_post("/api/v1/failures/node", {"node_id": fail_node})
                    st.rerun()
                except httpx.HTTPStatusError as exc:
                    st.error(exc.response.json().get("detail", str(exc)))

        with fc3:
            cong_link = st.selectbox("Congestion Target Link", link_ids, key="cong_link_sel")
            cong_load = st.number_input(
                "Injected Load (Mbps)", min_value=100.0, max_value=3000.0, value=950.0
            )
            if st.button("Inject Link Congestion", use_container_width=True):
                try:
                    api_post(
                        "/api/v1/failures/congestion",
                        {"link_id": cong_link, "injected_load_mbps": cong_load},
                    )
                    st.rerun()
                except httpx.HTTPStatusError as exc:
                    st.error(exc.response.json().get("detail", str(exc)))

        pc1, pc2 = st.columns(2)
        if pc1.button("Inject Automatic Min-Cut Partition", use_container_width=True):
            try:
                api_post("/api/v1/failures/partition", {})
                st.rerun()
            except httpx.HTTPStatusError as exc:
                st.error(exc.response.json().get("detail", str(exc)))
        if pc2.button("Restore All Faults", type="primary", use_container_width=True):
            api_post("/api/v1/failures/restore-all", {})
            st.rerun()

        st.subheader("Failure Event Log")
        if failures_payload["events"]:
            st.dataframe(pd.DataFrame(failures_payload["events"]), use_container_width=True)
        else:
            st.info("No failures recorded in the current session.")

    # 5. Autonomous Recovery
    with tabs[4]:
        st.subheader("Autonomous Fault Detection & Rerouting")
        rec_metric = st.selectbox(
            "Recovery Routing Metric",
            ["congestion_aware", "latency", "composite", "igp_cost", "hops"],
            key="rec_metric",
        )
        if st.button("Run Autonomous Recovery", type="primary"):
            rec_res = api_post("/api/v1/recovery/run", {"metric": rec_metric})
            ev = rec_res["recovery_event"]
            st.success(
                f"Recovery Status: {ev['status'].upper()} | "
                f"Time: {ev['recovery_time_ms']:.3f} ms | "
                f"Availability: {ev['pre_availability_pct']}% -> {ev['post_availability_pct']}%"
            )
            if ev["route_changes"]:
                st.dataframe(pd.DataFrame(ev["route_changes"]), use_container_width=True)

        st.subheader("Recovery History")
        if recovery_payload["events"]:
            st.dataframe(pd.DataFrame(recovery_payload["events"]), use_container_width=True)
        else:
            st.info("No autonomous recovery events executed yet.")

    # 6. Anomaly Detection
    with tabs[5]:
        st.subheader("Predictive Fault Intelligence (Isolation Forest + RandomForest)")
        ac1, ac2, ac3 = st.columns(3)
        n_norm = ac1.number_input("Normal Samples", min_value=30, max_value=500, value=160)
        n_fault = ac2.number_input("Fault Samples", min_value=30, max_value=500, value=100)
        contam = ac3.slider(
            "Isolation Forest Contamination", min_value=0.02, max_value=0.25, value=0.08
        )
        if st.button("Train & Evaluate Fault Detector"):
            res = api_post(
                "/api/v1/fault-detection/train",
                {
                    "preset_name": current_preset,
                    "n_normal": int(n_norm),
                    "n_faulty": int(n_fault),
                    "contamination": float(contam),
                },
            )
            st.session_state["last_fd_eval"] = res["evaluation"]

        fd_status = api_get("/api/v1/fault-detection/status")
        eval_report = fd_status.get("last_evaluation") or st.session_state.get("last_fd_eval")
        if eval_report:
            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("Precision", f"{eval_report['precision']:.3f}")
            m2.metric("Recall", f"{eval_report['recall']:.3f}")
            m3.metric("F1 Score", f"{eval_report['f1_score']:.3f}")
            m4.metric("FPR", f"{eval_report['false_positive_rate']:.3f}")
            m5.metric("FNR", f"{eval_report['false_negative_rate']:.3f}")
            cm_df = pd.DataFrame(
                [[eval_report["tn"], eval_report["fp"]], [eval_report["fn"], eval_report["tp"]]],
                index=["Actual Normal", "Actual Fault"],
                columns=["Pred Normal", "Pred Fault"],
            )
            st.dataframe(cm_df, use_container_width=True)
        if fd_status.get("current_prediction"):
            st.subheader("Current Network State Prediction")
            st.json(fd_status["current_prediction"])

    # 7. Digital Twin
    with tabs[6]:
        st.subheader("Network Digital Twin — Isolated What-If Simulation")
        dt1, dt2, dt3 = st.columns(3)
        twin_type = dt1.selectbox("Hypothetical Fault", ["link_down", "node_down", "congestion"])
        twin_target = dt2.selectbox(
            "Target Entity",
            node_ids if twin_type == "node_down" else link_ids,
        )
        traffic_scale = dt3.slider(
            "Traffic Load Multiplier", min_value=0.5, max_value=2.5, value=1.0, step=0.1
        )
        if st.button("Run Isolated Digital Twin Simulation", type="primary"):
            twin_res = api_post(
                "/api/v1/digital-twin/simulate",
                {
                    "faults": [{"failure_type": twin_type, "target_id": twin_target}],
                    "traffic_scale": float(traffic_scale),
                },
            )
            st.success(f"Recommended Recovery Strategy: `{twin_res['recommended_strategy']}`")
            rows = []
            for item in twin_res["strategy_results"]:
                rows.append(
                    {
                        "strategy": item["strategy"],
                        "recovery_status": item["recovery_event"]["status"],
                        "post_availability_pct": item["post_health"]["availability_pct"],
                        "post_latency_ms": item["post_health"]["mean_latency_ms"],
                        "post_loss_pct": item["post_health"]["packet_loss_pct"],
                        "recovery_time_ms": item["recovery_event"]["recovery_time_ms"],
                        "rerouted_flows": item["state_changes"]["rerouted_flow_count"],
                    }
                )
            st.dataframe(pd.DataFrame(rows), use_container_width=True)

    # 8. Experiment Management
    with tabs[7]:
        st.subheader("Reproducible Experiments (Scenarios 1-10)")
        scenarios = api_get("/api/v1/experiments/scenarios")["scenarios"]
        scen_map = {f"{s['scenario_id']} — {s['name']}": s for s in scenarios}
        chosen_label = st.selectbox("Select Scenario", list(scen_map.keys()))
        chosen = scen_map[chosen_label]
        st.write(chosen["description"])
        if st.button("Execute Selected Experiment"):
            with st.spinner(f"Running {chosen['scenario_id']}..."):
                outcome = api_post(f"/api/v1/experiments/run/{chosen['scenario_id']}")
            st.success(
                f"Completed `{outcome['scenario_id']}`. Saved to `{outcome.get('result_file')}`."
            )
            if outcome.get("resilience_metrics"):
                st.json(outcome["resilience_metrics"])
            if outcome.get("extra_results"):
                st.json(outcome["extra_results"])

        results_info = api_get("/api/v1/experiments/results")
        if results_info["runs"]:
            st.subheader("Recent Experiment Runs")
            st.dataframe(pd.DataFrame(results_info["runs"]), use_container_width=True)

    # 9. Resilience Analytics
    with tabs[8]:
        st.subheader("Network Resilience KPIs")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Availability", f"{analytics_payload['availability_pct']:.2f}%")
        k2.metric(
            "MTTR",
            f"{analytics_payload['mttr_ms']:.3f} ms"
            if analytics_payload["mttr_ms"] is not None
            else "N/A",
        )
        k3.metric(
            "MTBF (steps)",
            f"{analytics_payload['mtbf_steps']:.2f}"
            if analytics_payload["mtbf_steps"] is not None
            else "N/A",
        )
        k4.metric(
            "Recovery Success Rate",
            f"{analytics_payload['recovery_success_rate_pct']:.1f}%"
            if analytics_payload["recovery_success_rate_pct"] is not None
            else "N/A",
        )
        k5, k6, k7, k8 = st.columns(4)
        k5.metric("Mean Latency", f"{analytics_payload['mean_latency_ms']:.2f} ms")
        k6.metric("P95 Latency", f"{analytics_payload['p95_latency_ms']:.2f} ms")
        k7.metric("Packet Loss", f"{analytics_payload['packet_loss_pct']:.3f}%")
        k8.metric("Routing Efficiency", f"{analytics_payload['routing_efficiency_pct']:.2f}%")
        st.caption(analytics_payload["mtbf_note"])

        history = monitoring_payload.get("history", [])
        if history:
            st.plotly_chart(build_health_history_figure(history), use_container_width=True)
            hist_df = pd.DataFrame(history)
            if not hist_df.empty:
                fig_util = px.bar(
                    hist_df,
                    x="step",
                    y="max_link_utilization_pct",
                    title="Peak Link Utilization per Step (%)",
                )
                st.plotly_chart(fig_util, use_container_width=True)


if __name__ == "__main__":
    main()
