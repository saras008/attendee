"""Report local Docker host capacity without opening application volumes or .env."""

import json
import platform
import shutil
import subprocess
from pathlib import Path

from scripts.check_native_postgres import architecture, docker

GIB = 1024**3


def storage_devices(root):
    def read(*command):
        return subprocess.check_output(
            command, text=True, timeout=10, stderr=subprocess.DEVNULL
        ).strip()

    try:
        source = read("findmnt", "-n", "-o", "SOURCE", "--target", root)
        if not source.startswith("/dev/"):
            return []
        data = json.loads(
            read(
                "lsblk", "--json", "--inverse", "--bytes", "--output", "NAME,TYPE,SIZE,TRAN", source
            )
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    pending = list(data["blockdevices"])
    disks = {}
    while pending:
        device = pending.pop()
        if device["type"] == "disk":
            disks[device["name"]] = device
        pending.extend(device.get("children") or [])
    return list(disks.values())


def report(cpu, memory, usage, disks):
    # Nominal RAM and disk sizes include space unavailable to Docker.
    warnings = []
    if cpu < 32:
        warnings.append("cpu_below_32")
    if memory < 120 * GIB:
        warnings.append("docker_memory_below_120_GiB")
    if not disks or any(d.get("tran") != "nvme" for d in disks):
        warnings.append("verify_nvme_with_provider")
    if usage.total < 900 * GIB:
        warnings.append("docker_filesystem_below_900_GiB")
    if usage.free < usage.total * 0.2:
        warnings.append("free_space_below_20_percent")
    return {
        "docker_cpus": cpu,
        "docker_memory_gib": round(memory / GIB, 1),
        "docker_filesystem_gib": round(usage.total / GIB, 1),
        "free_gib": round(usage.free / GIB, 1),
        "backing_disk_bytes": [int(d["size"]) for d in disks],
        "review": warnings,
    }


def main():
    if platform.system() != "Linux":
        raise SystemExit("Run on the designated Linux Docker host")
    fmt = "{{.NCPU}} {{.MemTotal}} {{.Architecture}} {{.DockerRootDir}}"
    cpu, memory, arch, root = docker("info", "--format", fmt).split(maxsplit=3)
    if architecture(arch) != architecture(platform.machine()) or not Path(root).is_absolute():
        raise SystemExit("Unexpected Docker host")
    result = report(int(cpu), int(memory), shutil.disk_usage(root), storage_devices(root))
    print(json.dumps(result))
    return 2 if result["review"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError):
        raise SystemExit(
            "Capacity probe incomplete. Check local Docker and filesystem access."
        ) from None
