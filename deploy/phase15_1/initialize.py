"""Fresh server initialization only. Refuses existing production resources."""

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
from pathlib import Path

HOME = Path(__file__).resolve().parent
PROJECT = "ptbiz-production"
HEAD = "e142a0c57003"
IMAGES = {"ptbiz/backend:r15-1", "ptbiz/gateway:r15-1", "ptbiz/postgres:r15-1"}


def docker(args, **kwargs):
    env = os.environ.copy()
    # Compose shell vars must never override fresh generated credentials.
    for key in (
        "PTBIZ_LIVE_PASSWORD",
        "PTBIZ_LIVE_PROXY_SECRET",
        "COMPOSE_PROJECT_NAME",
    ):
        env.pop(key, None)
    return subprocess.run(["docker", *args], cwd=HOME, env=env, check=True, **kwargs)


def compose(args, **kwargs):
    return docker(
        [
            "compose",
            "--project-name",
            PROJECT,
            "--env-file",
            str(HOME / ".env"),
            "--file",
            str(HOME / "compose.yaml"),
            *args,
        ],
        **kwargs,
    )


def verify_files(directory=HOME):
    release = json.loads((directory / "release.json").read_text(encoding="utf-8"))
    if (
        release.get("release") != "r15-1"
        or release.get("alembic_head") != HEAD
        or release.get("platform") != "linux/amd64"
        or set(release.get("images", {})) != IMAGES
    ):
        raise RuntimeError("Unexpected release metadata.")
    archive = directory / "ptbiz-images.tar"
    if archive.stat().st_size != release["bytes"]:
        raise RuntimeError("Archive length mismatch.")
    with archive.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    if sha != release["sha256"]:
        raise RuntimeError("Archive checksum mismatch.")
    return release


def ensure_fresh():
    if (HOME / ".env").exists():
        raise RuntimeError(
            "Deployment already configured. Never regenerate its secrets."
        )
    containers = docker(
        ["ps", "-aq", "--filter", f"label=com.docker.compose.project={PROJECT}"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    volumes = docker(
        ["volume", "ls", "--format", "{{.Name}}"], capture_output=True, text=True
    ).stdout.splitlines()
    if containers or any(v.startswith(PROJECT + "_") for v in volumes):
        raise RuntimeError("Production containers or volumes already exist. Stop.")


def initialize(owner):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,63}", owner):
        raise ValueError("Choose a 3–64 character lowercase username.")
    release = verify_files()
    ensure_fresh()
    if input("On the dedicated server only. Type INITIALIZE PTBIZ to continue: ") != (
        "INITIALIZE PTBIZ"
    ):
        raise RuntimeError("Cancelled.")
    docker(["image", "load", "--input", str(HOME / "ptbiz-images.tar")])
    for tag, expected in release["images"].items():
        info = json.loads(
            docker(["image", "inspect", tag], capture_output=True, text=True).stdout
        )[0]
        if (
            info["Id"] != expected
            or info["Os"] != "linux"
            or info["Architecture"] != "amd64"
        ):
            raise RuntimeError("Loaded image identity mismatch.")
    # Never overwrite or generate a replacement password for an existing server.
    fd = os.open(HOME / ".env", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write("PTBIZ_LIVE_PASSWORD=" + secrets.token_hex(32) + "\n")
        f.write("PTBIZ_LIVE_PROXY_SECRET=" + secrets.token_urlsafe(48) + "\n")
    compose(["config", "--quiet"])
    compose(["up", "-d", "--wait", "postgres"])
    compose(["run", "--rm", "--no-deps", "backend", "alembic", "upgrade", "head"])
    compose(
        [
            "run",
            "--rm",
            "--no-deps",
            "backend",
            "python",
            "-m",
            "scripts.bootstrap_reference",
        ]
    )
    compose(
        [
            "run",
            "--rm",
            "--no-deps",
            "backend",
            "python",
            "-m",
            "scripts.manage_auth",
            "create",
            owner,
            "--name",
            "Owner",
        ]
    )
    compose(
        [
            "run",
            "--rm",
            "--no-deps",
            "backend",
            "python",
            "-m",
            "scripts.manage_auth",
            "grant-owner",
            owner,
        ]
    )
    compose(["up", "-d", "--wait", "backend", "gateway"])
    compose(["ps"])
    print("Initialized with reference units and owner only.")
    print("Loopback-only HTTPS. No real data until backup and recovery are verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--initialize", action="store_true")
    parser.add_argument("--owner", default="owner")
    args = parser.parse_args()
    if args.initialize:
        initialize(args.owner)
    else:
        verify_files()
        print("Release integrity verified. No Docker or database changes made.")
