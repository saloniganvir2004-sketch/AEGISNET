"""Smoke tests for dashboard chart builders and module imports."""

from dashboard.charts import build_health_history_figure, build_topology_figure

from aegisnet.topology import build_mesh_core_topology


def test_dashboard_charts_render_traces() -> None:
    topo = build_mesh_core_topology()
    fig = build_topology_figure(
        topo.to_dict(), highlight_path=["ep1", "sw1", "r1", "r2", "sw2", "ep2"]
    )
    assert len(fig.data) >= 3

    hist_fig = build_health_history_figure(
        [
            {"step": 0, "availability_pct": 100.0, "mean_latency_ms": 8.0, "packet_loss_pct": 0.0},
            {"step": 1, "availability_pct": 85.0, "mean_latency_ms": 14.0, "packet_loss_pct": 5.0},
        ]
    )
    assert len(hist_fig.data) == 3
