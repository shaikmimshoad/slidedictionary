"""Portable LibreOffice and optional Tesseract discovery + subprocess helpers.

Works seamlessly offline on Windows whether run as Python scripts or packaged with PyInstaller.
Captions strictly under images DO NOT require Tesseract at all.
Tesseract is strictly optional and only used when the user explicitly enables OCR
for text baked *inside* raster diagram images.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
CONFIG_FILE = APP_DIR / "tools_config.json"

# Default paths provided by the user for portable tools (checked after local tools/ folder)
DEFAULT_LIBREOFFICE_HINTS = [
    r"C:\Users\shoad\Downloads\SlideDiction(4\SlideDiction\tools\LibreOfficePortable\LibreOfficePortable\App\libreoffice\program\soffice.exe",
    r"C:\Users\shoad\Downloads\SlideDiction(4\SlideDiction\tools\LibreOfficePortable\LibreOfficePortable\LibreOfficePortable.exe",
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]

DEFAULT_TESSERACT_HINTS = [
    r"C:\Users\shoad\Downloads\SlideDiction(4\SlideDiction\tools\tesseract\tesseract.exe",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


def _load_config() -> dict[str, str]:
    if CONFIG_FILE.is_file():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_config(libreoffice_path: str = "", tesseract_path: str = "") -> None:
    data = _load_config()
    if libreoffice_path:
        data["libreoffice_path"] = libreoffice_path
    if tesseract_path:
        data["tesseract_path"] = tesseract_path
    CONFIG_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _resolve_soffice_from_launcher(candidate: Path) -> Path | None:
    """If pointed at LibreOfficePortable.exe or its folder, prefer App/libreoffice/program/soffice.exe."""
    if candidate.is_dir():
        for rel in (
            Path("App/libreoffice/program/soffice.exe"),
            Path("LibreOfficePortable/App/libreoffice/program/soffice.exe"),
            Path("program/soffice.exe"),
            Path("LibreOfficePortable.exe"),
        ):
            p = candidate / rel
            if p.is_file():
                return p
        return None
    if candidate.name.lower() == "libreofficeportable.exe":
        direct = candidate.parent / "App" / "libreoffice" / "program" / "soffice.exe"
        if direct.is_file():
            return direct
    return candidate if candidate.is_file() else None


def find_libreoffice(explicit_path: str | None = None) -> Path | None:
    candidates: list[str] = []
    if explicit_path:
        candidates.append(explicit_path)
    env_val = os.environ.get("PPTBUDDY_LIBREOFFICE")
    if env_val:
        candidates.append(env_val)
    cfg = _load_config()
    if cfg.get("libreoffice_path"):
        candidates.append(cfg["libreoffice_path"])

    # Local bundled tools folder next to script/exe
    for root in (APP_DIR, APP_DIR.parent, BASE_DIR):
        candidates.extend([
            str(root / "tools" / "LibreOfficePortable" / "LibreOfficePortable" / "App" / "libreoffice" / "program" / "soffice.exe"),
            str(root / "tools" / "LibreOfficePortable" / "App" / "libreoffice" / "program" / "soffice.exe"),
            str(root / "tools" / "LibreOfficePortable" / "LibreOfficePortable" / "LibreOfficePortable.exe"),
            str(root / "tools" / "LibreOfficePortable" / "LibreOfficePortable.exe"),
        ])

    candidates.extend(DEFAULT_LIBREOFFICE_HINTS)

    for raw in candidates:
        resolved = _resolve_soffice_from_launcher(Path(raw))
        if resolved is not None:
            return resolved

    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def find_tesseract(explicit_path: str | None = None) -> Path | None:
    candidates: list[str] = []
    if explicit_path:
        candidates.append(explicit_path)
    env_val = os.environ.get("PPTBUDDY_TESSERACT")
    if env_val:
        candidates.append(env_val)
    cfg = _load_config()
    if cfg.get("tesseract_path"):
        candidates.append(cfg["tesseract_path"])

    for root in (APP_DIR, APP_DIR.parent, BASE_DIR):
        candidates.append(str(root / "tools" / "tesseract" / "tesseract.exe"))

    candidates.extend(DEFAULT_TESSERACT_HINTS)

    for raw in candidates:
        p = Path(raw)
        if p.is_file():
            return p
        if p.is_dir() and (p / "tesseract.exe").is_file():
            return p / "tesseract.exe"

    found = shutil.which("tesseract")
    return Path(found) if found else None


def _subprocess_kwargs() -> dict:
    kw: dict = {}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kw


def convert_presentation_to_pdf(
    src_path: Path,
    out_dir: Path | None = None,
    libreoffice_path: str | None = None,
    progress: Callable[[str], None] = print,
    timeout_sec: int = 180,
) -> Path:
    """Convert a .ppt or .pptx file to PDF headlessly using portable LibreOffice."""
    src_path = Path(src_path).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(f"Presentation not found: {src_path}")

    office = find_libreoffice(libreoffice_path)
    if office is None:
        raise RuntimeError(
            "LibreOffice Portable not found. Place it in tools\\LibreOfficePortable\\ or "
            "pass --libreoffice <path-to-soffice.exe>."
        )

    target_dir = Path(out_dir or tempfile.mkdtemp(prefix="pptbuddy_lo_")).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    expected_pdf = target_dir / f"{src_path.stem}.pdf"
    if expected_pdf.exists():
        expected_pdf.unlink()

    # Dedicated temp user profile prevents lock collisions with any open LibreOffice instance
    profile_dir = Path(tempfile.mkdtemp(prefix="pptbuddy_lo_profile_")).resolve()
    profile_uri = profile_dir.as_uri()

    cmd = [
        str(office),
        "--headless",
        "--norestore",
        "--nolockcheck",
        "--nodefault",
        f"-env:UserInstallation={profile_uri}",
        "--convert-to",
        "pdf",
        "--outdir",
        str(target_dir),
        str(src_path),
    ]
    progress(f"Converting {src_path.name} to PDF via LibreOffice ({office.name})...")

    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout_sec,
            **_subprocess_kwargs(),
        )
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)

    if not expected_pdf.is_file():
        # PortableApps launcher occasionally writes to the same directory with a slightly different stem
        pdfs = sorted(target_dir.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
        if pdfs:
            expected_pdf = pdfs[0]
        else:
            err = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(
                f"LibreOffice failed to convert {src_path.name} to PDF. {err[:400]}"
            )
    return expected_pdf


def ocr_image_bytes(
    image_bytes: bytes,
    tesseract_path: str | None = None,
    lang: str = "eng",
    timeout_sec: int = 45,
    omp_threads: int = 1,
) -> str:
    """Optional OCR helper for text baked *inside* a raster diagram image.

    Returns extracted plain text, or raises RuntimeError if Tesseract is not available.
    """
    tess = find_tesseract(tesseract_path)
    if tess is None:
        raise RuntimeError(
            "Tesseract not found. OCR is optional; captions under images work without it."
        )

    env = os.environ.copy()
    # Prevent Tesseract OpenMP from pegging every CPU core on small diagram crops
    env["OMP_THREAD_LIMIT"] = str(max(1, int(omp_threads)))
    tessdata_dir = tess.parent / "tessdata"
    if tessdata_dir.is_dir():
        env["TESSDATA_PREFIX"] = str(tessdata_dir)

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp.write(image_bytes)
        tmp_path = Path(tmp.name)

    try:
        proc = subprocess.run(
            [str(tess), str(tmp_path), "stdout", "-l", lang, "--psm", "6"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout_sec,
            **_subprocess_kwargs(),
        )
        if proc.returncode != 0:
            return ""
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        return " ".join(lines)
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass


def ocr_image_lines_tsv(
    image_bytes: bytes,
    tesseract_path: str | None = None,
    lang: str = "eng",
    min_conf: float = 45.0,
    timeout_sec: int = 45,
    omp_threads: int = 1,
) -> list[dict]:
    """Extract diagram text labels WITH pixel bounding boxes via Tesseract TSV output.

    Uses --psm 11 (sparse text) so scattered labels inside flowcharts, arrows, and boxes
    are detected accurately. Returns a list of dicts:
        {"text": str, "bbox_px": (x0, y0, x1, y1), "conf": float}
    """
    import re

    tess = find_tesseract(tesseract_path)
    if tess is None:
        return []

    env = os.environ.copy()
    # Keep Tesseract cool and quiet on laptops
    env["OMP_THREAD_LIMIT"] = str(max(1, int(omp_threads)))
    tessdata_dir = tess.parent / "tessdata"
    if tessdata_dir.is_dir():
        env["TESSDATA_PREFIX"] = str(tessdata_dir)

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp.write(image_bytes)
        tmp_path = Path(tmp.name)

    try:
        proc = subprocess.run(
            [str(tess), str(tmp_path), "stdout", "-l", lang, "--psm", "11", "tsv"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout_sec,
            **_subprocess_kwargs(),
        )
        if proc.returncode != 0 or not proc.stdout:
            return []

        rows = proc.stdout.splitlines()
        if len(rows) < 2:
            return []

        # Collect confident word tokens
        words: list[dict] = []
        for line in rows[1:]:
            parts = line.split("\t")
            if len(parts) < 12:
                continue
            try:
                level = int(parts[0])
                conf = float(parts[10])
                left = int(parts[6])
                top = int(parts[7])
                width = int(parts[8])
                height = int(parts[9])
            except ValueError:
                continue
            if level != 5 or conf < min_conf or width <= 2 or height <= 5:
                continue
            txt = parts[11].strip()
            txt = re.sub(r"^[^A-Za-z0-9(]+|[^A-Za-z0-9).?!:/]+$", "", txt)
            if not txt:
                continue
            words.append(
                {
                    "text": txt,
                    "x0": left,
                    "y0": top,
                    "x1": left + width,
                    "y1": top + height,
                    "h": height,
                    "conf": conf,
                    "line_key": (parts[2], parts[3], parts[4]),
                }
            )

        if not words:
            return []

        # Group words on the same horizontal row, splitting if there is a wide diagram gap
        words.sort(key=lambda w: (w["y0"], w["x0"]))
        groups: list[list[dict]] = []
        for w in words:
            placed = False
            wy_mid = (w["y0"] + w["y1"]) / 2
            for grp in groups:
                last = grp[-1]
                gy_mid = (last["y0"] + last["y1"]) / 2
                avg_h = sum(x["h"] for x in grp) / len(grp)
                same_row = abs(wy_mid - gy_mid) <= max(6.0, avg_h * 0.55)
                if not same_row:
                    continue
                gap = w["x0"] - last["x1"]
                # Keep tightly spaced phrase words together, split separate flowchart nodes
                max_gap = max(14.0, avg_h * 1.15)
                if -4 <= gap <= max_gap and w["x0"] >= last["x0"]:
                    grp.append(w)
                    placed = True
                    break
            if not placed:
                groups.append([w])

        labels: list[dict] = []
        for grp in groups:
            grp.sort(key=lambda x: x["x0"])
            text = " ".join(x["text"] for x in grp).strip()
            # Keep only real readable English labels (at least one 2+ letter word)
            if not re.search(r"[A-Za-z]{2,}", text):
                continue
            x0 = min(x["x0"] for x in grp)
            y0 = min(x["y0"] for x in grp)
            x1 = max(x["x1"] for x in grp)
            y1 = max(x["y1"] for x in grp)
            avg_conf = sum(x["conf"] for x in grp) / len(grp)
            labels.append(
                {
                    "text": text,
                    "bbox_px": (x0, y0, x1, y1),
                    "conf": round(avg_conf, 1),
                }
            )
        return labels
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass

