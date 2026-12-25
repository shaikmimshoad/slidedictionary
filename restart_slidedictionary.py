#!/usr/bin/env python3
"""
Restart SlideDictionary fresh (clear app data + restart the app).

What this does:
  1. Stops running SlideDictionary / Slide Dictionary Fresh processes.
  2. Removes SlideDictionary app data/caches so the next launch is clean.
  3. Starts the app again (unless --no-start is given).

It does NOT delete the actual software/source code.
It does NOT delete NLLB translation model/tokenizer folders.

Usage (from this folder):
    python restart_slidedictionary.py
    python restart_slidedictionary.py --no-start   # only clear data, don't relaunch
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

APP_NAME = "Slide Dictionary"
HERE = Path(__file__).resolve().parent

# Where SlideDictionary stores user data/state.
APPDATA = Path(os.environ.get("APPDATA", str(Path.home() / ".local" / "share")))
LOCALAPPDATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".cache")))
DOWNLOADS = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Downloads"

# App roots to clean caches from (software itself is never deleted).
APP_ROOTS = [
    HERE,
    HERE / "translation_engine",
    Path(r"C:\Users\shoad\OneDrive\Documents\Default Project\Slide DictionaryFresh"),
    Path(r"E:\Slide Dictionary"),
]

# Names that must never be deleted (translation models / real assets).
PROTECTED_NAMES = {
    "models",
    "nllb-600m-ct2",
    "nllb-600m-tokenizer",
    "nllb-1.3b-ct2",
    "nllb-1.3b-tokenizer",
    "model.bin",
    "sentencepiece.bpe.model",
}


def _norm(p: Path) -> str:
    try:
        return str(p.resolve()).rstrip("\\/").lower()
    except OSError:
        return str(p).rstrip("\\/").lower()


def _is_protected(path: Path) -> bool:
    name = path.name.lower()
    if name in PROTECTED_NAMES or name.startswith("nllb-"):
        return True
    s = _norm(path)
    if "\\translation_engine\\models" in s or "/translation_engine/models" in s:
        return True
    return False


def remove(path: Path) -> bool:
    """Remove a file/dir safely. Returns True if removed."""
    try:
        p = Path(path)
        if not p.exists() and not p.is_symlink():
            return False
        if _is_protected(p):
            print(f"  [skip protected] {p}")
            return False
        if p.is_symlink() or p.is_file():
            p.unlink(missing_ok=True)
        else:
            shutil.rmtree(p, ignore_errors=True)
        # Confirm gone (best effort).
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)
        return not p.exists()
    except Exception as exc:
        print(f"  [warn] could not remove {path}: {exc}")
        return False


def remove_glob(base: Path, pattern: str) -> int:
    count = 0
    if not base.exists():
        return 0
    for p in sorted(base.glob(pattern), key=lambda x: str(x).lower()):
        if remove(p):
            print(f"  removed: {p}")
            count += 1
    return count


def kill_running_slidedictionary() -> None:
    """Best-effort stop of running SlideDictionary processes (Windows-focused)."""
    if os.name != "nt":
        # Non-Windows: try pkill pattern (best effort).
        for pat in ("slidedictionary", "slidediction", "app.py"):
            subprocess.run(["pkill", "-f", pat], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return

    # Kill by window title first (the app window is named "Slide Dictionary").
    for title in ("Slide Dictionary*", "SlideDictionary*"):
        subprocess.run(
            ["taskkill", "/F", "/T", "/FI", f"WINDOWTITLE eq {title}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    # Kill python processes whose command line references this app.
    # Uses PowerShell CIM so we only target slidediction/app.py, not every python.
    # Exclude this script's own PID so we don't kill ourselves.
    my_pid = os.getpid()
    ps = rf"""
