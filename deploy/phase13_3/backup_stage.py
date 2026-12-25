"""Non-destructive Phase 13.1 staging backup. Never targets production or dev."""

import argparse
import hashlib
import json
import subprocess
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

PROJECT = "ptbiz-phase131"
DATABASE = "ptbiz_stage131"


def run(stage, args, **kwargs):
    return subprocess.run(
        [
            "docker",
            "compose",
            "--project-name",
            PROJECT,
            "--project-directory",
            str(stage),
            "--file",
            str(stage / "compose.yaml"),
            *args,
        ],
        cwd=stage,
        check=True,
        **kwargs,
    )


def verify(stage):
    result = run(stage, ["config", "--format", "json"], capture_output=True, text=True)
    c = json.loads(result.stdout)
    pg = c["services"]["postgres"]
    backend = c["services"]["backend"]
    if (
        c.get("name") != PROJECT
        or pg["environment"].get("POSTGRES_DB") != DATABASE
        or pg["environment"].get("POSTGRES_USER") != DATABASE
        or backend["environment"].get("ENVIRONMENT") != "staging"
        or "@postgres:5432/ptbiz_stage131"
        not in backend["environment"].get("DATABASE_URL", "")
        or pg.get("ports")
    ):
        raise RuntimeError("Refusing unexpected Compose configuration.")
    volumes = pg.get("volumes", [])
    if not any(
        v.get("source") == "stage_db" and v.get("target") == "/var/lib/postgresql/data"
        for v in volumes
    ):
        raise RuntimeError("Refusing unexpected database volume.")
    if c["volumes"]["stage_db"]["name"] != PROJECT + "_stage_db":
        raise RuntimeError("Refusing unexpected database volume identity.")


def sha256(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def backup(stage, root):
    stage, root = stage.resolve(), root.resolve()
    if not (stage / "compose.yaml").is_file() or not (stage / ".env").is_file():
        raise RuntimeError("Stage not prepared.")
    if root == stage or stage in root.parents:
        raise RuntimeError("Backup folder must be separate from staging.")
    verify(stage)
    root.mkdir(parents=True, exist_ok=True)
    name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    pending = root / (".incomplete-" + name)
    pending.mkdir()
    try:
        dump = pending / "ptbiz.dump"
        with dump.open("wb") as f:
            run(
                stage,
                [
                    "exec",
                    "-T",
                    "postgres",
                    "pg_dump",
                    "-U",
                    DATABASE,
                    "-d",
                    DATABASE,
                    "-Fc",
                ],
                stdout=f,
            )
        if dump.stat().st_size == 0:
            raise RuntimeError("Empty database dump.")
        with dump.open("rb") as f:
            inventory = run(
                stage,
                ["exec", "-T", "postgres", "pg_restore", "--list"],
                stdin=f,
                stdout=subprocess.PIPE,
                text=False,
            )
        if b"TABLE public auth_users " not in inventory.stdout:
            raise RuntimeError("Invalid or unexpected archive inventory.")
        (pending / "archive-list.txt").write_bytes(inventory.stdout)
        assets = pending / "company-assets.tar.gz"
        with assets.open("wb") as f:
            run(
                stage,
                [
                    "exec",
                    "-T",
                    "backend",
                    "tar",
                    "-czf",
                    "-",
                    "-C",
                    "/app/app/assets",
                    ".",
                ],
                stdout=f,
            )
        with tarfile.open(assets, "r:gz") as tar:
            members = tar.getmembers()
            if not members or not any("fonts/" in m.name for m in members):
                raise RuntimeError("Expected asset fonts missing.")
            for member in members:
                path = Path(member.name)
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or not (member.isfile() or member.isdir())
                ):
                    raise RuntimeError("Unsafe asset archive member.")
        revision = run(
            stage,
            [
                "exec",
                "-T",
                "postgres",
                "psql",
                "-U",
                DATABASE,
                "-d",
                DATABASE,
                "-At",
                "-c",
                "SELECT version_num FROM alembic_version;",
            ],
            capture_output=True,
            text=True,
        ).stdout.strip()
        meta = {
            "database": DATABASE,
            "project": PROJECT,
            "created_utc": name,
            "migration": revision,
            "sha256": {p.name: sha256(p) for p in pending.iterdir()},
        }
        (pending / "manifest.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8"
        )
        dest = root / name
        pending.rename(dest)
        print(f"Backup complete: {dest}")
        print("Archive inventory and file checks passed. Restore drill required.")
        return dest
    except BaseException:
        (pending / "BACKUP_FAILED.txt").write_text(
            "Incomplete; do not use.", encoding="utf-8"
        )
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", type=Path, default=Path.home() / "PTBiz-stage-13-1")
    parser.add_argument(
        "--backup-root", type=Path, default=Path.home() / "PTBiz-staging-backups"
    )
    args = parser.parse_args()
    try:
        backup(args.stage, args.backup_root)
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
        tarfile.TarError,
    ) as exc:
        # Avoid logging Compose configuration or secrets in a subprocess exception.
        print(
            f"Backup failed: {type(exc).__name__}. Check Docker and stage configuration."
        )
        raise SystemExit(1) from None
