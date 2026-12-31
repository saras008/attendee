"""Synthetic configuration only. No live application or Redis connection."""

import base64
import secrets
import ssl
from types import SimpleNamespace

import pytest
from redis.asyncio.connection import SSLConnection

from app.core import rate_limit
from app.core.production import credentials


def fixture_settings(node="primary"):
    ca = ssl.create_default_context().get_ca_certs(binary_form=True)[0]
    db = secrets.token_hex(24)
    return SimpleNamespace(
        cluster_node=node,
        app_process="api",
        database_url=f"postgresql+asyncpg://attendance_api:{db}@10.1.2.3:5432/attendance",
        db_tls_ca_b64=base64.b64encode(ssl.DER_cert_to_PEM_cert(ca).encode()).decode(),
        redis_url=f"rediss://:{secrets.token_hex(24)}@redis:6379/0",
        _is_placeholder=lambda _: False,
    )


@pytest.mark.parametrize(("node", "host"), [("primary", "redis"), ("secondary", "10.1.2.3")])
def test_verified_tls_pool(node, host, monkeypatch):
    config = fixture_settings(node)
    config.redis_url = config.redis_url.replace("@redis:", f"@{host}:")
    credentials(config)
    monkeypatch.setattr(rate_limit, "_POOL", None)
    monkeypatch.setattr(rate_limit, "get_settings", lambda: config)
    pool = rate_limit.get_rate_limit_pool()
    assert pool.connection_class is SSLConnection
    args = pool.connection_kwargs
    assert args["host"] == host
    assert args["ssl_check_hostname"] and args["ssl_cert_reqs"] == "required"
    assert args["ssl_ca_data"].encode() == base64.b64decode(config.db_tls_ca_b64)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("rediss:", "redis:"),
        ("@redis:", "@localhost:"),
        ("/0", "/1"),
        ("/0", "/0?ssl_cert_reqs=none"),
    ],
)
def test_cluster_rejects_cache_overrides(key, value):
    config = fixture_settings()
    config.redis_url = config.redis_url.replace(key, value)
    with pytest.raises(ValueError, match="REDIS_URL"):
        credentials(config)


def test_cluster_rejects_invalid_ca_and_secondary_local_cache():
    config = fixture_settings("secondary")
    with pytest.raises(ValueError, match="REDIS_URL"):
        credentials(config)
    config.redis_url = config.redis_url.replace("@redis:", "@10.1.2.3:")
    config.db_tls_ca_b64 = "invalid"
    with pytest.raises(ValueError, match="DB_TLS_CA_B64"):
        credentials(config)
