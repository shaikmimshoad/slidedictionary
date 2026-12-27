# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Slide Dictionary Contributors
# See LICENSE and THIRD_PARTY_NOTICES.md for full attribution and license terms.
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
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]

DEFAULT_TESSERACT_HINTS = [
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
    env_val = os.environ.get("SLIDEDICTIONARY_LIBREOFFICE")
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
    env_val = os.environ.get("SLIDEDICTIONARY_TESSERACT")
    if env_val:
        candidates.append(env_val)
    cfg = _load_config()
    if cfg.get("tesseract_path"):
        candidates.append(cfg["tesseract_path"])

    for root in (APP_DIR, APP_DIR.parent, BASE_DIR):
        candidates.extend([
            str(root / "tools" / "tesseract" / "tesseract.exe"),
            str(root / "tools" / "Tesseract-OCR" / "tesseract.exe"),
            str(root / "tesseract" / "tesseract.exe"),
            str(root / "Tesseract-OCR" / "tesseract.exe"),
        ])
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        candidates.append(str(Path(local_app) / "Programs" / "Tesseract-OCR" / "tesseract.exe"))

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



def find_powerpoint() -> Path | None:
    """Detect Microsoft PowerPoint on Windows as a fallback .ppt/.pptx converter."""
    if os.name != "nt":
        return None
    try:
        import winreg
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\POWERPNT.EXE") as k:
                    val, _ = winreg.QueryValueEx(k, None)
                    if val:
                        p = Path(str(val).strip('"'))
                        if p.is_file():
                            return p
            except OSError:
                continue
    except Exception:
        pass
    for env_key in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        base = os.environ.get(env_key)
        if not base:
            continue
        for rel in (
            r"Microsoft Office\root\Office16\POWERPNT.EXE",
            r"Microsoft Office\Office16\POWERPNT.EXE",
            r"Microsoft Office\Office15\POWERPNT.EXE",
            r"Microsoft Office\Office14\POWERPNT.EXE",
        ):
            p = Path(base) / rel
            if p.is_file():
                return p
    return None


def _convert_with_powerpoint(
    src_path: Path,
    expected_pdf: Path,
    progress: Callable[[str], None],
    timeout_sec: int,
) -> Path:
    """Convert .ppt/.pptx to PDF via an existing Microsoft PowerPoint installation (Windows)."""
    progress(f"Converting {src_path.name} to PDF via Microsoft PowerPoint...")
    ps_script = (
        "$ErrorActionPreference = 'Stop'; "
        "$src = $env:SD_PPT_SRC; "
        "$dst = $env:SD_PPT_OUT; "
        "$ppt = $null; $pres = $null; "
        "try { "
        "$ppt = New-Object -ComObject PowerPoint.Application; "
        "$pres = $ppt.Presentations.Open($src, -1, 0, 0); "
        "$pres.SaveAs($dst, 32); "
        "} finally { "
        "if ($null -ne $pres) { try { $pres.Close() } catch {} [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($pres) } "
        "if ($null -ne $ppt) { try { $ppt.Quit() } catch {} [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($ppt) } "
        "[GC]::Collect(); [GC]::WaitForPendingFinalizers(); "
        "}"
    )
    env = os.environ.copy()
    env["SD_PPT_SRC"] = str(src_path)
    env["SD_PPT_OUT"] = str(expected_pdf)
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout_sec,
        env=env,
        **_subprocess_kwargs(),
    )
    if not expected_pdf.is_file() or expected_pdf.stat().st_size == 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(
            f"Microsoft PowerPoint could not convert {src_path.name} to PDF. {err[:400]}"
        )
    return expected_pdf


