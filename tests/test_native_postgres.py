"""Offline synthetic metadata only. No Docker, network or application database."""

import json

import pytest

from scripts import check_native_postgres as preflight

CID = "a" * 64
IMAGE = "sha256:" + "b" * 64


@pytest.fixture
def state(monkeypatch):
    metadata = {
        "info": "aarch64",
        "ps": CID,
        "inspect": IMAGE + " healthy",
        "image": "arm64",
        "exec": "PostgreSQL 16.11 (Debian) on aarch64-unknown-linux-gnu|160011|3.4.3|f|on|123|t",
    }

    def synthetic(*cmd):
        if cmd[0] == "exec":
            assert CID in cmd and "postgres" in cmd
            assert any("default_transaction_read_only=on" in arg for arg in cmd)
            assert "pg_is_in_recovery()" in cmd[-1] and "s.ssl" in cmd[-1]
        if cmd[0] == "ps":
            assert "label=com.docker.compose.service=postgres" in cmd
            assert "label=com.docker.compose.project=attendance-staging" in cmd
        if cmd[0] == "image":
            assert cmd[-1] == IMAGE
        return metadata[cmd[0]]

    monkeypatch.setattr(preflight.platform, "system", lambda: "Linux")
    monkeypatch.setattr(preflight.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(preflight, "docker", synthetic)
    return metadata


def test_reports(state):
    a = preflight.inspect("primary", "attendance-staging")
    state["exec"] = state["exec"].replace("|f|", "|t|")
    b = preflight.inspect("secondary", "attendance-staging")
    preflight.compare(a, b)
    assert a["architecture"] == "arm64" and len(a["cluster"]) == 64
    assert "aarch64-unknown" not in json.dumps(a)
    for key, changed in (
        ("role", "primary"),
        ("architecture", "amd64"),
        ("postgres", "160012"),
        ("postgis", "3.5.2"),
        ("cluster", "c" * 64),
        ("streaming", False),
    ):
        with pytest.raises(ValueError):
            preflight.compare(a, {**b, key: changed})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("info", "x86_64"),
        ("ps", ""),
        ("ps", CID + "\n" + CID),
        ("inspect", IMAGE + " unhealthy"),
        ("image", "amd64"),
        ("exec", "PostgreSQL 16.1 on x86_64-linux-gnu|160001|3.4.3|f|on|123|t"),
        ("exec", "PostgreSQL 16.1 on aarch64-linux-gnu|160001||f|on|123|t"),
        ("exec", "PostgreSQL 16.1 on aarch64-linux-gnu|160001|3.4.3|t|on|123|t"),
        ("exec", "PostgreSQL 16.1 on aarch64-linux-gnu|160001|3.4.3|f|off|123|t"),
        ("exec", "PostgreSQL 16.1 on aarch64-linux-gnu|160001|3.4.3|f|on|123|f"),
    ],
)
def test_reject_wrong_topology(state, field, value):
    state[field] = value
    with pytest.raises(ValueError):
        preflight.inspect("primary", "attendance-staging")


def test_native_x86(state, monkeypatch):
    monkeypatch.setattr(preflight.platform, "machine", lambda: "x86_64")
    state.update(info="x86_64", image="amd64", exec=state["exec"].replace("aarch64", "x86_64"))
    assert preflight.inspect("primary", "attendance-staging")["architecture"] == "amd64"