$exclude = @({my_pid}, $PID)
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | ForEach-Object {{
  $cmd = [string]$_.CommandLine
  if (-not $cmd) {{ return }}
  if ($cmd -match 'restart_slidedictionary') {{ return }}
  $hit = ($cmd -match 'slidedictionary') -or ($cmd -match 'slidediction') -or ($cmd -match '\\app\.py') -or ($cmd -match 'Slide DictionaryFresh')
  if ($hit -and ($exclude -notcontains $_.ProcessId)) {{
    try {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }} catch {{}}
  }}
}}
"""
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # Give Windows a moment to release file handles.
    time.sleep(1.0)


def clear_app_data() -> int:
    removed = 0

    # Main user-data folders (this is where "all the information" lives).
    #   %APPDATA%\Slide Dictionary   (settings, logs, courses, inbox, ipc secret, caches, etc.)
    #   %LOCALAPPDATA%\Slide Dictionary*
    print("[1/3] Clearing app data folders...")
    removed += remove_glob(APPDATA, APP_NAME + "*")
    removed += remove_glob(LOCALAPPDATA, APP_NAME + "*")

    # Downloads created by the classroom extension flow.
    print("[2/3] Clearing SlideDictionary download folders...")
    removed += 1 if remove(DOWNLOADS / "Slide Dictionary Classroom") else 0
    removed += remove_glob(DOWNLOADS, "Slide Dictionary*")

    # Project-local caches (safe to delete; regenerated). Models are protected.
    print("[3/3] Clearing project caches...")
    seen: set[str] = set()
    for root in APP_ROOTS:
        try:
            root = root.resolve()
        except OSError:
            root = Path(root)
        key = _norm(root)
        if key in seen or not root.exists():
            continue
        seen.add(key)

        # Common cache dirs.
        for rel in [
            "__pycache__",
            ".pytest_cache",
            "translation_engine/__pycache__",
            "translation_engine/.pytest_cache",
            "classroom_extension/__pycache__",
        ]:
            target = root / rel
            if target.exists() and remove(target):
                print(f"  removed: {target}")
                removed += 1

        # Remove any __pycache__ under the root (but never touch models).
        for cache in root.rglob("__pycache__"):
            if _is_protected(cache):
                continue
            if remove(cache):
                print(f"  removed: {cache}")
                removed += 1

        # Translation cache DB/files (NOT models).
        tx_cache = root / "translation_engine" / "cache"
        if tx_cache.exists() and tx_cache.is_dir() and not _is_protected(tx_cache):
            for child in list(tx_cache.iterdir()):
                if remove(child):
                    print(f"  removed: {child}")
                    removed += 1
            # Leave an empty cache dir in place (harmless); remove if empty.
            try:
                tx_cache.rmdir()
                print(f"  removed: {tx_cache}")
                removed += 1
            except OSError:
                pass

    return removed


def start_app() -> None:
    app_py = HERE / "app.py"
    if not app_py.exists():
        raise FileNotFoundError(f"Cannot find app entry point: {app_py}")

    python = sys.executable or "python"
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

    print(f"Starting: {python} {app_py}")
    creationflags = 0
    # Detach on Windows so this script can exit cleanly.
    if os.name == "nt":
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
        subprocess.Popen(
            [python, str(app_py)],
            cwd=str(HERE),
            env=env,
            creationflags=creationflags,
            close_fds=True,
        )
    else:
        subprocess.Popen(
            [python, str(app_py)],
            cwd=str(HERE),
            env=env,
            start_new_session=True,
            close_fds=True,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Restart SlideDictionary fresh (clear data + relaunch).")
    parser.add_argument("--no-start", action="store_true", help="Only clear data; do not start the app.")
    parser.add_argument("--start-only", action="store_true", help="Only start the app; do not clear data.")
    args = parser.parse_args()

    print("=== SlideDictionary Restart ===")
    print(f"Workspace: {HERE}")

    if not args.start_only:
        print("\nStopping running SlideDictionary processes...")
        kill_running_slidedictionary()
        print("Clearing app information/caches...")
        removed = clear_app_data()
        print(f"\nReset complete. Removed {removed} item(s).")
        print("Actual software was NOT deleted. NLLB models were NOT deleted.")
    else:
        print("Skipping reset (--start-only).")

    if args.no_start:
        print("Not starting app (--no-start).")
        return 0

    print("\nLaunching SlideDictionary...")
    start_app()
    print("SlideDictionary launch requested. You can close this terminal.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
