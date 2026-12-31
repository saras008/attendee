"""Create a standalone synthetic staging credential file. Never overwrite an existing file."""
import os
from pathlib import Path
import secrets
import sys


def generate(path: Path):
    keys = ("DB_PASSWORD", "REDIS_PASSWORD", "BFF_KEY", "SECRET_KEY", "ADMIN_PASSWORD")
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as out:
        for name in keys:
            out.write(f"STAGE_{name}={secrets.token_hex(32)}\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
