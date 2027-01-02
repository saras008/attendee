"""Exercise both data planes on an isolated Docker network. No host ports or live env."""

import argparse
import base64
import json
import os
import platform
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args, cwd=None, data=None):
    result = subprocess.run(
        args,
        cwd=cwd,
        input=data,
        text=True,
        capture_output=True,
        env={k: os.environ[k] for k in ("HOME", "PATH")},
        timeout=200,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"Failed {args[0]} {args[1]} {args[-1] if args[-1] in ('health', 'healthy', 'checkpoint', 'promote', 'start') else ''} ({result.returncode})"
        )
    return result.stdout.strip()


def cleanup_volumes(project):
    # Compose can leave the original volumes after the rebuild changes mounts.
    owned = run(
        "docker", "volume", "ls", "-q", "--filter", "label=com.docker.compose.project=" + project
    ).splitlines()
    for key in ("apg", "acache", "bpg", "bcache", "freshpg", "freshcache"):
        name = project + "_" + key
        if name in owned:
            run("docker", "volume", "rm", name)


def wait(probe):
    for _ in range(90):
        try:
            if probe():
                return
        except RuntimeError:
            pass
        time.sleep(1)
    raise RuntimeError("Timeout waiting for synthetic replica or writer")


def main(folder, *, native=False):
    project = "failover" + secrets.token_hex(8)
    subnet = f"10.{secrets.randbelow(240) + 10}.{secrets.randbelow(240)}"
    a, b = subnet + ".2", subnet + ".3"
    for file in ROOT.glob("docker-compose.cluster*.yml"):
        shutil.copy(file, folder)
    (folder / "docker").mkdir()
    for name in (
        "cluster-db.sh",
        "receipt.sh",
        "cluster-redis.sh",
        "cluster-db.Dockerfile",
        "cluster-db.Dockerfile.dockerignore",
    ):
        shutil.copy(ROOT / "docker" / name, folder / "docker")

    def cert(ip):
        run(
            "openssl",
            "req",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-x509",
            "-days",
            "1",
            "-subj",
            f"/CN=fixture-{ip}",
            "-addext",
            f"subjectAltName=IP:{ip},DNS:redis,DNS:postgres",
            "-keyout",
            folder / (ip + ".key"),
            "-out",
            folder / (ip + ".crt"),
        )
        return [(folder / (ip + suffix)).read_bytes() for suffix in (".crt", ".key")]

    certs = {ip: cert(ip) for ip in (a, b)}

    def b64(value):
        return base64.b64encode(value).decode()

    values = {}
    for role in ("primary", "secondary"):
        for line in (ROOT / f"docker/cluster-{role}.env.example").read_text().splitlines():
            if "=" in line:
                key, val = line.split("=", 1)
                values.setdefault(key, val or secrets.token_hex(24))
    values.update(DB_TLS_CA_B64=b64(certs[a][0] + certs[b][0]), COMPOSE_PROJECT_NAME=project)
    database = "/var/lib/postgresql/data"

    def services(role, ip, peer, promoted=False):
        primary = role == "primary"
        files = "docker-compose.cluster.yml:docker-compose.cluster-" + role + ".yml"
        if promoted:
            files += ":docker-compose.cluster-promoted.yml"
        values.update(
            CLUSTER_NODE=role,
            COMPOSE_FILE=files,
            PRIMARY_BIND_IP=ip if primary else peer,
            REPLICA_BIND_IP=peer if primary else ip,
            DB_TLS_CERT_B64=b64(certs[ip][0]),
            DB_TLS_KEY_B64=b64(certs[ip][1]),
            PROMOTED_POSTGRES_VOLUME=project + "_bpg",
            PROMOTED_REDIS_VOLUME=project + "_bcache",
        )
        (folder / ".env").write_text("".join(f"{k}={v}\n" for k, v in values.items()))
        graph = json.loads(run("docker", "compose", "config", "--format", "json", cwd=folder))
        (folder / ".env").unlink()
        prefix = "a" if ip == a else "b"
        pg, cache = [graph["services"][k] for k in ("postgres", "redis")]
        for service in (pg, cache):
            for key in ("depends_on", "ports", "networks", "healthcheck"):
                service.pop(key, None)
            service["restart"] = "no"
        if not primary:
            pg["environment"]["CLUSTER_TEST_FAST_CHECKPOINT"] = "1"
        pg["volumes"] = [f"{prefix}pg:{database}"]
        if native:
            pg.pop("build", None)
            pg["image"] = "attendance-capacity-postgis:16"
            pg["pull_policy"] = "never"
            pg["entrypoint"] = ["/bin/sh", "/opt/cluster-db.sh"]
            for script in ("cluster-db.sh", "receipt.sh"):
                pg["volumes"].append(f"{folder}/docker/{script}:/opt/{script}:ro")
        pg["networks"] = {"default": {"ipv4_address": ip}}
        cache["network_mode"] = "service:" + prefix + "pg"
        cache["volumes"] = [
            prefix + "cache:/data",
            f"{folder}/docker/cluster-redis.sh:/opt/cluster-redis.sh:ro",
        ]
        if promoted:
            for name in ("postgres_data", "redis_data"):
                if (
                    not graph["volumes"][name].get("external")
                    or graph["volumes"][name]["name"]
                    != values["PROMOTED_" + name.split("_")[0].upper() + "_VOLUME"]
                ):
                    raise RuntimeError("Lost standby volume binding")
        return {prefix + "pg": pg, prefix + "cache": cache}

    def write(nodes):
        graph = {
            "services": nodes,
            "volumes": {
                key: {} for key in ("apg", "acache", "bpg", "bcache", "freshpg", "freshcache")
            },
            "networks": {
                "default": {"internal": True, "ipam": {"config": [{"subnet": subnet + ".0/29"}]}}
            },
        }
        (folder / "drill.json").write_text(json.dumps(graph))

    def compose(*args, **kwargs):
        return run(
            "docker", "compose", "-p", project, "-f", "drill.json", *args, cwd=folder, **kwargs
        )

    def execute(node, *args, **kwargs):
        return compose("exec", "-T", node, *args, **kwargs)

    def sql(node, query):
        return execute(
            node + "pg",
            "gosu",
            "postgres",
            "psql",
            "-X",
            "-Atw",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "attendance",
            "-d",
            "attendance",
            data=query,
        )

    def redis(node, *args):
        return execute(
            node + "cache",
            "sh",
            "-c",
            'REDISCLI_AUTH=$REDIS_PASSWORD redis-cli --tls --cacert /run/redis-tls/ca --raw "$@"',
            "sh",
            *args,
        )

    def synced(node):
        return (
            execute(node + "pg", "sh", "/opt/receipt.sh", "healthy") == ""
            and execute(node + "cache", "sh", "/opt/cluster-redis.sh", "health") == ""
        )

    def slot(node):
        execute(node + "pg", "gosu", "postgres", "sh", "/opt/receipt.sh", "slot")

    def verify(node, expected):
        return (
            sql(node, "SELECT v FROM ha_fixture;") == expected
            and redis(node, "HGETALL", "feature_flags") == "probe\n" + expected
        )

    first = services("primary", a, b)
    second = services("secondary", b, a)
    write({**first, **second})
    try:
        print("Starting isolated data services", flush=True)
        compose("up", "-d", "--build")
        wait(lambda: sql("a", "SHOW listen_addresses;") == "*")
        sql(
            "a",
            f"""CREATE ROLE attendance_replica LOGIN REPLICATION PASSWORD '{values["ATTENDANCE_REPLICA_PASSWORD"]}';
            CREATE TABLE ha_fixture(v text); INSERT INTO ha_fixture VALUES ('before');""",
        )
        slot("a")
        redis("a", "HSET", "feature_flags", "probe", "before")
        wait(lambda: synced("b") and verify("b", "before"))
        if native:
            machines = {"arm64": "aarch64", "aarch64": "aarch64", "x86_64": "x86_64"}
            expected = machines.get(platform.machine())
            for node in ("a", "b"):
                version = sql(node, "SELECT version();")
                if not expected or f" on {expected}-" not in version:
                    raise RuntimeError("PostgreSQL is not native to the test host")
                print(f"{node}: {version}", flush=True)
        print("Both markers replicated, fencing initial writer", flush=True)
        start = time.monotonic()
        compose("stop", "acache", "apg")

        def ready():
            return bool(
                execute("bpg", "sh", "/opt/receipt.sh", "promotion-status")
                and execute("bcache", "sh", "/opt/cluster-redis.sh", "checkpoint")
            )

        wait(ready)
        snapshot = execute("bpg", "sh", "/opt/receipt.sh", "promotion-status").split()
        offsets = execute("bcache", "sh", "/opt/cluster-redis.sh", "checkpoint").splitlines()
        compose("stop", "bcache")
        execute("bpg", "sh", "/opt/receipt.sh", "promote", "FENCED-" + a, *snapshot)
        compose("stop", "bpg")
        run(
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network",
            "none",
            "--read-only",
            "--volumes-from",
            compose("ps", "-aq", "bcache"),
            "-e",
            "CLUSTER_NODE=secondary",
            "-e",
            "PRIMARY_BIND_IP=" + a,
            "-e",
            "REPLICA_BIND_IP=" + b,
            "-e",
            "FENCED_PRIMARY_IP=" + a,
            "-e",
            offsets[0],
            "-e",
            offsets[1],
            "--entrypoint",
            "sh",
            "redis:7.4-alpine",
            "/opt/cluster-redis.sh",
            "promote",
        )
        promoted = services("primary", b, a, True)
        write({**first, **promoted})
        compose("up", "-d", "--force-recreate", "bpg", "bcache")
        wait(lambda: sql("b", "SHOW listen_addresses;") == "*" and verify("b", "before"))
        sql("b", "UPDATE ha_fixture SET v='after';")
        redis("b", "HSET", "feature_flags", "probe", "after")
        wait(lambda: verify("b", "after"))
        print(
            f"Promoted writer retained both markers and accepted writes in {time.monotonic() - start:.1f}s",
            flush=True,
        )
        slot("b")
        replacement = services("secondary", a, b)
        for key, service in replacement.items():
            service["volumes"][0] = "fresh" + service["volumes"][0][1:]
        write({**replacement, **promoted})
        compose("up", "-d", "--no-deps", "--force-recreate", "apg", "acache")
        wait(lambda: synced("a") and verify("a", "after"))
        print(
            f"Fresh reverse replicas verified in {time.monotonic() - start:.1f}s from isolation",
            flush=True,
        )
    finally:
        compose("down", "-v", "--remove-orphans", "--rmi", "local")
        cleanup_volumes(project)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="cluster-drill-") as tmp:
        main(Path(tmp), native=args.native)
