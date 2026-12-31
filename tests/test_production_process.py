"""Offline production profile checks. No startup workers or database calls."""

import base64
import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def service(role="api"):
    db = secrets.token_hex(24)
    cache = secrets.token_hex(24)
    values = {
        "app_env": "production",
        "app_process": role,
        "database_url": f"postgresql+asyncpg://attendance_{role}:{db}@postgres:5432/attendance",
    }
    if role != "migration":
        values["storage_secret_key"] = base64.b64encode(os.urandom(32)).decode()
    if role in {"api", "monitor"}:
        values["redis_url"] = f"redis://:{cache}@redis:6379/0"
    if role == "api":
        values.update(
            secret_key=secrets.token_hex(32),
            web_mfa_enabled=True,
            web_mfa_origin="https://attendance.test",
            cors_origins="https://attendance.test",
            device_web_bff_key=secrets.token_hex(32),
            receipt_standby="physical_slot",
            device_binding_required=True,
            device_binding_enforce_on_refresh=True,
        )
    if role == "migration":
        values.update(
            bootstrap_admin_email="first@attendance.test",
            bootstrap_admin_password=secrets.token_hex(32),
        )
    return values


@pytest.fixture(autouse=True)
def ignore_ambient_configuration(monkeypatch):
    for k in os.environ.copy():
        if k.lower() in Settings.model_fields:
            monkeypatch.delenv(k)


@pytest.mark.parametrize("role", ["api", "worker", "migration", "monitor"])
def test_service_secret_separation(role):
    values = service(role)
    settings = Settings(_env_file=None, **values)
    assert bool(settings.secret_key) == (role == "api")
    assert bool(settings.bootstrap_admin_password) == (role == "migration")
    for field in (
        "secret_key",
        "bootstrap_admin_password",
        "database_url",
        "storage_secret_key",
        "device_web_bff_key",
        "redis_url",
    ):
        if values.get(field):
            assert values[field] not in repr(settings)
    values["database_url"] = values["database_url"].replace(f"attendance_{role}:", "attendance:")
    with pytest.raises(ValidationError, match="DATABASE_URL") as exc:
        Settings(_env_file=None, **values)
    assert values["database_url"] not in str(exc.value)


@pytest.mark.parametrize(
    "role, field, value",
    [
        ("worker", "secret_key", "a" * 40),
        ("monitor", "device_web_bff_key", "b" * 40),
        ("monitor", "redis_url", ""),
        ("worker", "storage_secret_key", ""),
        ("api", "storage_secret_key", "broken"),
        ("api", "device_web_bff_key", " " * 32),
        ("migration", "bootstrap_admin_email", "admin@example.com"),
        ("migration", "bootstrap_admin_password", "REPLACE_WITH_STRONG_BOOTSTRAP_PASSWORD"),
        ("api", "bootstrap_admin_password", "a" * 32),
        ("api", "secret_key", "REPLACE_WITH_RANDOM_SECRET_AT_LEAST_32_BYTES"),
        ("api", "web_mfa_enabled", False),
        ("api", "device_web_bff_key", None),
        ("api", "device_web_bff_key", "REPLACE_WITH_RANDOM_PRIVATE_BFF_CREDENTIAL"),
        ("api", "web_mfa_origin", "http://attendance.test"),
        ("api", "web_mfa_extra_origin", "https://user@attendance.test"),
        ("api", "web_mfa_origin", "https://example.com"),
        ("api", "web_mfa_origin", "https://attendance.test:0"),
        ("api", "cors_origins", "https://attendance.test,https://other.test"),
        ("api", "cors_origins", ""),
        ("api", "receipt_standby", ""),
        ("api", "receipt_standby", "wrong replica"),
        ("api", "rate_limit_enabled", False),
        ("api", "login_rate_limit_max", 0),
        ("api", "device_binding_required", False),
        ("api", "device_binding_enforce_on_refresh", False),
        ("api", "redis_url", "redis://redis:6379/0"),
        ("api", "access_token_expire_minutes", 0),
        ("api", "app_env", "development"),
    ],
)
def test_reject_insecure_service(role, field, value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**service(role), field: value})


