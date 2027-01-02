"""Only synthetic data and docker compose config, never starts services."""

import base64
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from generate import HERE, generate, read, save
from randomize import generate as replace_secrets

repo = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    cfg = read(HERE / "setup.env.example")
    cfg.update(
        APP_URL="https://app.synthetic.internal",
        ACME_EMAIL="ops@synthetic.internal",
        BOOTSTRAP_ADMIN_EMAIL="admin@synthetic.internal",
        ALERT_RECEIVER="https://alert.synthetic.internal/events",
        CUTOVER_PUBLIC_KEY=base64.b64encode(bytes(range(32))).decode(),
        APPROVED_REVISION="a" * 40,
    )
    save(root / "config", cfg)
    generate(root / "config", root / "out")
    try:
        generate(root / "config", root / "out")
    except FileExistsError:
        pass
    else:
        raise AssertionError("existing secrets overwritten")
    p, r = root / "out/primary", root / "out/replica"
    assert (
        read(p / "production.env")["ATTENDANCE_REPLICA_PASSWORD"]
        == (r / "replica/replica.pass").read_text().strip()
    )
    assert not (r / "production.env").exists()
    for file in (root / "out").rglob("*"):
        assert not file.stat().st_mode & 0o077
    (root / "scripts").mkdir()
    for pattern in [
        "scripts/check_receipt_stack.py",
        "scripts/production_compose.py",
        "docker-compose*.yml",
    ]:
        for path in repo.glob(pattern):
            shutil.copy(path, root / path.relative_to(repo))
    shutil.copytree(p / "database-backup", root / "storage/database-backup")
    for folder, name in [(p, "production.env"), (r, "replica.env")]:
        path = folder / name
        path.write_text(path.read_text().replace("/etc/smart-attendance", str(folder)))
    prod = p / "production.env"
    receipt = root / "storage/database-backup/.env.receipts"
    updated, dsn = replace_secrets(prod.read_bytes(), receipt.read_bytes())
    prod.write_bytes(updated)
    receipt.write_bytes(dsn)
    (r / "replica/replica.pass").write_text(read(prod)["ATTENDANCE_REPLICA_PASSWORD"] + "\n")
    for cmd in [
        [
            sys.executable,
            "scripts/production_compose.py",
            "check",
            "--env-file",
            p / "production.env",
        ],
        [
            sys.executable,
            "scripts/check_receipt_stack.py",
            "replica",
            "--env-file",
            r / "replica.env",
        ],
        [
            "docker",
            "compose",
            "--env-file",
            r / "replica.env",
            "-f",
            "docker-compose.replica.yml",
            "config",
            "-q",
        ],
    ]:
        subprocess.run(cmd, check=True, cwd=root)
