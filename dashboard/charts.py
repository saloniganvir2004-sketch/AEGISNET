"""Plotly visualization helpers for the AEGISNET Streamlit dashboard."""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go


def build_topology_figure(
    topology_dict: dict[str, Any],
    highlight_path: list[str] | None = None,
) -> go.Figure:
    """Render an interactive Plotly network topology graph colored by state & utilization."""
    nodes = {n["id"]: n for n in topology_dict.get("nodes", [])}
    links = topology_dict.get("links", [])
    highlight_edges: set[tuple[str, str]] = set()
    if highlight_path and len(highlight_path) >= 2:
        for i in range(len(highlight_path) - 1):
            u, v = highlight_path[i], highlight_path[i + 1]
            highlight_edges.add((u, v))
            highlight_edges.add((v, u))

    fig = go.Figure()

    # Draw links grouped cleanly with hover annotations at midpoints
    mid_x: list[float] = []
    mid_y: list[float] = []
    mid_text: list[str] = []

    for link in links:
        src = nodes.get(link["source"])
        dst = nodes.get(link["target"])
        if not src or not dst:
            continue
        state = link.get("state", "up")
        util = float(link.get("utilization_pct", 0.0))
        is_highlighted = (link["source"], link["target"]) in highlight_edges

        if state == "down":
            color = "#dc2626"
            dash = "dot"
            width = 2.5
        elif is_highlighted:
            color = "#2563eb"
            dash = "solid"
            width = 4.5
        elif state == "degraded" or util >= 85.0:
            color = "#f59e0b"
            dash = "solid"
            width = 3.2
        elif util >= 55.0:
            color = "#0ea5e9"
            dash = "solid"
            width = 2.5
        else:
            color = "#16a34a"
            dash = "solid"
            width = 2.0

        fig.add_trace(
            go.Scatter(
                x=[src["x"], dst["x"]],
                y=[src["y"], dst["y"]],
                mode="lines",
                line={"color": color, "width": width, "dash": dash},
                hoverinfo="skip",
                showlegend=False,
            )
        )
        mid_x.append((src["x"] + dst["x"]) / 2.0)
        mid_y.append((src["y"] + dst["y"]) / 2.0)
        eff_lat = link.get("effective_latency_ms")
        lat_str = f"{eff_lat:.2f} ms" if eff_lat is not None else "DOWN"
        mid_text.append(
            f"<b>{link['id']}</b> ({link['source']} ↔ {link['target']})<br>"
            f"State: {state.upper()}<br>"
            f"Load: {link.get('traffic_mbps', 0):.1f} / {link['bandwidth_mbps']:.0f} Mbps ({util:.1f}%)<br>"
            f"Latency: {lat_str} | Loss: {link.get('packet_loss_pct', 0):.2f}%"
        )

    if mid_x:
        fig.add_trace(
            go.Scatter(
                x=mid_x,
                y=mid_y,
                mode="markers",
                marker={"size": 8, "color": "rgba(100,116,139,0.25)"},
                hoverinfo="text",
                hovertext=mid_text,
                showlegend=False,
            )
        )

    role_symbols = {
        "router": "diamond",
        "switch": "square",
        "endpoint": "circle",
        "controller": "star",
    }
    state_colors = {
        "up": "#0f766e",
        "degraded": "#d97706",
        "down": "#dc2626",
    }

    node_list = list(nodes.values())
    fig.add_trace(
        go.Scatter(
            x=[n["x"] for n in node_list],
            y=[n["y"] for n in node_list],
            mode="markers+text",
            text=[n["id"] for n in node_list],
            textposition="top center",
            marker={
                "size": 18,
                "symbol": [
                    role_symbols.get(n.get("node_type", "router"), "circle") for n in node_list
                ],
                "color": [state_colors.get(n.get("state", "up"), "#0f766e") for n in node_list],
                "line": {"width": 2, "color": "#0f172a"},
            },
            hoverinfo="text",
            hovertext=[
                f"<b>{n['name']} ({n['id']})</b><br>"
                f"Role: {n['node_type']}<br>"
                f"IP: {n['ip_address']}<br>"
                f"Zone: {n.get('zone', '-')}<br>"
                f"State: {n['state'].upper()}"
                for n in node_list
            ],
            showlegend=False,
        )
    )

    fig.update_layout(
        margin={"l": 20, "r": 20, "t": 30, "b": 20},
        height=460,
        xaxis={"showgrid": False, "zeroline": False, "showticklabels": False},
        yaxis={"showgrid": False, "zeroline": False, "showticklabels": False},
        plot_bgcolor="#f8fafc",
        paper_bgcolor="#ffffff",
        title="Topology Graph (Green=Normal, Amber=Congested/Degraded, Red=Down, Blue=Selected Path)",
    )
    return fig


def build_health_history_figure(history: list[dict[str, Any]]) -> go.Figure:
    """Plot availability, mean latency, and packet loss across recorded telemetry steps."""
    steps = [h.get("step", idx) for idx, h in enumerate(history)]
    avail = [h.get("availability_pct", 0.0) for h in history]
    lat = [h.get("mean_latency_ms", 0.0) for h in history]
    loss = [h.get("packet_loss_pct", 0.0) for h in history]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=steps,
            y=avail,
            mode="lines+markers",
            name="Availability (%)",
            line={"color": "#16a34a"},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=steps,
            y=lat,
            mode="lines+markers",
            name="Mean Latency (ms)",
            line={"color": "#2563eb"},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=steps, y=loss, mode="lines+markers", name="Packet Loss (%)", line={"color": "#dc2626"}
        )
    )
    fig.update_layout(
        title="Observed Telemetry History",
        xaxis_title="Simulation Step",
        yaxis_title="Metric Value",
        height=340,
        margin={"l": 20, "r": 20, "t": 40, "b": 20},
        legend={"orientation": "h", "y": 1.12},
    )
    return fig
