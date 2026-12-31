"""Disposable two-node receipt TLS proof. No published ports or external data."""

import argparse
import base64
import os
import secrets
import subprocess
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path

IMAGE = "postgis/postgis:16-3.4"
SCRIPT = Path(__file__).resolve().parents[1] / "docker/receipt.sh"


def run(*args, data=None, required=True):
    proc = subprocess.run(
        args, input=data, capture_output=True, text=True, timeout=150, check=False
    )
    if required and proc.returncode:
        raise RuntimeError(f"{args[0]} {args[1]} failed")
    return proc.stdout.strip() if proc.returncode == 0 else None


def docker(*args, **kw):
    return run("docker", *args, **kw)


def wait(node, *probe):
    for _ in range(120):
        if docker("exec", node, *probe, required=False) is not None:
            return
        if docker("inspect", "--format", "{{.State.Running}}", node) != "true":
            break
        time.sleep(1)
    raise RuntimeError("Synthetic node did not become healthy")


def main(cluster=False):
    with ExitStack() as stack:
        network = "receipt-" + secrets.token_hex(12)
        subnet = f"10.{secrets.randbelow(248) + 2}.{secrets.randbelow(254)}"
        primary, replica = f"{subnet}.2", f"{subnet}.3"
        docker("network", "create", "--internal", "--subnet", subnet + ".0/29", network)
        stack.callback(docker, "network", "rm", network)
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        pwd = secrets.token_hex(24)
        for mode, address in (("primary", primary), ("replica", replica)):
            folder = tmp / mode
            folder.mkdir(mode=0o700)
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
                "/CN=receipt-drill",
                "-addext",
                "subjectAltName=IP:" + address,
                "-keyout",
                folder / "server.key",
                "-out",
                folder / "server.crt",
            )
        (tmp / "replica" / "replica.pass").write_text(pwd)
        (tmp / "replica" / "primary-ca.crt").write_bytes(
            (tmp / "primary" / "server.crt").read_bytes()
        )
        (tmp / "primary" / "standby-ca.crt").write_bytes(
            (tmp / "replica" / "server.crt").read_bytes()
        )
        (tmp / "primary" / "bootstrap").write_text(secrets.token_hex(32))

        # Only this disposable, Docker-generated volume survives a replacement
        # container. Never take a project name or volume from the environment.
        if cluster:
            volume = docker("volume", "create")
            stack.callback(docker, "volume", "rm", volume)

        def node(mode, ip, *extra, reverse=False):
            source = ("primary" if mode == "replica" else "replica") if reverse else mode
            entry = "/opt/receipt.sh"
            additions = []
            storage = ["--tmpfs", "/var/lib/postgresql/data:rw"]
            if cluster:
                if ip == replica:
                    storage = ["-v", f"{volume}:/var/lib/postgresql/data"]
                entry = "/opt/cluster-db.sh"
                env = tmp / (mode + ".env")
                values = {"DB_TLS_CERT_B64": "server.crt", "DB_TLS_KEY_B64": "server.key"}
                if mode == "replica":
                    values["DB_TLS_CA_B64"] = "standby-ca.crt" if reverse else "primary-ca.crt"
                with env.open("w") as target:
                    for key, name in values.items():
                        target.write(
                            key
                            + "="
                            + base64.b64encode((tmp / source / name).read_bytes()).decode()
                            + "\n"
                        )
                    if mode == "replica":
                        target.write("ATTENDANCE_REPLICA_PASSWORD=" + pwd + "\n")
                additions = [
                    "-v",
                    f"{SCRIPT.with_name('cluster-db.sh')}:{entry}:ro",
                    "--env-file",
                    env,
                ]
            cid = docker(
                "run",
                "-d",
                "--network",
                network,
                "--ip",
                ip,
                "--pull=never",
                *storage,
                "--tmpfs",
                "/run/receipt:rw",
                "-v",
                f"{SCRIPT}:/opt/receipt.sh:ro",
                "-v",
                f"{tmp / mode}:/run/input:ro",
                "-e",
                "PRIMARY_BIND_IP=" + (replica if reverse else primary),
                "-e",
                "REPLICA_BIND_IP=" + (primary if reverse else replica),
                "-e",
                "RECEIPT_STANDBY=tls_drill",
                *additions,
                *extra,
                "--entrypoint",
                "/bin/sh",
                IMAGE,
                entry,
                mode,
            )
            stack.callback(docker, "rm", "-f", cid)
            return cid

        def start_replica(reverse=False):
            return node(
                "replica",
                primary if reverse else replica,
                "-e",
                "PGDATA=/var/lib/postgresql/data/replica",
                "-e",
                "CLUSTER_TEST_FAST_CHECKPOINT=1",
                "--read-only",
                "--tmpfs",
                "/tmp:rw",
                "--tmpfs",
                "/run/postgresql:rw",
                reverse=reverse,
            )

        if cluster:
            second = start_replica()
        primary_args = (
            "-e",
            "POSTGRES_DB=attendance",
            "-e",
            "POSTGRES_USER=attendance",
            "-e",
            "POSTGRES_PASSWORD_FILE=/run/input/bootstrap",
            "-e",
            "ATTENDANCE_DB_CIDR=172.29.137.0/24",
        )
        db = node("primary", primary, *primary_args)
        wait(db, "pg_isready", "-h", "127.0.0.1", "-U", "attendance", "-d", "attendance")
        query = (
            "exec",
            "-i",
            "-u",
            "postgres",
            db,
            "psql",
            "-X",
            "-w",
            "-U",
            "attendance",
            "-d",
            "attendance",
            "-v",
            "ON_ERROR_STOP=1",
            "-At",
        )
        reader = secrets.token_hex(24)
        api = secrets.token_hex(24)
        docker(*query, data=f"CREATE ROLE attendance_api LOGIN PASSWORD '{api}';")
        docker(
            *query,
            data=f"CREATE ROLE attendance_replica LOGIN REPLICATION PASSWORD '{pwd}';\n"
            f"CREATE ROLE attendance_backup LOGIN PASSWORD '{reader}';",
        )
        slot = ("exec", "-u", "postgres", db, "sh", "/opt/receipt.sh", "slot")
        docker(*slot)
        docker(*slot)
        if not cluster:
            second = start_replica()
        wait(second, "sh", "/opt/receipt.sh", "healthy")
        secure = docker(
            *query,
            data="""SELECT count(*) FROM pg_stat_replication r
            JOIN pg_stat_ssl s USING(pid) WHERE ssl AND state='streaming'
            AND application_name='tls_drill' AND usename='attendance_replica';""",
        )
        if secure != "1":
            raise RuntimeError("Missing TLS replication")
        # Reader login originates on the primary's isolated address. No secret on the command line.
        read = (
            "exec",
            "-i",
            db,
            "sh",
            "-ec",
            'read -r PGPASSWORD; export PGPASSWORD; exec psql -X -w -At "$1" -c "SELECT pg_is_in_recovery()"',
            "reader",
        )
        conn = f"host={replica} user=attendance_backup dbname=attendance sslrootcert=/run/input/standby-ca.crt"
        if docker(*read, conn + " sslmode=verify-full", data=reader + "\n") != "t":
            raise RuntimeError("Standby reader failed")
        if docker(*read, conn + " sslmode=disable", data=reader + "\n", required=False) is not None:
            raise RuntimeError("Plaintext reader accepted")
        if cluster:
            access = (*read[:2], second, *read[3:])
            origin = f"host={primary} user=attendance_api dbname=attendance sslrootcert=/run/input/primary-ca.crt"
            if docker(*access, origin + " sslmode=verify-full", data=api + "\n") != "f":
                raise RuntimeError("API could not reach writable primary")
            if (
                docker(*access, origin + " sslmode=disable", data=api + "\n", required=False)
                is not None
            ):
                raise RuntimeError("Plaintext API accepted")
            docker(*query, data="CREATE TABLE drill(id int); INSERT INTO drill VALUES (42);")
            pg = ("exec", second, "sh", "/opt/receipt.sh")
            standby = (*query[:4], second, *query[5:])
            wait(second, "gosu", "postgres", *standby[5:], "-c", "SELECT * FROM drill")
            wait(second, *pg[2:], "promotion-status")
            before = docker(*pg, "promotion-status").split()
            token = "FENCED-" + primary
            if docker(*pg, "promote", token, *before, required=False) is not None:
                raise RuntimeError("Promotion permitted while primary still online")
            docker("stop", db)
            wait(second, *pg[2:], "promotion-status")
            identity, timeline, lsn = docker(*pg, "promotion-status").split()
            for params in [
                ("UNFENCED", identity, timeline, lsn),
                (token, "0", timeline, lsn),
                (token, identity, "0", lsn),
                (token, identity, timeline, "0/0"),
            ]:
                if docker(*pg, "promote", *params, required=False) is not None:
                    raise RuntimeError("Unsafe promotion permitted")
            if docker(*pg, "promote", token, identity, timeline, lsn) != "promoted":
                raise RuntimeError("Promotion failed")
            if docker(*pg, "promote", token, identity, timeline, lsn, required=False) is not None:
                raise RuntimeError("Repeated promotion permitted")
            if docker(*standby, data="SELECT pg_is_in_recovery(), id FROM drill;") != "f|42":
                raise RuntimeError("Old transaction missing")
            docker("stop", second)
            wrong = node("primary", replica, *primary_args, reverse=True)
            if docker("wait", wrong) != "1":
                raise RuntimeError("Incorrect PGDATA guard failed")
            promoted = node(
                "primary",
                replica,
                *primary_args,
                "-e",
                "PGDATA=/var/lib/postgresql/data/replica",
                reverse=True,
            )
            wait(promoted, "pg_isready", "-h", "127.0.0.1", "-U", "attendance", "-d", "attendance")
            fresh = (*query[:4], promoted, *query[5:])
            docker(*fresh, data="INSERT INTO drill VALUES (43);")
            docker(*slot[:3], promoted, *slot[4:])
            docker("restart", promoted)
            wait(promoted, "pg_isready", "-h", "127.0.0.1", "-U", "attendance", "-d", "attendance")
            rebuilt = start_replica(reverse=True)
            wait(rebuilt, "sh", "/opt/receipt.sh", "healthy")
            rows = docker(*query[:4], rebuilt, *query[5:], data="SELECT id FROM drill ORDER BY id;")
            if rows != "42\n43":
                raise RuntimeError("Rebuilt standby contents mismatch")
            print("Fenced promotion, durable restart, and reverse TLS replication passed")
        print(
            "Isolated primary, physical slot, TLS streaming, verified standby read and plaintext denial passed"
        )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--cluster", action="store_true")
    main(parser.parse_args().cluster)