def test_reject_role_override_and_shared_secret():
    values = service()
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(
            _env_file=None, **dict(values, database_url=values["database_url"] + "?user=attendance")
        )
    with pytest.raises(ValidationError, match="independent"):
        Settings(_env_file=None, **dict(values, device_web_bff_key=values["secret_key"]))


def test_production_api_boundaries(tmp_path):
    # An isolated process cannot read a developer .env. Do not enter ASGI lifespan.
    env = {k.upper(): str(v) for k, v in service().items()}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    script = """
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
for path in ("/docs", "/redoc", "/openapi.json"):
    assert client.get(path).status_code == 404
path = "/api/v1/auth/login"
for origin, expected in [("https://attendance.test", 200), ("https://other.test", 400)]:
    result = client.options(path, headers={"Origin":origin, "Access-Control-Request-Method":"POST"})
    assert result.status_code == expected
    assert result.headers.get("access-control-allow-origin") == (origin if expected == 200 else None)
response = client.post(path, json={})
assert response.status_code == 422
assert response.headers["cache-control"] == "private, no-store"
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", script],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode()[-800:]


def test_dashboard_staging_cannot_open_the_production_database():
    values = service()
    values.update(
        app_process="dashboard_staging",
        web_mfa_origin="https://staging.attendance.test",
        cors_origins="https://staging.attendance.test",
        bootstrap_admin_email="admin@staging.attendance.test",
        bootstrap_admin_password=secrets.token_hex(32),
        receipt_standby="stage_receipts",
        redis_url=values["redis_url"].replace("@redis:", "@stage-cache:"),
    )
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(_env_file=None, **values)
    values["database_url"] = (
        f"postgresql+asyncpg://stage:{secrets.token_hex(32)}@stage-db/attendance_staging"
    )
    assert Settings(_env_file=None, **values).app_process == "dashboard_staging"


@pytest.mark.parametrize("role", ["worker", "migration", "monitor", "missing"])
def test_only_api_process_can_serve_requests(role, tmp_path):
    values = service("api" if role == "missing" else role)
    if role == "missing":
        values.pop("app_process")
        values["bootstrap_admin_password"] = secrets.token_hex(32)
    env = {k.upper(): str(v) for k, v in values.items()}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    result = subprocess.run(
        [sys.executable, "-B", "-c", "import app.main"],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert result.returncode != 0
    assert (
        b"requires APP_PROCESS" if role == "missing" else b"non-API database identity"
    ) in result.stderr
    for name in ("SECRET_KEY", "BOOTSTRAP_ADMIN_PASSWORD", "DATABASE_URL", "REDIS_URL"):
        if name in env:
            assert env[name].encode() not in result.stderr


def test_cluster_requires_shared_storage_and_full_revision():
    values = dict(service("worker"), cluster_node="primary")
    with pytest.raises(ValidationError, match="shared S3"):
        Settings(_env_file=None, **values)
    values.update(
        attendance_evidence_storage_backend="s3",
        attendance_evidence_s3_region="auto",
        attendance_evidence_s3_bucket="attendance-test",
        attendance_evidence_s3_access_key_id=secrets.token_hex(20),
        attendance_evidence_s3_secret_access_key=secrets.token_hex(32),
        attendance_evidence_s3_endpoint_url="https://storage.attendance.test",
    )
    assert Settings(_env_file=None, **values).attendance_evidence_storage_backend == "s3"
    values.update(service())
    import ssl

    root = ssl.create_default_context().get_ca_certs(binary_form=True)[0]
    values.update(
        db_tls_ca_b64=base64.b64encode(ssl.DER_cert_to_PEM_cert(root).encode()).decode(),
        redis_url=values["redis_url"].replace("redis://", "rediss://"),
    )
    with pytest.raises(ValidationError, match="CLUSTER_RELEASE"):
        Settings(_env_file=None, **values)
    values.update(cluster_release="d" * 40)
    assert Settings(_env_file=None, **values).cluster_node == "primary"
    values.update(cluster_node="secondary",
                  database_url=values["database_url"].replace("@postgres:", "@10.1.2.3:"),
                  redis_url=values["redis_url"].replace("@redis:", "@10.1.2.3:"))
    assert Settings(_env_file=None, **values).cluster_node == "secondary"
