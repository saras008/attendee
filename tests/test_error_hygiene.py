from tests.conftest import auth_headers


def test_validation_error_has_stable_code(client, seed):
    response = client.post("/api/v1/auth/login", json={"email": "not-an-email"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["detail"] == "Validation error"


def test_domain_error_has_stable_code(client, seed):
    headers = auth_headers(client)
    response = client.get(
        "/api/v1/employees/00000000-0000-0000-0000-000000000000",
        headers=headers,
    )
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_logs_do_not_include_access_token(client, seed, capsys):
    headers = auth_headers(client)
    capsys.readouterr()
    client.get("/api/v1/auth/permissions", headers=headers)
    captured = capsys.readouterr()
    token = headers["Authorization"].split(" ", 1)[1]
    assert token not in captured.out
    assert token not in captured.err
