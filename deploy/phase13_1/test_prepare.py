"""Offline checks: staging isolation, required assets, safe API default and Compose topology."""

from pathlib import Path

import pytest
from prepare import prepare

TEMPLATE = Path(__file__).resolve().parent


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    files = [
        "backend/pyproject.toml",
        "backend/uv.lock",
        "backend/README.md",
        "backend/alembic.ini",
        "backend/alembic/env.py",
        "backend/app/core/auth_policy.py",
        "backend/app/main.py",
        "backend/scripts/manage_auth.py",
        "backend/.env",
        ".env",
        "backend/app/assets/company.json",
        "backend/app/assets/company-logo.png",
        "backend/app/assets/fonts/NotoLoopedThai-Regular.ttf",
        "backend/app/assets/fonts/NotoLoopedThai-Bold.ttf",
        "backend/app/assets/fonts/NotoSans-Regular.ttf",
        "backend/app/assets/fonts/NotoSans-Bold.ttf",
        "frontend/package.json",
        "frontend/package-lock.json",
        "frontend/index.html",
        "frontend/vite.config.ts",
        "frontend/tsconfig.json",
        "frontend/tsconfig.app.json",
        "frontend/tsconfig.node.json",
        "frontend/src/App.tsx",
        "frontend/.env",
        "frontend/src/.env.local",
    ]
    for file in files:
        p = root / file
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("fixture", encoding="utf-8")
    api = root / "frontend/src/services/api.ts"
    api.parent.mkdir(parents=True)
    api.write_text(
        'baseURL: import.meta.env.VITE_API_BASE_URL ||\n"http://127.0.0.1:8000/api/v1",'
    )
    return root


def test_isolated_copy(repo, tmp_path):
    stage = tmp_path / "stage"
    prepare(repo, stage, TEMPLATE)
    assert not (stage / "backend/.env").exists()
    assert not (stage / "frontend/.env").exists()
    assert not (stage / "frontend/src/.env.local").exists()
    assert not (stage / "backend/app/assets/company.json").exists()
    assert not (stage / "backend/app/assets/company-logo.png").exists()
    assert '"/api/v1"' in (stage / "frontend/src/services/api.ts").read_text()
    assert "127.0.0.1:8000" in (repo / "frontend/src/services/api.ts").read_text()
    assert "fixture" not in (stage / ".env").read_text()
    assert (stage / "backend/app/assets/fonts/NotoSans-Bold.ttf").exists()


def test_refuse_existing_or_repo_destination(repo, tmp_path):
    for target in (repo / "stage", tmp_path):
        with pytest.raises(RuntimeError):
            prepare(repo, target, TEMPLATE)


def test_missing_font_leaves_no_stage(repo, tmp_path):
    (repo / "backend/app/assets/fonts/NotoSans-Bold.ttf").unlink()
    target = tmp_path / "stage"
    with pytest.raises(RuntimeError, match="fonts missing"):
        prepare(repo, target, TEMPLATE)
    assert not target.exists()


def test_compose_guardrails():
    s = (TEMPLATE / "compose.yaml").read_text()
    assert "name: ptbiz-phase131" in s
    assert "127.0.0.1:443:443" in s
    assert "5432:5432" not in s and "8000:8000" not in s
    assert 'network_mode: "service:backend"' in s
    assert "ptbiz_stage131" in s and "ptbiz_postgres_data" not in s
