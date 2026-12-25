"""Build-only release preparation; never connects to any database."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent
HEAD = "e142a0c57003"
IMAGES = ("ptbiz/backend:r15-1", "ptbiz/gateway:r15-1", "ptbiz/postgres:r15-1")
STATIC = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico", ".woff", ".woff2", ".ttf"}
SOURCE = STATIC | {".ts", ".tsx", ".js", ".jsx", ".css", ".json", ".html", ".md"}


def copy_file(src, dest):
    if not src.is_file() or src.is_symlink():
        raise RuntimeError(f"Missing or unsupported source: {src}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)


def copy_tree(src, dest, permitted):
    if not src.is_dir():
        raise RuntimeError(f"Missing source directory: {src}")
    for path in src.rglob("*"):
        rel = path.relative_to(src)
        if any(
            p.startswith(".") or p in {"node_modules", "dist", "__pycache__"}
            for p in rel.parts
        ):
            continue
        if path.is_symlink():
            raise RuntimeError(f"Refusing symlink: {path}")
        if path.is_file() and permitted(rel):
            copy_file(path, dest / rel)


def prepare(repo, out, template=TEMPLATE):
    repo, out = repo.resolve(), out.resolve()
    if out.exists() or repo == out or repo in out.parents:
        raise RuntimeError("Choose a new release directory outside the repository.")
    required = (
        "backend/app/core/auth_policy.py",
        "backend/app/api/v1/endpoints/user_admin.py",
        "backend/alembic/versions/e142a0c57003_user_roles.py",
        "frontend/src/features/settings/UserManagementPage.tsx",
    )
    for rel in required:
        if not (repo / rel).is_file():
            raise RuntimeError(f"Phase 14.2 source missing: {rel}")
    out.mkdir(parents=True)
    try:
        b, f = out / "build/backend", out / "build/frontend"
        transfer = out / "transfer"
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
        for family in ("NotoLoopedThai", "NotoSans"):
            for weight in ("Regular", "Bold"):
                if not (b / "app/assets/fonts" / f"{family}-{weight}.ttf").is_file():
                    raise RuntimeError("Required PDF fonts missing.")
        copy_tree(
            repo / "backend/alembic",
            b / "alembic",
            lambda p: p.suffix in {".py", ".mako", ".md"} or p.name == "README",
        )
        copy_file(repo / "backend/scripts/manage_auth.py", b / "scripts/manage_auth.py")
        copy_file(
            template / "bootstrap_reference.py", b / "scripts/bootstrap_reference.py"
        )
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

        def allowed(p):
            return p.suffix.lower() in SOURCE and not p.name.startswith("company-logo")

        copy_tree(repo / "frontend/src", f / "src", allowed)
        if (repo / "frontend/public").is_dir():
            copy_tree(repo / "frontend/public", f / "public", allowed)
        api = f / "src/services/api.ts"
        source = api.read_text(encoding="utf-8-sig")
        source, n = re.subn(
            r'import\.meta\.env\.VITE_API_BASE_URL\s*\|\|\s*"http://127\.0\.0\.1:8000/api/v1"',
            '"/api/v1"',
            source,
        )
        if n != 1:
            raise RuntimeError("Review API client origin before release.")
        api.write_text(source, encoding="utf-8")
        for dest, name in (
            (b / "Dockerfile", "Dockerfile.backend"),
            (f / "Dockerfile", "Dockerfile.frontend"),
            (f / "Caddyfile", "Caddyfile"),
            (transfer / "compose.yaml", "compose.yaml"),
            (transfer / "initialize.py", "initialize.py"),
            (transfer / "SERVER_SETUP.md", "SERVER_SETUP.md"),
        ):
            copy_file(template / name, dest)
        print("Prepared release sources:", out)
        print("No database, company assets, .env or demo scripts copied.")
    except BaseException:
        shutil.rmtree(out)
        raise


def run(args, **kwargs):
    return subprocess.run(["docker", *args], check=True, **kwargs)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(out):
    out = out.resolve()
    transfer = out / "transfer"
    tar = transfer / "ptbiz-images.tar"
    manifest = transfer / "release.json"
    if manifest.exists() or tar.exists() or (transfer / ".env").exists():
        raise RuntimeError(
            "Existing release archive or deployment. Choose a new folder."
        )
    for service, tag in zip(("backend", "gateway"), IMAGES[:2], strict=True):
        folder = out / "build" / ("frontend" if service == "gateway" else service)
        run(["build", "--platform", "linux/amd64", "--tag", tag, str(folder)])
    run(["pull", "--platform", "linux/amd64", "postgres:17"])
    run(["tag", "postgres:17", IMAGES[2]])
    ids = {}
    for tag in IMAGES:
        data = run(["image", "inspect", tag], capture_output=True, text=True)
        image = json.loads(data.stdout)[0]
        if image["Os"] != "linux" or image["Architecture"] != "amd64":
            raise RuntimeError("Unexpected image architecture.")
        ids[tag] = image["Id"]
    partial = tar.with_suffix(".partial")
    if partial.exists():
        raise RuntimeError("Partial archive exists; review before retrying.")
    run(["image", "save", "--platform", "linux/amd64", "-o", str(partial), *IMAGES])
    sha = digest(partial)
    partial.rename(tar)
    manifest.write_text(
        json.dumps(
            {
                "release": "r15-1",
                "alembic_head": HEAD,
                "platform": "linux/amd64",
                "images": ids,
                "sha256": sha,
                "bytes": tar.stat().st_size,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("Release ready:", transfer)
    print("Archive SHA256:", sha)
    print("Transfer ONLY this folder. No database initialized.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    if args.build:
        build(args.out)
    else:
        prepare(args.repo, args.out)
