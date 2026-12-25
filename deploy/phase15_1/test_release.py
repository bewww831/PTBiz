import hashlib
import json

import pytest
from initialize import HEAD, IMAGES, verify_files
from prepare_release import prepare


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    paths = (
        "backend/pyproject.toml",
        "backend/uv.lock",
        "backend/README.md",
        "backend/alembic.ini",
        "backend/app/core/auth_policy.py",
        "backend/app/api/v1/endpoints/user_admin.py",
        "backend/alembic/versions/e142a0c57003_user_roles.py",
        "backend/scripts/manage_auth.py",
        "backend/scripts/demo_full_seed.py",
        "backend/.env",
        ".env",
        "backend/app/assets/company.json",
        "backend/app/assets/company-logo.png",
        "frontend/src/features/settings/UserManagementPage.tsx",
        "frontend/package.json",
        "frontend/package-lock.json",
        "frontend/index.html",
        "frontend/vite.config.ts",
        "frontend/tsconfig.json",
        "frontend/tsconfig.app.json",
        "frontend/tsconfig.node.json",
        "frontend/src/App.tsx",
        "frontend/src/.env",
    )
    for path in paths:
        p = root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("fixture", encoding="utf-8")
    for family in ("NotoLoopedThai", "NotoSans"):
        for weight in ("Regular", "Bold"):
            p = root / "backend/app/assets/fonts" / f"{family}-{weight}.ttf"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("fixture", encoding="utf-8")
    api = root / "frontend/src/services/api.ts"
    api.parent.mkdir(parents=True)
    api.write_text(
        'baseURL: import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/v1"'
    )
    return root


def test_release_excludes_data_and_secrets(repo, tmp_path):
    out = tmp_path / "release"
    prepare(repo, out)
    assert not list(out.rglob(".env"))
    assert not list(out.rglob("company.json"))
    assert not list(out.rglob("company-logo.png"))
    assert not list(out.rglob("demo_full_seed.py"))
    assert (out / "build/backend/scripts/bootstrap_reference.py").is_file()
    assert (out / "build/backend/app/assets/fonts/NotoSans-Bold.ttf").is_file()
    assert '"/api/v1"' in (out / "build/frontend/src/services/api.ts").read_text()
    compose = (out / "transfer/compose.yaml").read_text()
    assert "name: ptbiz-production" in compose
    assert "127.0.0.1:443:443" in compose
    assert "5432:5432" not in compose and "8000:8000" not in compose
    assert "live_db:" in compose and "stage_db" not in compose
    assert (out / "transfer/initialize.py").is_file()


def test_refuses_existing_or_inside_repo(repo, tmp_path):
    for path in (tmp_path, repo / "release"):
        with pytest.raises(RuntimeError, match="new release"):
            prepare(repo, path)


def test_missing_font_cleans_only_new_folder(repo, tmp_path):
    (repo / "backend/app/assets/fonts/NotoSans-Bold.ttf").unlink()
    target = tmp_path / "release"
    with pytest.raises(RuntimeError, match="fonts"):
        prepare(repo, target)
    assert repo.exists() and not target.exists()


def test_archive_integrity(tmp_path):
    archive = tmp_path / "ptbiz-images.tar"
    archive.write_bytes(b"test archive")
    metadata = {
        "release": "r15-1",
        "platform": "linux/amd64",
        "alembic_head": HEAD,
        "images": dict.fromkeys(IMAGES, "sha256:fixture"),
        "bytes": archive.stat().st_size,
        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
    }
    (tmp_path / "release.json").write_text(json.dumps(metadata))
    assert verify_files(tmp_path) == metadata
    archive.write_bytes(b"bad! archive")
    with pytest.raises(RuntimeError, match="mismatch"):
        verify_files(tmp_path)
