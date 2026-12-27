"""One-click health & readiness checker for Slide Dictionary.

Verifies Python dependencies, bundled Bengali fonts, Tesseract OCR, LibreOffice
(for .ppt/.pptx conversion), offline translation model folders, auto-update
config, and the full AGPL-3.0 LICENSE text.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "translation_engine"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

REQUIRED_PACKAGES = [
    ("PySide6", "Desktop UI"),
    ("fitz", "PyMuPDF PDF engine"),
    ("pypdf", "PDF reader/writer"),
    ("ctranslate2", "Offline translation engine"),
    ("sentencepiece", "Tokenizer"),
    ("sacremoses", "IndicTrans2 pre-tokenizer"),
    ("PIL", "Pillow image processing"),
    ("numpy", "Image analysis"),
    ("pytesseract", "OCR wrapper"),
    ("pptx", "python-pptx"),
    ("fontTools", "Font metrics"),
    ("lxml", "XML processing"),
]


def status(ok: bool, label: str, detail: str) -> bool:
    tag = "OK  " if ok else "WARN"
    print(f"[{tag}] {label}: {detail}")
    return ok


def main() -> int:
    print("=== Slide Dictionary Health Check ===")
    issues = 0
    for mod, desc in REQUIRED_PACKAGES:
        found = importlib.util.find_spec(mod) is not None
        if not status(found, f"Python: {mod}", desc if found else f"Missing ({desc})"):
            issues += 1

    for fname in ("HindSiliguri-Regular.ttf", "HindSiliguri-Bold.ttf"):
        fp = ENGINE / "fonts" / fname
        if not status(fp.is_file(), f"Font: {fname}", str(fp) if fp.is_file() else "Missing"):
            issues += 1

    try:
        import office_tools as ot
        tess = ot.find_tesseract()
        status(tess is not None, "Tesseract OCR", str(tess) if tess else "Not found (needed for image/diagram OCR)")
        lo = ot.find_libreoffice()
        ppt = ot.find_powerpoint() if lo is None else None
        if lo is not None:
            status(True, "PPT/PPTX Converter (LibreOffice)", str(lo))
        elif ppt is not None:
            status(True, "PPT/PPTX Converter (Microsoft PowerPoint fallback)", str(ppt))
        else:
            status(False, "PPT/PPTX Converter", "Neither LibreOffice nor PowerPoint found (optional — PDF works without it)")
    except Exception as exc:
        status(False, "office_tools", str(exc))

    home = Path.home() / ".slidedictionary"
    bn_hits = [p for p in (ROOT / "model_bn", ENGINE / "model_bn", home / "model_bn") if (p / "model.bin").is_file()]
    indic_hits = [p for p in (ROOT / "model", ENGINE / "model", home / "model") if (p / "model.SRC").is_file()]
    status(bool(bn_hits), "Offline Bengali Model (opus-mt-en-to-bn)", str(bn_hits[0]) if bn_hits else "Not saved locally yet — run backup_bn_model.bat once to save permanent copy")
    status(bool(indic_hits), "Optional Non-Bengali Model (IndicTrans2)", str(indic_hits[0]) if indic_hits else "Not cached yet (downloads on first Translate click)")

    lic = ROOT / "LICENSE"
    lic_ok = lic.is_file() and "GNU AFFERO GENERAL PUBLIC LICENSE" in lic.read_text(encoding="utf-8", errors="ignore")
    status(lic_ok, "LICENSE (full AGPL-3.0)", f"{lic.stat().st_size} bytes" if lic_ok else "Missing full AGPL-3.0 text")
    vfile = ROOT / "version.json"
    if vfile.is_file():
        vdata = json.loads(vfile.read_text(encoding="utf-8"))
        status(True, "GitHub Auto-Update", f"{vdata.get('repo')}@{vdata.get('branch')} (build {vdata.get('build')})")
    else:
        status(False, "GitHub Auto-Update", "Missing version.json")

    print(f"=== Done ({issues} required package issue(s)) ===")
    return 0 if issues == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