def convert_presentation_to_pdf(
    src_path: Path,
    out_dir: Path | None = None,
    libreoffice_path: str | None = None,
    progress: Callable[[str], None] = print,
    timeout_sec: int = 180,
) -> Path:
    """Convert a .ppt or .pptx file to PDF using LibreOffice (or Microsoft PowerPoint on Windows)."""
    src_path = Path(src_path).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(f"Presentation not found: {src_path}")

    target_dir = Path(out_dir or tempfile.mkdtemp(prefix="slidedictionary_lo_")).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    expected_pdf = target_dir / f"{src_path.stem}.pdf"
    if expected_pdf.exists():
        expected_pdf.unlink()

    office = find_libreoffice(libreoffice_path)
    if office is None:
        if find_powerpoint() is not None:
            return _convert_with_powerpoint(src_path, expected_pdf, progress, timeout_sec)
        raise RuntimeError(
            "Neither LibreOffice nor Microsoft PowerPoint was found. "
            "Install free LibreOffice (or place LibreOffice Portable in tools\\LibreOfficePortable\\), "
            "or save the presentation as a PDF and import the PDF instead."
        )

    # Dedicated temp user profile prevents lock collisions with any open LibreOffice instance
    profile_dir = Path(tempfile.mkdtemp(prefix="slidedictionary_lo_profile_")).resolve()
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


def _run_tsv_pass(
    tess: Path,
    png_bytes: bytes,
    lang: str,
    min_conf: float,
    timeout_sec: int,
    env: dict[str, str],
    scale_factor: float = 1.0,
) -> list[dict]:
    import re

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp.write(png_bytes)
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

        words: list[dict] = []
        inv = 1.0 / max(0.25, scale_factor)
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
                    "x0": left * inv,
                    "y0": top * inv,
                    "x1": (left + width) * inv,
                    "y1": (top + height) * inv,
                    "h": height * inv,
                    "conf": conf,
                }
            )
        if not words:
            return []

        words.sort(key=lambda w: (w["y0"], w["x0"]))
        groups: list[list[dict]] = []
        for w in words:
            placed = False
            wy_mid = (w["y0"] + w["y1"]) / 2
            for grp in groups:
                last = grp[-1]
                gy_mid = (last["y0"] + last["y1"]) / 2
                avg_h = sum(x["h"] for x in grp) / len(grp)
                if abs(wy_mid - gy_mid) > max(6.0, avg_h * 0.55):
                    continue
                gap = w["x0"] - last["x1"]
                if -4 <= gap <= max(14.0, avg_h * 1.15) and w["x0"] >= last["x0"]:
                    grp.append(w)
                    placed = True
                    break
            if not placed:
                groups.append([w])

        labels: list[dict] = []
        for grp in groups:
            grp.sort(key=lambda x: x["x0"])
            text = " ".join(x["text"] for x in grp).strip()
            if not re.search(r"[A-Za-z]{2,}", text):
                continue
            labels.append(
                {
                    "text": text,
                    "bbox_px": (
                        min(x["x0"] for x in grp),
                        min(x["y0"] for x in grp),
                        max(x["x1"] for x in grp),
                        max(x["y1"] for x in grp),
                    ),
                    "conf": round(sum(x["conf"] for x in grp) / len(grp), 1),
                }
            )
        return labels
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass


