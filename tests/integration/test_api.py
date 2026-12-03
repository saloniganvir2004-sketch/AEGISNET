"""Integration tests for the AEGISNET FastAPI application."""

from pathlib import Path

from fastapi.testclient import TestClient

from aegisnet.api import create_app


def test_full_api_workflow(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'test_api.db'}"
    app = create_app(database_url=db_url)
    client = TestClient(app)

    # Health and Prometheus metrics
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "aegisnet_availability_pct" in metrics_resp.text

    # Topology query & dynamic node/link lifecycle
    topo_resp = client.get("/api/v1/topology")
    assert topo_resp.status_code == 200
    assert topo_resp.json()["topology"]["summary"]["connected"] is True

    add_node = client.post(
        "/api/v1/topology/nodes",
        json={
            "id": "ep_test",
            "name": "Test-Endpoint",
            "node_type": "endpoint",
            "ip_address": "10.99.1.1/24",
        },
    )
    assert add_node.status_code == 201
    add_link = client.post(
        "/api/v1/topology/links",
        json={
            "id": "l_test",
            "source": "ep_test",
            "target": "sw1",
            "bandwidth_mbps": 1000.0,
            "base_latency_ms": 1.5,
        },
    )
    assert add_link.status_code == 201
    assert client.delete("/api/v1/topology/nodes/ep_test").status_code == 200

    # Routing comparison & FIB
    cmp_resp = client.post(
        "/api/v1/routing/compare",
        json={"source": "ep1", "target": "ep2", "metric": "congestion_aware"},
    )
    assert cmp_resp.status_code == 200
    assert "congestion_aware" in cmp_resp.json()["results"]
    assert client.get("/api/v1/routing/fib/r1").status_code == 200

    # Fault injection + autonomous recovery
    fail_resp = client.post("/api/v1/failures/link", json={"link_id": "l_r1_r2"})
    assert fail_resp.status_code == 200
    assert fail_resp.json()["event"]["active"] is True

    rec_resp = client.post("/api/v1/recovery/run", json={"metric": "congestion_aware"})
    assert rec_resp.status_code == 200
    assert rec_resp.json()["recovery_event"]["status"] in {"success", "no_action_needed"}

    # Digital twin simulation
    twin_resp = client.post(
        "/api/v1/digital-twin/simulate",
        json={"faults": [{"failure_type": "node_down", "target_id": "r3"}]},
    )
    assert twin_resp.status_code == 200
    assert len(twin_resp.json()["strategy_results"]) == 4

    # Fault detector training & status
    train_resp = client.post(
        "/api/v1/fault-detection/train",
        json={"preset_name": "mesh_core", "n_normal": 50, "n_faulty": 30},
    )
    assert train_resp.status_code == 200
    status_resp = client.get("/api/v1/fault-detection/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["is_fitted"] is True

    # Analytics summary
    analytics_resp = client.get("/api/v1/analytics/summary")
    assert analytics_resp.status_code == 200
    assert analytics_resp.json()["total_failures"] >= 1
