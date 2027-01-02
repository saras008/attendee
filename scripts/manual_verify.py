"""Run the release suite on an empty disposable Linux VM. No production inputs."""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

if __name__ == "__main__":
    sys.dont_write_bytecode = True

if __package__:
    from .production_compose import ROOT, manual_payload
else:
    from production_compose import ROOT, manual_payload


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def output(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def source(revision):
    require(output("git", "rev-parse", "HEAD") == revision, "Unexpected HEAD")
    require(output("git", "rev-parse", "refs/heads/main") == revision, "Not reviewed main")
    mobile = output("git", "rev-parse", "HEAD:mobile")
    require(
        output("git", "ls-tree", "HEAD", "--", "mobile") == f"160000 commit {mobile}\tmobile",
        "Expected a mobile submodule",
    )
    require(output("git", "-C", "mobile", "rev-parse", "HEAD") == mobile, "Wrong mobile revision")
    require(
        not output("git", "status", "--porcelain", "--ignore-submodules=none"), "Dirty checkout"
    )
    return mobile


def verify(revision, origin, destination):
    require(re.fullmatch("[0-9a-f]{40}", revision), "Use a full approved SHA")
    host = urlsplit(origin).hostname
    require(
        host and origin == f"https://{host}" and re.fullmatch("[a-z0-9.-]+", host), "Invalid origin"
    )
    require(
        not destination.exists() and not destination.resolve().is_relative_to(ROOT),
        "Choose a new output outside the checkout",
    )
    require(
        sys.platform == "linux" and not Path("/etc/smart-attendance").exists(),
        "Use a disposable Linux VM, never a production host",
    )
    require(
        output("docker", "context", "show") == "default"
        and output(
            "docker", "context", "inspect", "default", "--format", "{{.Endpoints.docker.Host}}"
        )
        == "unix:///var/run/docker.sock",
        "Require local Docker",
    )
    for command in (["ps", "-aq"], ["volume", "ls", "-q"]):
        require(not output("docker", *command), "Use an empty Docker daemon")
    mobile = source(revision)
    for folder in (".", "mobile"):
        require(
            not output(
                "git", "-C", folder, "ls-files", "--others", "--ignored", "--exclude-standard"
            ),
            "Use a fresh clone without ignored files or secrets",
        )
    env = {
        k: os.environ[k]
        for k in ("HOME", "PATH", "ANDROID_HOME", "ANDROID_SDK_ROOT", "JAVA_HOME")
        if k in os.environ
    }
    env.update(
        ATTENDANCE_DISPOSABLE_VM="1", PYTHON=sys.executable, PYTHONDONTWRITEBYTECODE="1", CI="true"
    )
    subprocess.run(["bash", "scripts/manual-suite.sh"], cwd=ROOT, env=env, check=True)
    require(source(revision) == mobile, "Source changed during verification")
    with destination.open("xb") as stream:
        stream.write(manual_payload(revision, mobile, origin))
    print("All local checks passed. Review the log and sign the approval on a separate host.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-vm", required=True, action="store_true")
    parser.add_argument("--approved-revision", required=True)
    parser.add_argument("--expected-origin", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(
        not any(
            os.getenv(k)
            for k in (
                "DOCKER_HOST",
                "DOCKER_CONTEXT",
                "DOCKER_CONFIG",
                "DATABASE_URL",
                "REDIS_URL",
                "APP_ENV",
                "GIT_DIR",
                "GIT_WORK_TREE",
            )
        ),
        "Remove environment overrides",
    )
    verify(args.approved_revision, args.expected_origin, args.output)
