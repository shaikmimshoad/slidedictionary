"""One-command helper to publish a Slide Dictionary update to GitHub.

Bumps ``build`` in ``version.json`` so all users' desktop apps automatically
detect, download, back up, and apply the new version on next launch.

Usage:
    python publish_update.py "Short note describing what changed"
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / "version.json"


def run(cmd: list[str], cwd: Path = ROOT) -> None:
    print(f"> {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, cwd=str(cwd))
    if proc.returncode != 0:
        raise SystemExit(proc.returncode)


def main() -> None:
    note = " ".join(sys.argv[1:]).strip() or "Slide Dictionary update"
    data = json.loads(VERSION_FILE.read_text(encoding="utf-8"))
    old_build = int(data.get("build") or 0)
    new_build = old_build + 1
    data["build"] = new_build
    data["notes"] = note
    VERSION_FILE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"Bumped version.json build: {old_build} -> {new_build}")

    # Rebuild web_ui/dist if npm is installed and web_ui/node_modules exists
    web_ui = ROOT / "web_ui"
    if (web_ui / "package.json").is_file() and (web_ui / "node_modules").is_dir() and shutil.which("npm"):
        run(["npm", "run", "build"], cwd=web_ui)

    if not (ROOT / ".git").is_dir():
        print("No .git folder found here. Upload the updated files (including version.json) to GitHub manually.")
        return

    run(["git", "add", "."])
    run(["git", "commit", "-m", f"Update build {new_build}: {note}"])
    run(["git", "push", "origin", str(data.get("branch") or "main")])
    print(f"Published build {new_build}! Users will auto-update on their next launch.")


if __name__ == "__main__":
    main()
