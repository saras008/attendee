def test_request_id_and_metrics_are_exposed(client, seed):
    response = client.get("/health/live", headers={"X-Request-ID": "test-request-id-123"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "test-request-id-123"

    metrics = client.get("/health/metrics")
    assert metrics.status_code == 200
    payload = metrics.json()
    assert payload["requests_total"] >= 2
    assert payload["by_status"].get("200", 0) >= 2
    assert payload["latency_ms"]["count"] >= 2
