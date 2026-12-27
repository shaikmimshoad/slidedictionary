"""Slide Dictionary safe GitHub auto-updater.

Checks ``version.json`` on the configured GitHub repository/branch before
launching the app. Whenever a strictly higher integer ``build`` number is
published on GitHub, it downloads the repository archive over HTTPS, extracts
it into a staging folder with strict path-confinement checks, backs up replaced
files, preserves all local user data/tools/models/virtualenvs, and applies the
update atomically with automatic rollback on failure.

Because ``build`` must be strictly higher than the local ``version.json``, an
older commit on GitHub can never accidentally downgrade a newer local install.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

ALLOWED_GITHUB_HOSTS = frozenset({
    "raw.githubusercontent.com",
    "api.github.com",
    "codeload.github.com",
    "github.com",
})

# Paths relative to the app root that must NEVER be overwritten or deleted by an update.
PROTECTED_TOP_LEVEL = frozenset({
    ".venv",
    "venv",
    "tools",
    "models",
    "model",
    "model_bn",
    "model_bn.zip",
    "models_config.json",
    "user_data",
    "data",
    "backups",
    ".git",
    ".sd_update_backup",
    ".sd_update_state.json",
    ".sd_update.log",
    ".env",
    "office_tools_config.json",
})

PROTECTED_SUFFIXES = (".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".log")

MAX_ARCHIVE_BYTES = 120 * 1024 * 1024  # 120 MB safety ceiling
MAX_MEMBER_COUNT = 5000
MAX_UNCOMPRESSED_BYTES = 350 * 1024 * 1024  # 350 MB zip-bomb ceiling
CONNECT_TIMEOUT_SEC = 6
DOWNLOAD_TIMEOUT_SEC = 45


def _log(app_root: Path, message: str) -> None:
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{stamp}] {message}\n"
    try:
        with open(app_root / ".sd_update.log", "a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        pass


def _validate_github_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Blocked non-HTTPS update URL: {url}")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_GITHUB_HOSTS:
        raise ValueError(f"Blocked untrusted update host: {host}")
    return url


def _is_valid_repo_slug(repo: str) -> bool:
    parts = repo.strip().split("/")
    if len(parts) != 2:
        return False
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.")
    return all(part and set(part) <= allowed and ".." not in part for part in parts)


def _is_valid_branch(branch: str) -> bool:
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_./")
    return bool(branch) and set(branch) <= allowed and ".." not in branch and not branch.startswith("/")


def _load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _is_protected(rel_posix: str) -> bool:
    norm = rel_posix.replace("\\", "/").lstrip("/")
    if not norm:
        return True
    parts = norm.split("/")
    top = parts[0]
    if top in PROTECTED_TOP_LEVEL:
        return True
    lower = norm.lower()
    if lower.endswith(PROTECTED_SUFFIXES):
        return True
    # Protect nested virtualenvs or user config inside translation_engine/
    if ".venv" in parts or "__pycache__" in parts or "node_modules" in parts:
        return True
    if norm in ("translation_engine/office_tools_config.json", "translation_engine/models_config.json", "translation_engine/.env"):
        return True
    return False


def _http_get_bytes(url: str, timeout: int, max_bytes: int) -> bytes:
    _validate_github_url(url)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "SlideDictionary-AutoUpdater/1.0",
            "Cache-Control": "no-cache",
        },
    )

    class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req_obj, fp, code, msg, headers, newurl):
            _validate_github_url(newurl)
            return super().redirect_request(req_obj, fp, code, msg, headers, newurl)

    opener = urllib.request.build_opener(_SafeRedirectHandler())
    with opener.open(req, timeout=timeout) as resp:
        chunks: list[bytes] = []
        total = 0
        while True:
            buf = resp.read(65536)
            if not buf:
                break
            total += len(buf)
            if total > max_bytes:
                raise RuntimeError(f"Update download exceeded safety limit ({max_bytes} bytes).")
            chunks.append(buf)
        return b"".join(chunks)


def _safe_extract_repo_zip(zip_bytes: bytes, stage_dir: Path) -> Path:
    if not zip_bytes.startswith(b"PK\x03\x04"):
        raise RuntimeError("Downloaded update is not a valid ZIP archive.")

    stage_root = stage_dir.resolve()
    total_uncompressed = 0
    top_dirs: set[str] = set()

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        infos = zf.infolist()
        if len(infos) > MAX_MEMBER_COUNT:
            raise RuntimeError("Update archive contains too many files.")
        for info in infos:
            name = info.filename.replace("\\", "/")
            if not name or name.startswith("/") or ".." in name.split("/"):
                raise RuntimeError(f"Unsafe path blocked in update archive: {name}")
            # Block symlinks inside zip
            unix_mode = (info.external_attr >> 16) & 0o170000
            if unix_mode == 0o120000:
                raise RuntimeError(f"Symlink blocked in update archive: {name}")
            total_uncompressed += info.file_size
            if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
                raise RuntimeError("Update archive exceeded uncompressed size limit.")
            top_dirs.add(name.split("/", 1)[0])

            target = (stage_root / name).resolve()
            if target != stage_root and not str(target).startswith(str(stage_root) + os.sep):
                raise RuntimeError(f"Path traversal blocked in update archive: {name}")

            if info.is_dir() or name.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)

    if len(top_dirs) == 1:
        sole = stage_root / next(iter(top_dirs))
        if sole.is_dir():
            return sole
    return stage_root


def check_remote_version(app_root: Path) -> dict[str, Any]:
    """Check GitHub for a newer build without modifying any local files."""
    local = _load_json(app_root / "version.json")
    repo = str(local.get("repo") or "shaikmimshoad/slidedictionary").strip()
    branch = str(local.get("branch") or "main").strip()
    local_build = int(local.get("build") or 0)
    local_version = str(local.get("version") or "0.0.0")

    if not local.get("enabled", True):
        return {"ok": True, "update_available": False, "reason": "Auto-update disabled.", "local_build": local_build, "local_version": local_version}
    if not _is_valid_repo_slug(repo) or not _is_valid_branch(branch):
        return {"ok": False, "update_available": False, "reason": "Invalid repo/branch in version.json.", "local_build": local_build, "local_version": local_version}

    manifest_url = f"https://raw.githubusercontent.com/{repo}/{branch}/version.json?t={int(time.time())}"
    raw = _http_get_bytes(manifest_url, timeout=CONNECT_TIMEOUT_SEC, max_bytes=64 * 1024)
    remote = json.loads(raw.decode("utf-8"))
    remote_build = int(remote.get("build") or 0)
    remote_version = str(remote.get("version") or local_version)
    return {
        "ok": True,
        "repo": repo,
        "branch": branch,
        "local_version": local_version,
        "local_build": local_build,
        "remote_version": remote_version,
        "remote_build": remote_build,
        "update_available": remote_build > local_build,
        "notes": str(remote.get("notes") or ""),
    }


def apply_update(
    app_root: Path,
    info: dict[str, Any],
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Download, verify, back up, and atomically apply a GitHub branch update."""
    repo = str(info["repo"])
    branch = str(info["branch"])
    remote_build = int(info["remote_build"])
    remote_version = str(info["remote_version"])
    if not _is_valid_repo_slug(repo) or not _is_valid_branch(branch):
        raise ValueError("Invalid update repository configuration.")

    if progress:
        progress(f"Downloading Slide Dictionary v{remote_version} (build {remote_build}) from GitHub...")
    _log(app_root, f"Downloading update v{remote_version} (build {remote_build}) from {repo}@{branch}")

    zip_url = f"https://codeload.github.com/{repo}/zip/refs/heads/{branch}"
    zip_bytes = _http_get_bytes(zip_url, timeout=DOWNLOAD_TIMEOUT_SEC, max_bytes=MAX_ARCHIVE_BYTES)
    digest = hashlib.sha256(zip_bytes).hexdigest()

    stage_dir = Path(tempfile.mkdtemp(prefix="sd_update_stage_"))
    backup_dir = app_root / ".sd_update_backup"
    replaced: list[tuple[Path, Path | None]] = []

    try:
        src_root = _safe_extract_repo_zip(zip_bytes, stage_dir)

        # Sanity check: make sure extracted repo looks like Slide Dictionary
        if not (src_root / "app.py").is_file() or not (src_root / "version.json").is_file():
            raise RuntimeError("Downloaded archive is missing app.py or version.json — update cancelled.")

        remote_manifest = _load_json(src_root / "version.json")
        if int(remote_manifest.get("build") or 0) <= int(info.get("local_build") or 0):
            raise RuntimeError("Remote build is not newer than local build — skipping.")

        # Fresh backup directory for rollback
        if backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)
        backup_dir.mkdir(parents=True, exist_ok=True)

        app_resolved = app_root.resolve()
        updated_count = 0
        for fp in src_root.rglob("*"):
            if not fp.is_file():
                continue
            rel = fp.relative_to(src_root).as_posix()
            if _is_protected(rel):
                continue

            dst = (app_resolved / rel).resolve()
            if not str(dst).startswith(str(app_resolved) + os.sep):
                continue

            # Back up existing file before replacing
            backup_fp: Path | None = None
            if dst.exists():
                backup_fp = backup_dir / rel
                backup_fp.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, backup_fp)

            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp_dst = dst.with_name(dst.name + ".sd_tmp")
            shutil.copy2(fp, tmp_dst)
            os.replace(tmp_dst, dst)
            replaced.append((dst, backup_fp))
            updated_count += 1

        state = {
            "version": remote_version,
            "build": remote_build,
            "repo": repo,
            "branch": branch,
            "sha256": digest,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "files_updated": updated_count,
        }
        (app_root / ".sd_update_state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        _log(app_root, f"Update complete: v{remote_version} (build {remote_build}), {updated_count} files updated.")
        if progress:
            progress(f"Updated to v{remote_version} (build {remote_build}) — {updated_count} files refreshed.")
        return {"ok": True, "updated": True, **state}

    except Exception as exc:
        _log(app_root, f"Update failed — rolling back {len(replaced)} files: {exc}")
        for dst, backup_fp in reversed(replaced):
            try:
                if backup_fp is not None and backup_fp.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(backup_fp, dst)
                elif dst.exists():
                    dst.unlink()
            except Exception:
                pass
        raise
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)


