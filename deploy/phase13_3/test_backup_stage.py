import io
import json
import tarfile
from types import SimpleNamespace

import backup_stage as mod
import pytest


def test_hash(tmp_path):
    p = tmp_path / "file"
    p.write_bytes(b"abc")
    assert mod.sha256(p).startswith("ba7816bf")


def test_stage_verification(monkeypatch, tmp_path):
    c = {
        "name": mod.PROJECT,
        "services": {
            "postgres": {
                "environment": {
                    "POSTGRES_DB": mod.DATABASE,
                    "POSTGRES_USER": mod.DATABASE,
                },
                "volumes": [
                    {"source": "stage_db", "target": "/var/lib/postgresql/data"}
                ],
            },
            "backend": {
                "environment": {
                    "ENVIRONMENT": "staging",
                    "DATABASE_URL": "postgresql://u:p@postgres:5432/ptbiz_stage131",
                }
            },
        },
        "volumes": {"stage_db": {"name": mod.PROJECT + "_stage_db"}},
    }
    monkeypatch.setattr(
        mod, "run", lambda *_a, **_k: SimpleNamespace(stdout=json.dumps(c))
    )
    mod.verify(tmp_path)
    c["services"]["postgres"]["environment"]["POSTGRES_DB"] = "ptbiz"
    with pytest.raises(RuntimeError):
        mod.verify(tmp_path)


def test_backup_success_and_manifest(monkeypatch, tmp_path):
    stage = tmp_path / "stage"
    stage.mkdir()
    for name in (".env", "compose.yaml"):
        (stage / name).touch()
    monkeypatch.setattr(mod, "verify", lambda _stage: None)

    def run(_stage, args, **kwargs):
        if "pg_dump" in args:
            kwargs["stdout"].write(b"fake backup")
        elif "pg_restore" in args:
            return SimpleNamespace(stdout=b"TABLE public auth_users ptbiz_stage131")
        elif "tar" in args:
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w:gz") as tar:
                info = tarfile.TarInfo("./fonts/test.ttf")
                info.size = 1
                tar.addfile(info, io.BytesIO(b"x"))
            kwargs["stdout"].write(stream.getvalue())
        else:
            return SimpleNamespace(stdout="e122a0c57002\n")
        return SimpleNamespace()

    monkeypatch.setattr(mod, "run", run)
    dest = mod.backup(stage, tmp_path / "backups")
    manifest = json.loads((dest / "manifest.json").read_text())
    assert manifest["sha256"]["ptbiz.dump"] == mod.sha256(dest / "ptbiz.dump")
    assert not list(dest.parent.glob(".incomplete-*"))


def test_failure_leaves_incomplete(monkeypatch, tmp_path):
    stage = tmp_path / "stage"
    stage.mkdir()
    for name in (".env", "compose.yaml"):
        (stage / name).touch()
    monkeypatch.setattr(mod, "verify", lambda _stage: None)

    def fail(*_args, **_kwargs):
        raise RuntimeError("test failure")

    monkeypatch.setattr(mod, "run", fail)
    root = tmp_path / "backups"
    with pytest.raises(RuntimeError):
        mod.backup(stage, root)
    assert len(list(root.glob(".incomplete-*/BACKUP_FAILED.txt"))) == 1
