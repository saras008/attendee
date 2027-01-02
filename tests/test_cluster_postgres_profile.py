"""Exercise real PostgreSQL startup argument selection without opening a database."""

import os
import subprocess
from pathlib import Path

import pytest

ENTRYPOINT = Path(__file__).resolve().parents[1] / "docker" / "receipt.sh"


def _launch(tmp_path, profile, role, cluster=True):
    # Keep all credential paths in the test directory. Stub only ownership and
    # process boundaries. A replica with a signal never executes pg_basebackup.
    root = tmp_path / "data"
    data = root if role == "primary" else root / "replica"
    data.mkdir(parents=True)
    if role == "replica":
        (data / "standby.signal").touch()
        (data / "PG_VERSION").write_text("16")
    if role == "promoted":
        (root / ".promoted").touch()
    run = tmp_path / "run"
    inputs = run / "input"
    inputs.mkdir(parents=True)
    (inputs / "replica.pass").write_text("x" * 32)
    script = ENTRYPOINT.read_text().replace("/run/receipt", str(run))
    script = script.replace("/run/input", str(inputs)).replace("/run/postgresql", str(run))
    for binary in ("install", "chown", "docker-entrypoint.sh", "gosu"):
        target = tmp_path / binary
        target.write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$@\"\n"
            if binary in {"docker-entrypoint.sh", "gosu"}
            else "#!/bin/sh\nexit 0\n"
        )
        target.chmod(0o700)
    env = {
        "PATH": f"{tmp_path}:{os.defpath}",
        "PGDATA": str(data),
        "PRIMARY_BIND_IP": "10.0.1.2",
        "REPLICA_BIND_IP": "10.0.1.3",
        "RECEIPT_STANDBY": "test_replica",
        "ATTENDANCE_DB_CIDR": "172.29.145.0/24",
    }
    if cluster:
        env["CLUSTER_DB"] = "1"
    if profile is not None:
        env["CLUSTER_CAPACITY_PROFILE"] = profile
    command = "replica" if role == "replica" else "primary"
    return subprocess.run(
        ["/bin/sh", "-s", "--", command],
        input=script,
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        timeout=5,
        check=False,
    )


@pytest.mark.parametrize("role", ["primary", "replica", "promoted"])
def test_capacity_profile_survives_promotion(tmp_path, role):
    run = _launch(tmp_path, "32cpu128gb", role)
    assert run.returncode == 0, run.stderr
    args = run.stdout.splitlines()
    assert args.count("max_connections=160") == 1
    assert {
        "shared_buffers=16GB",
        "work_mem=4MB",
        "hash_mem_multiplier=1.5",
        "effective_cache_size=28GB",
        "effective_io_concurrency=128",
        "autovacuum_work_mem=128MB",
        "max_parallel_workers_per_gather=1",
        "max_parallel_workers=4",
        "ssl=on",
        "ssl_min_protocol_version=TLSv1.2",
        "password_encryption=scram-sha-256",
    } <= set(args)
    assert {"fsync=off", "full_page_writes=off", "synchronous_commit=off"}.isdisjoint(args)
    if role == "replica":
        assert "hot_standby=on" in args
        assert "primary_slot_name=test_replica" in args
        assert any("sslmode=verify-full" in item for item in args)
    else:
        assert "wal_level=replica" in args
        assert "max_slot_wal_keep_size=4GB" in args


@pytest.mark.parametrize(
    ("profile", "cluster"), [(None, True), ("standard", True), ("32cpu128gb", False)]
)
def test_standard_and_non_cluster_unchanged(tmp_path, profile, cluster):
    run = _launch(tmp_path, profile, "primary", cluster)
    assert run.returncode == 0, run.stderr
    assert "max_connections=" not in run.stdout
    assert "shared_buffers=" not in run.stdout


@pytest.mark.parametrize("profile", ["", "32CPu128gB", "standard -c ssl=off"])
def test_unknown_profile_rejected(tmp_path, profile):
    run = _launch(tmp_path, profile, "primary")
    assert run.returncode != 0
    assert "unknown cluster capacity profile" in run.stderr
    assert not run.stdout