def _box_iou_px(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area_a = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / min(area_a, area_b)


def ocr_image_lines_tsv(
    image_bytes: bytes,
    tesseract_path: str | None = None,
    lang: str = "eng",
    min_conf: float = 45.0,
    timeout_sec: int = 45,
    omp_threads: int = 1,
) -> list[dict]:
    """Extract diagram text labels WITH pixel bounding boxes via multi-pass Tesseract TSV.

    Runs both normal contrast (dark text on light background) and inverted contrast
    (white text inside dark blue/red ovals & boxes), merges results with overlap dedup,
    and keeps tightly stacked 2-line box titles (e.g. 'Information' + 'Technology') together.
    """
    import io

    tess = find_tesseract(tesseract_path)
    if tess is None:
        return []

    env = os.environ.copy()
    env["OMP_THREAD_LIMIT"] = str(max(1, int(omp_threads)))
    tessdata_dir = tess.parent / "tessdata"
    if tessdata_dir.is_dir():
        env["TESSDATA_PREFIX"] = str(tessdata_dir)

    candidates: list[dict] = []
    # Pass 1: upscaled grayscale + gentle contrast for crisp dark text on light diagrams
    pil_ok = False
    try:
        from PIL import Image, ImageEnhance, ImageOps

        im = Image.open(io.BytesIO(image_bytes)).convert("L")
        scale = 2.0 if im.width < 900 else 1.0
        if scale > 1.0:
            im = im.resize((int(im.width * scale), int(im.height * scale)), Image.Resampling.LANCZOS)
        norm_im = ImageEnhance.Contrast(im).enhance(1.5)
        buf1 = io.BytesIO()
        norm_im.save(buf1, format="PNG")
        candidates.extend(
            _run_tsv_pass(tess, buf1.getvalue(), lang, min_conf, timeout_sec, env, scale_factor=scale)
        )
        # Pass 2: inverted high-contrast pass for white text inside colored ovals/dark boxes
        inv_im = ImageOps.invert(im)
        inv_im = ImageEnhance.Contrast(inv_im).enhance(2.2)
        buf2 = io.BytesIO()
        inv_im.save(buf2, format="PNG")
        candidates.extend(
            _run_tsv_pass(tess, buf2.getvalue(), lang, max(40.0, min_conf - 3.0), timeout_sec, env, scale_factor=scale)
        )
        pil_ok = True
    except Exception:
        pil_ok = False

    if not pil_ok:
        candidates.extend(_run_tsv_pass(tess, image_bytes, lang, min_conf, timeout_sec, env, scale_factor=1.0))

    if not candidates:
        return []

    # Deduplicate overlapping boxes keeping cleaner/higher-confidence label
    def _score(lbl: dict) -> float:
        alpha = sum(1 for c in lbl["text"] if c.isalpha())
        return lbl["conf"] + min(25.0, alpha * 1.1)

    candidates.sort(key=_score, reverse=True)
    merged: list[dict] = []
    for c in candidates:
        if any(_box_iou_px(c["bbox_px"], m["bbox_px"]) >= 0.45 for m in merged):
            continue
        merged.append(c)

    # Merge tightly stacked short lines sharing the same horizontal center (e.g. 'Information' + 'Technology')
    merged.sort(key=lambda l: (l["bbox_px"][1], l["bbox_px"][0]))
    final_labels: list[dict] = []
    for lbl in merged:
        x0, y0, x1, y1 = lbl["bbox_px"]
        h = max(4.0, y1 - y0)
        cx = (x0 + x1) / 2.0
        joined = False
        for prev in final_labels:
            px0, py0, px1, py1 = prev["bbox_px"]
            ph = max(4.0, py1 - py0)
            pcx = (px0 + px1) / 2.0
            vgap = y0 - py1
            if (
                -4.0 <= vgap <= max(8.0, min(h, ph) * 0.72)
                and abs(cx - pcx) <= max(18.0, max(x1 - x0, px1 - px0) * 0.35)
                and 0.65 <= (h / ph) <= 1.5
                and len(prev["text"].split()) <= 3
                and len(lbl["text"].split()) <= 3
            ):
                prev["text"] = f"{prev['text']} {lbl['text']}".strip()
                prev["bbox_px"] = (min(px0, x0), min(py0, y0), max(px1, x1), max(py1, y1))
                prev["conf"] = round((prev["conf"] + lbl["conf"]) / 2.0, 1)
                joined = True
                break
        if not joined:
            final_labels.append(
                {
                    "text": lbl["text"],
                    "bbox_px": (int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))),
                    "conf": lbl["conf"],
                }
            )
    # Normalize any joined boxes to ints
    for lbl in final_labels:
        bx0, by0, bx1, by1 = lbl["bbox_px"]
        lbl["bbox_px"] = (int(round(bx0)), int(round(by0)), int(round(bx1)), int(round(by1)))
    return final_labels
