from app.core.versioning import API_VERSION
from tests.conftest import auth_headers


def test_api_version_header_and_openapi(client, seed):
    response = client.get("/health/live")
    assert response.headers["X-API-Version"] == API_VERSION

    openapi = client.get("/openapi.json").json()
    assert openapi["info"]["version"] == API_VERSION


def test_feature_flags_endpoint_is_available(client, seed):
    flags = client.get(
        "/api/v1/config/flags", headers=auth_headers(client)
    )
    assert flags.status_code == 200, flags.text
    body = flags.json()
    assert set(body) == {
        "biometric_enabled",
        "attendance_evidence_enabled",
        "preview_pages_enabled",
        "image_compression_enabled",
    }


def test_only_super_admin_can_change_flags(client, seed, employee):
    response = client.patch(
        "/api/v1/config/flags/biometric_enabled",
        json={"value": True},
        headers=employee["headers"],
    )
    assert response.status_code == 403
