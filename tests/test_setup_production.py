import shutil
from types import SimpleNamespace

import pytest

from scripts import setup_production as setup


@pytest.fixture
def inputs(tmp_path):
    (tmp_path / "docker").mkdir()
    shutil.copy(setup.ROOT / "docker/production.env.example", tmp_path / "docker")
    return SimpleNamespace(
        mode="new-primary",
        domain="app.synthetic.internal",
        primary_ip="10.1.0.2",
        replica_ip="10.1.0.3",
        admin_email="admin@synthetic.internal",
        acme_email="ops@synthetic.internal",
        alert_receiver="https://alerts.synthetic.internal/notify",
        cutover_public_key=setup.key(),
    )


def test_hosts(inputs, tmp_path, capsys):
    config = tmp_path / "private"
    setup.prepare(inputs, tmp_path, config)
    env = setup.read_env(config / "production.env")
    setup.prod.credentials(env)
    backup = tmp_path / "storage/database-backup"
    receipts = setup.read_env(backup / ".env.receipts")
    assert env["ATTENDANCE_BACKUP_PASSWORD"] in receipts["RECEIPT_STANDBY_DSN"]
    assert setup.read_env(backup / ".env")["DATABASE_BACKUP_KEY"] != inputs.cutover_public_key
    assert env["POSTGRES_PASSWORD"] not in capsys.readouterr().out
    with pytest.raises(SystemExit):
        setup.prepare(inputs, tmp_path, config)
    assert setup.read_env(config / "production.env") == env
    inputs.mode = "new-replica"
    other = tmp_path / "other"
    setup.prepare(inputs, tmp_path, other)
    replica = setup.read_env(other / "replica.env")
    assert replica.pop("REPLICA_SECRET_DIR") == str(other / "replica")
    assert replica == {
        k: env[k] for k in ("APP_ENV", "PRIMARY_BIND_IP", "REPLICA_BIND_IP", "RECEIPT_STANDBY")
    }


def test_existing_backup(inputs, tmp_path):
    path = tmp_path / "storage/database-backup/.env"
    path.parent.mkdir(parents=True)
    path.write_text("preserve")
    with pytest.raises(SystemExit):
        setup.prepare(inputs, tmp_path, tmp_path / "private")
    assert path.read_text() == "preserve"
    assert not (tmp_path / "private/production.env").exists()


def test_invalid_input(inputs, tmp_path):
    inputs.admin_email = "ops@synthetic.internal\nAPP_ENV=dev"
    with pytest.raises(SystemExit):
        setup.prepare(inputs, tmp_path, tmp_path / "private")
    assert not (tmp_path / "private").exists()
