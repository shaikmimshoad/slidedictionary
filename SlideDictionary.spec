# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Slide Dictionary (Windows GUI executable with logo.ico)."""
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve()
ENGINE = ROOT / "translation_engine"

datas = []

# Static app assets & legal notices
for rel in (
    "logo.ico",
    "logo256.png",
    "models_config.json",
    "version.json",
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    "PRIVACY.md",
    "english.html",
):
    p = ROOT / rel
    if p.is_file():
        datas.append((str(p), "."))

# Built React UI (loaded by QWebEngineView)
web_dist = ROOT / "web_ui" / "dist"
if web_dist.is_dir():
    datas.append((str(web_dist), "web_ui/dist"))

# Bundled Bengali fonts & glossary
fonts_dir = ENGINE / "fonts"
if fonts_dir.is_dir():
    datas.append((str(fonts_dir), "translation_engine/fonts"))
for rel in ("glossary.csv",):
    p = ENGINE / rel
    if p.is_file():
        datas.append((str(p), "translation_engine"))

# Optional offline tools/models bundled automatically when present
tess_dir = ROOT / "tools" / "tesseract"
if tess_dir.is_dir():
    datas.append((str(tess_dir), "tools/tesseract"))

model_bn_dir = ROOT / "model_bn"
if model_bn_dir.is_dir() and (model_bn_dir / "model.bin").is_file():
    datas.append((str(model_bn_dir), "model_bn"))

# Package data needed at runtime by translation & PDF libraries
for pkg in ("sacremoses", "sentencepiece", "ctranslate2"):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

hiddenimports = [
    "slidedictionary",
    "slidedictionary_translate",
    "office_tools",
    "pdf_layout_engine",
    "image_detector",
    "reader_panel",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebChannel",
    "pypdf",
    "fitz",
    "ctranslate2",
    "sentencepiece",
    "sacremoses",
    "pytesseract",
    "pptx",
    "fontTools",
    "lxml",
    "PIL",
    "numpy",
]

for pkg in ("ctranslate2", "sentencepiece", "sacremoses"):
    try:
        hiddenimports += collect_submodules(pkg)
    except Exception:
        pass

icon_path = str(ROOT / "logo.ico") if (ROOT / "logo.ico").is_file() else None

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT), str(ENGINE)],
    binaries=[],
    datas=datas,
    hiddenimports=sorted(set(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "pytest", "IPython"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SlideDictionary",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SlideDictionary",
)