def auto_update_on_launch(app_root: Path | None = None) -> dict[str, Any]:
    """Safe launch hook called before importing slidedictionary. Never crashes startup."""
    if getattr(sys, "frozen", False):
        return {"ok": True, "updated": False, "reason": "Running as packaged executable."}
    if os.environ.get("SLIDEDICT_AUTO_UPDATE", "1").strip() == "0":
        return {"ok": True, "updated": False, "reason": "Disabled via SLIDEDICT_AUTO_UPDATE=0."}
    root = (app_root or Path(__file__).resolve().parent).resolve()
    local = _load_json(root / "version.json")
    if not local.get("auto_apply", True):
        return {"ok": True, "updated": False, "reason": "auto_apply is false."}
    try:
        info = check_remote_version(root)
        if not info.get("ok") or not info.get("update_available"):
            _log(root, f"Up to date (build {info.get('local_build')}, remote {info.get('remote_build')}).")
            return {"ok": True, "updated": False, **info}
        return apply_update(root, info, progress=lambda msg: print(f"[AutoUpdate] {msg}", flush=True))
    except urllib.error.HTTPError as exc:
        # 404 simply means version.json hasn't been pushed to GitHub yet — launch silently
        _log(root, f"Update check skipped (HTTP {exc.code}).")
        return {"ok": True, "updated": False, "reason": f"HTTP {exc.code}"}
    except Exception as exc:
        _log(root, f"Update check skipped: {exc}")
        return {"ok": True, "updated": False, "reason": str(exc)}


if __name__ == "__main__":
    res = auto_update_on_launch()
    print(json.dumps(res, indent=2))
