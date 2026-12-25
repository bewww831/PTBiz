"""Create a fresh, isolated stage; never copy .env, company assets or database data."""

import argparse
import re
import secrets
import shutil
from pathlib import Path


def copy_tree(src, dest, allowed=None):
    if not src.is_dir():
        raise RuntimeError(f"Required directory missing: {src}")
    for path in src.rglob("*"):
        rel = path.relative_to(src)
        if path.is_symlink():
            raise RuntimeError(f"Symlink not supported: {path}")
        if any(
            part.startswith(".") or part in {"__pycache__", "node_modules", "dist"}
            for part in rel.parts
        ):
            continue
        if not path.is_file() or (allowed and not allowed(rel)):
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def copy_file(src, dest):
    if not src.is_file() or src.is_symlink():
        raise RuntimeError(f"Required file missing or symlink: {src}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)


def prepare(repo, stage, template):
    repo, stage = repo.resolve(), stage.resolve()
    if stage.exists() or stage == repo or repo in stage.parents:
        raise RuntimeError("Choose a new staging directory outside the Git repository.")
    if not (repo / "backend/app/core/auth_policy.py").is_file():
        raise RuntimeError("Phase 12.3 auth policy must already be installed.")
    stage.mkdir(parents=True)
    try:
        b, f = stage / "backend", stage / "frontend"
        for name in ("pyproject.toml", "uv.lock", "README.md", "alembic.ini"):
            copy_file(repo / "backend" / name, b / name)
        copy_tree(
            repo / "backend/app",
            b / "app",
            lambda p: p.suffix == ".py" and "assets" not in p.parts,
        )
        copy_tree(
            repo / "backend/app/assets/fonts",
            b / "app/assets/fonts",
            lambda p: (
                p.suffix.lower() in {".ttf", ".otf", ".woff", ".woff2", ".txt", ".md"}
            ),
        )
        required = {
            f"{font}-{weight}.ttf"
            for font in ("NotoLoopedThai", "NotoSans")
            for weight in ("Regular", "Bold")
        }
        present = {p.name for p in (b / "app/assets/fonts").glob("*.ttf")}
        if missing := required - present:
            raise RuntimeError(f"Required PDF fonts missing: {sorted(missing)}")
        copy_tree(
            repo / "backend/alembic",
            b / "alembic",
            lambda p: p.suffix in {".py", ".mako", ".md"} or p.name == "README",
        )
        copy_file(repo / "backend/scripts/manage_auth.py", b / "scripts/manage_auth.py")
        for name in (
            "package.json",
            "package-lock.json",
            "index.html",
            "vite.config.ts",
            "tsconfig.json",
            "tsconfig.app.json",
            "tsconfig.node.json",
        ):
            copy_file(repo / "frontend" / name, f / name)
        copy_tree(repo / "frontend/src", f / "src")
        if (repo / "frontend/public").is_dir():
            copy_tree(repo / "frontend/public", f / "public")
        # Keep API origin fixed even if future code imports the client before AuthGate.
        api = f / "src/services/api.ts"
        s = api.read_text(encoding="utf-8-sig")
        old = "import.meta.env.VITE_API_BASE_URL ||"
        if old not in s:
            raise RuntimeError("API client differs; review same-origin setup.")
        s, n = re.subn(
            r'import\.meta\.env\.VITE_API_BASE_URL\s*\|\|\s*"http://127\.0\.0\.1:8000/api/v1"',
            '"/api/v1"',
            s,
        )
        if n != 1:
            raise RuntimeError("Unexpected API client default.")
        api.write_text(s, encoding="utf-8")
        for dest, name in (
            (b / "Dockerfile", "Dockerfile.backend"),
            (f / "Dockerfile", "Dockerfile.frontend"),
            (f / "Caddyfile", "Caddyfile"),
            (stage / "compose.yaml", "compose.yaml"),
            (stage / "smoke.py", "smoke.py"),
        ):
            copy_file(template / name, dest)
        (stage / ".env").write_text(
            "PTBIZ_STAGE_PASSWORD=" + secrets.token_hex(32) + "\n"
            "PTBIZ_STAGE_PROXY_SECRET=" + secrets.token_urlsafe(48) + "\n",
            encoding="utf-8",
        )
        print("Prepared isolated stage:", stage)
        print("No database operation performed. Keep the .env private.")
    except BaseException:
        # Only the newly created staging folder is removed on failure.
        shutil.rmtree(stage)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--stage", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.repo, args.stage, Path(__file__).resolve().parent)
