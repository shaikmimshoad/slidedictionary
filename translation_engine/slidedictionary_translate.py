# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Slide Dictionary Contributors
# See LICENSE and THIRD_PARTY_NOTICES.md for full attribution and license terms.
"""Slide Dictionary অফলাইন অনুবাদক (Upgraded with Smart Image + Under-Image Caption Detection & PPT/PPTX support)

Supports:
  - PDF (English) -> PDF (Bengali), layout preserved
  - PPT / PPTX (English) -> PDF (Bengali) via portable LibreOffice (optional)
  - PPTX native mode (--mode pptx-native) -> PPTX (Bengali), editable via python-pptx
  - Smart image detection (ignores slide backgrounds, title drop shadows, thin dividers)
  - Under-image caption detection & translation WITHOUT Tesseract
  - Optional Tesseract OCR (--ocr) for text baked *inside* raster diagram images
  - Instant --detect-only mode to test image + caption detection without downloading the AI model

Usage:
  python slidedictionary_translate.py                           (opens file picker)
  python slidedictionary_translate.py file.pdf --detect-only    (instant offline image/caption report)
  python slidedictionary_translate.py file.pdf --test           (layout test with sample Bengali text)
  python slidedictionary_translate.py deck.ppt --fast           (converts via LibreOffice + translates)
  python slidedictionary_translate.py deck.pptx --ocr           (also OCR text baked inside diagrams)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable

import pymupdf as fz

from image_detector import DetectedImage, DetectionConfig, PageDetection, analyze_pdf_pages
from office_tools import (
    convert_presentation_to_pdf,
    find_libreoffice,
    find_tesseract,
    ocr_image_bytes,
    ocr_image_lines_tsv,
)

HOME = Path.home() / ".slidedictionary"
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
BASE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
MODEL = "manasdutta04/indictrans2-en-indic-dist-200M-ct2"  # MIT
BENGALI_MODEL = "shhossain/opus-mt-en-to-bn"  # Apache-2.0, Bengali-only (converted to CTranslate2)
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/hindsiliguri/HindSiliguri-%s.ttf"  # OFL

# Bump when the translation model, preprocessing or cached payload format changes.
TRANSLATION_MEMORY_VERSION = "bn-opus-v3-ocr"

_MEMORY_DB_LOCK = threading.Lock()
_TRANSLATION_RUN_LOCK = threading.RLock()
_TRANSLATOR_REGISTRY_LOCK = threading.Lock()
_TRANSLATORS: dict[tuple[str, str], "Translator"] = {}

CREDITS = """
Slide Dictionary — Open-Source Credits & Licenses
License: GNU AGPL-3.0-or-later (allows commercial use, open-source sharing & ads)
Full notices: see LICENSE and THIRD_PARTY_NOTICES.md

Translation Models & AI Engines:
- IndicTrans2 (AI4Bharat, IIT Madras) — MIT License
  Gala et al., "IndicTrans2: Towards High-Quality and Accessible Machine
  Translation Models for all 22 Scheduled Indian Languages", TMLR 2023.
- CTranslate2 int8 IndicTrans2 (manasdutta04/indictrans2-en-indic-dist-200M-ct2) — MIT
- shhossain/opus-mt-en-to-bn (Bengali-only model) — Apache-2.0
- CTranslate2 (OpenNMT) — MIT License
- Transformers (Hugging Face) — Apache-2.0
- SentencePiece (Google LLC) — Apache-2.0
- huggingface_hub (Hugging Face, Inc.) — Apache-2.0

Desktop UI, PDF, Fonts, Slides & OCR:
- PyMuPDF / MuPDF (Artifex Software, Inc.) — AGPL-3.0 (or commercial dual license)
  Keep full source code open under AGPL-3.0 OR purchase a commercial license.
- PySide6 / Qt (The Qt Company) — LGPL-3.0 (dynamically linked)
- Hind Siliguri & Noto Fonts — SIL Open Font License 1.1 (OFL-1.1)
- LibreOffice Portable (optional, The Document Foundation) — MPL-2.0
- Tesseract OCR / pytesseract (optional) — Apache-2.0
- python-pptx (MIT), pypdf (BSD-3), pypdfium2 (Apache-2.0/BSD-3), Pillow (HPND)
- numpy (BSD-3), opencv-python-headless (Apache-2.0), fonttools (MIT), lxml (BSD-3)
- gTTS (MIT), pygame (LGPL-2.1), PyInstaller (GPL-2.0+ w/ Bootloader Exception)
"""

DEFAULT_GLOSSARY = """computer network,কম্পিউটার নেটওয়ার্ক
data communication,ডেটা কমিউনিকেশন
protocol,প্রোটোকল
server,সার্ভার
client,ক্লায়েন্ট
router,রাউটার
switch,সুইচ
hub,হাব
bridge,ব্রিজ
modem,মডেম
gateway,গেটওয়ে
repeater,রিপিটার
topology,টপোলজি
bus topology,বাস টপোলজি
star topology,স্টার টপোলজি
ring topology,রিং টপোলজি
mesh topology,মেশ টপোলজি
tree topology,ট্রি টপোলজি
hybrid topology,হাইব্রিড টপোলজি
transmission medium,ট্রান্সমিশন মাধ্যম
sender,প্রেরক
receiver,প্রাপক
message,মেসেজ
internet,ইন্টারনেট
intranet,ইন্ট্রানেট
extranet,এক্সট্রানেট
bandwidth,ব্যান্ডউইথ
firewall,ফায়ারওয়াল
database,ডেটাবেস
operating system,অপারেটিং সিস্টেম
software,সফটওয়্যার
hardware,হার্ডওয়্যার
algorithm,অ্যালগরিদম
data structure,ডেটা স্ট্রাকচার
memory,মেমোরি
processor,প্রসেসর
cpu,সিপিইউ
input device,ইনপুট ডিভাইস
output device,আউটপুট ডিভাইস
binary,বাইনারি
network,নেটওয়ার্ক
packet,প্যাকেট
ip address,আইপি অ্যাড্রেস
wireless,ওয়্যারলেস
fiber optic,ফাইবার অপটিক
coaxial cable,কোঅ্যাক্সিয়াল ক্যাবল
twisted pair,টুইস্টেড পেয়ার
simplex,সিমপ্লেক্স
half-duplex,হাফ-ডুপ্লেক্স
full-duplex,ফুল-ডুপ্লেক্স
"""

BULLET = re.compile(r"^\s*([•●▪■◦‣❖➢⮚✓–\-]|\d{1,2}[.)])\s*")

# Private-use / Symbol-font bullet glyphs that PyMuPDF extracts as non-standard
# codepoints. Normalize them to a regular bullet so they are recognised by
# BULLET above and preserved (not dropped or garbled) in the translated output.
BULLET_NORM = {
    "\uf0b7": "•",  # Wingdings/Symbol bullet (common in older PowerPoint decks)
    "\uf0a7": "•",
    "\uf0b6": "•",
}


def _norm_bullets(text: str) -> str:
    for k, v in BULLET_NORM.items():
        if k in text:
            text = text.replace(k, v)
    return text


class _NullStream:
    """Safe no-op stream when running under pythonw.exe or PyInstaller --windowed."""

    encoding = "utf-8"
    errors = "replace"

    def write(self, data: str | bytes) -> int:
        return len(data) if data is not None else 0

    def writelines(self, lines) -> None:
        pass

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False

    def readable(self) -> bool:
        return False

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return False


def _ensure_std_streams() -> None:
    if sys.stdout is None:
        sys.stdout = _NullStream()  # type: ignore[assignment]
    if sys.stderr is None:
        sys.stderr = _NullStream()  # type: ignore[assignment]
        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        os.environ.setdefault("TQDM_DISABLE", "1")


def fonts(progress: Callable[[str], None] = print) -> Path:
    """Prefer bundled local ./fonts/ first for 100% offline use, then ~/.slidedictionary/fonts/."""
    for local_dir in (
        APP_DIR / "fonts",
        BASE_DIR / "fonts",
        BASE_DIR / "translation_engine" / "fonts",
    ):
        if (local_dir / "HindSiliguri-Regular.ttf").is_file() and (local_dir / "HindSiliguri-Bold.ttf").is_file():
            return local_dir

    d = HOME / "fonts"
    d.mkdir(parents=True, exist_ok=True)
    for w in ("Regular", "Bold"):
        f = d / f"HindSiliguri-{w}.ttf"
        if not f.exists():
            progress(f"Downloading Bengali font ({f.name})...")
            tmp = f.with_suffix(".part")
            urllib.request.urlretrieve(FONT_URL % w, tmp)
            tmp.replace(f)
    return d


def skip(t: str) -> bool:
    """সংখ্যা, লিংক, ইমেইল, সূত্র, বাইনারি: অনুবাদ হবে না"""
    s = t.strip()
    if len(re.findall(r"[A-Za-z]{2,}", s)) == 0:
        return True
    if re.match(r"^(https?://|www\.)\S+$|^\S+@\S+$", s):
        return True
    words = re.findall(r"[A-Za-z]{3,}", s)
    return bool(re.search(r"[=∑∫√≤≥⊕∧∨¬→^]", s)) and len(words) < 4


def _has_repetition_loop(text: str) -> bool:
    """Detect runaway MT decoding loops like 'জাতীয় ব্যবস্থা' repeated 4+ times."""
    words = (text or "").split()
    if len(words) < 6:
        return False
    # Any single word or 2-4 word phrase repeated consecutively 3+ times
    for n in (1, 2, 3, 4):
        if len(words) < n * 3:
            continue
        for i in range(len(words) - n * 3 + 1):
            chunk = words[i : i + n]
            if words[i + n : i + 2 * n] == chunk and words[i + 2 * n : i + 3 * n] == chunk:
                return True
    # Any 2-word bigram accounting for > 40% of a long sentence (>= 14 words)
    if len(words) >= 14:
        from collections import Counter
        bigrams = [tuple(words[i : i + 2]) for i in range(len(words) - 1)]
        top_count = Counter(bigrams).most_common(1)[0][1]
        if top_count >= 5 and (top_count * 2) / len(words) >= 0.40:
            return True
    return False


def _dedup_repetition(text: str) -> str:
    """Collapse consecutive repeated 1-6 word n-grams emitted by MarianMT / IndicTrans2."""
    s = re.sub(r"\s+", " ", (text or "")).strip()
    if not s:
        return s
    # Clean immediate parenthetical repeats
    s = re.sub(r"(\([^()]{2,80}\))\s*\1+", r"\1", s)
    words = s.split()
    if len(words) < 4:
        return s
    changed = True
    passes = 0
    while changed and passes < 4:
        changed = False
        passes += 1
        out: list[str] = []
        i = 0
        while i < len(words):
            collapsed = False
            for n in range(min(6, (len(words) - i) // 2), 0, -1):
                chunk = words[i : i + n]
                j = i + n
                reps = 1
                while j + n <= len(words) and words[j : j + n] == chunk:
                    j += n
                    reps += 1
                if reps >= 3 or (n >= 2 and reps >= 2):
                    out.extend(chunk)
                    i = j
                    changed = True
                    collapsed = True
                    break
            if not collapsed:
                out.append(words[i])
                i += 1
        words = out
    # If output still has a severe runaway bigram loop, truncate before the 3rd repeat
    if len(words) >= 14:
        seen: dict[tuple[str, str], int] = {}
        trimmed: list[str] = []
        for idx, w in enumerate(words):
            if idx >= 1:
                bg = (words[idx - 1], w)
                seen[bg] = seen.get(bg, 0) + 1
                if seen[bg] >= 4:
                    break
            trimmed.append(w)
        if len(trimmed) >= 4:
            words = trimmed
    return " ".join(words).strip()


def bengali(s: str) -> str:
    # মডেল দেবনাগরীতে লেখে; বাংলা লিপিতে রূপান্তর
    out = "".join(
        chr(ord(c) + 0x80) if 0x900 <= ord(c) <= 0x97F and c not in "।॥" else c
        for c in s
    )
    out = out.replace("\u09b5", "ব").replace("\u09b3", "ল")
    out = re.sub(r"\s+([,।?!:;)])", r"\1", out).replace("( ", "(")
    # Clean occasional model repetitions like "(ওয়াইড এরিয়া নেটওয়ার্ক) (ওয়াইড এরিয়া নেটওয়ার্ক)"
    out = re.sub(r"(\([^()]{3,80}\))\s*\1+", r"\1", out)
    # Clean runaway n-gram repetition loops from MT decoding
    out = _dedup_repetition(out)
    return out


def _find_glossary(src: Path) -> Path | None:
    for candidate in (src.with_name("glossary.csv"), APP_DIR / "glossary.csv", BASE_DIR / "glossary.csv", BASE_DIR / "translation_engine" / "glossary.csv", HOME / "glossary.csv"):
        if candidate.is_file():
            return candidate
    return None


def _translation_memory_path() -> Path:
    """Put the reusable sentence memory in the app's cache folder when available.

    Reset in the desktop app clears %APPDATA%/Slide Dictionary, so this cache is
    cleaned together with the user's workspace. CLI runs fall back to ~/.slidedictionary.
    """
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata) / "Slide Dictionary" / "cache"
    else:
        base = HOME / "cache"
    base.mkdir(parents=True, exist_ok=True)
    return base / "translation_memory.sqlite3"


def _memory_key(masked_sentence: str) -> str:
    # Whitespace-insensitive so line-wrapped copies of the same slide sentence
    # also hit the memory.
    normalized = re.sub(r"\s+", " ", masked_sentence or "").strip()
    payload = f"{TRANSLATION_MEMORY_VERSION}|{MODEL}|ben_Beng|{normalized}"
    return hashlib.sha256(payload.encode("utf-8", "ignore")).hexdigest()


def _memory_get_many(keys: list[str]) -> dict[str, str]:
    if not keys:
        return {}
    found: dict[str, str] = {}
    try:
        with _MEMORY_DB_LOCK:
            con = sqlite3.connect(str(_translation_memory_path()), timeout=2.0)
            try:
                con.execute(
                    "CREATE TABLE IF NOT EXISTS memory ("
                    "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                unique = list(dict.fromkeys(keys))
                for start in range(0, len(unique), 400):
                    chunk = unique[start:start + 400]
                    placeholders = ",".join("?" * len(chunk))
                    for key, value in con.execute(
                        f"SELECT key, value FROM memory WHERE key IN ({placeholders})", chunk
                    ):
                        if value and not _has_repetition_loop(value):
                            found[key] = value
            finally:
                con.close()
    except Exception:
        return {}
    return found


def _memory_put_many(pairs: list[tuple[str, str]]) -> None:
    clean = [(key, _dedup_repetition(value)) for key, value in pairs if key and value and not _has_repetition_loop(value)]
    if not clean:
        return
    try:
        with _MEMORY_DB_LOCK:
            con = sqlite3.connect(str(_translation_memory_path()), timeout=2.0)
            try:
                con.execute(
                    "CREATE TABLE IF NOT EXISTS memory ("
                    "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                con.executemany(
                    "INSERT OR REPLACE INTO memory(key, value) VALUES (?, ?)", clean
                )
                con.commit()
            finally:
                con.close()
    except Exception:
        pass


def resolve_cpu_profile(cpu_mode: str = "cool") -> dict:
    """Return conservative thread & cooling settings to prevent laptop overheating."""
    cores = max(1, os.cpu_count() or 2)
    mode = (cpu_mode or "cool").strip().lower()
    if mode == "fast":
        return {
            "mode": "fast",
            "intra_threads": max(1, cores - 1),
            "pause_sec": 0.0,
            "chunk_size": 48,
            "ocr_threads": min(2, cores),
            "ocr_scale": 3.0,
            "below_normal": False,
        }
    if mode == "balanced":
        return {
            "mode": "balanced",
            "intra_threads": max(1, min(3, cores // 2 or 1)),
            "pause_sec": 0.05,
            "chunk_size": 10,
            "ocr_threads": 1,
            "ocr_scale": 2.5,
            "below_normal": True,
        }
    # Default: "cool" — gentle on CPU temperature & fan noise
    return {
        "mode": "cool",
        "intra_threads": max(1, min(2, cores // 4 or 1)),
        "pause_sec": 0.12,
        "chunk_size": 6,
        "ocr_threads": 1,
        "ocr_scale": 2.5,
        "below_normal": True,
    }


def _apply_windows_priority(below_normal: bool) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        handle = ctypes.windll.kernel32.GetCurrentProcess()
        # BELOW_NORMAL_PRIORITY_CLASS = 0x4000, NORMAL_PRIORITY_CLASS = 0x20
        cls = 0x00004000 if below_normal else 0x00000020
        ctypes.windll.kernel32.SetPriorityClass(handle, cls)
    except Exception:
        pass


class Translator:
    def __init__(
        self,
        glossary: str | Path = "",
        test: bool = False,
        progress: Callable[[str], None] = print,
        cpu_mode: str = "fast",
        target_lang: str = "bn",
    ):
        self.test = test
        self.cpu_profile = resolve_cpu_profile(cpu_mode)
        self.cache: dict[str, str] = {}
        self.gloss: dict[str, str] = {}
        self.target_lang = (target_lang or "bn").strip().lower()
        self.model_kind = "bn_opus" if self.target_lang == "bn" else "indic"
        p = Path(glossary) if glossary else None
        if p and p.is_file():
            with p.open(encoding="utf-8-sig") as fh:
                self.gloss = {r[0].strip().lower(): r[1].strip() for r in csv.reader(fh) if len(r) > 1}
        else:
            self.gloss = {
                r[0].strip().lower(): r[1].strip()
                for r in csv.reader(DEFAULT_GLOSSARY.splitlines())
                if len(r) > 1
            }
        self.rx = None
        if self.gloss:
            keys = sorted(self.gloss, key=len, reverse=True)
            self.rx = re.compile(r"\b(" + "|".join(map(re.escape, keys)) + r")\b", re.I)
        if test:
            return

        _ensure_std_streams()
        threads = str(self.cpu_profile["intra_threads"])
        os.environ["OMP_NUM_THREADS"] = threads
        os.environ["OPENBLAS_NUM_THREADS"] = threads
        os.environ["MKL_NUM_THREADS"] = threads
        os.environ["OMP_THREAD_LIMIT"] = threads
        _apply_windows_priority(bool(self.cpu_profile["below_normal"]))

        import ctranslate2
        import sentencepiece as spm
        from huggingface_hub import snapshot_download
        from sacremoses import MosesTokenizer

        # Load optional mirror configuration so your own GitHub Release / mirror is used forever.
        cfg_data = {}
        for cfg_cand in (APP_DIR / "models_config.json", BASE_DIR / "models_config.json", APP_DIR.parent / "models_config.json"):
            if cfg_cand.is_file():
                try:
                    loaded = json.loads(cfg_cand.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        cfg_data = loaded
                        break
                except Exception:
                    pass
        offline_only = bool(cfg_data.get("offline_only", False))
        # Default True: Bengali strictly uses opus-mt-en-to-bn and never falls back to IndicTrans2.
        disable_indic_for_bn = bool(cfg_data.get("disable_indic_fallback_for_bn", True))
        bn_release_zip_url = str(cfg_data.get("bn_model_release_zip_url") or "").strip()
        bn_mirrors = [str(m).strip() for m in (cfg_data.get("bn_model_mirrors") or []) if str(m).strip()]
        indic_mirrors = [str(m).strip() for m in (cfg_data.get("indic_model_mirrors") or []) if str(m).strip()]
        if MODEL not in indic_mirrors:
            indic_mirrors.append(MODEL)

        def _find_local_dir(folder_name: str, marker: str) -> str | None:
            for cand in (APP_DIR / folder_name, BASE_DIR / folder_name, APP_DIR.parent / folder_name, HOME / folder_name):
                if cand.is_dir() and (cand / marker).is_file():
                    return str(cand)
            return None

        def _download_bn_release_zip(url: str, dest_dir: Path) -> str:
            import io
            import urllib.parse
            import urllib.request
            import zipfile

            allowed_hosts = {
                "github.com",
                "objects.githubusercontent.com",
                "release-assets.githubusercontent.com",
                "raw.githubusercontent.com",
                "codeload.github.com",
                "huggingface.co",
                "cdn-lfs.huggingface.co",
            }

            def _check_url(u: str) -> None:
                p = urllib.parse.urlparse(u)
                host = (p.hostname or "").lower()
                if p.scheme != "https" or host not in allowed_hosts:
                    raise ValueError(f"Blocked untrusted model URL: {u}")

            _check_url(url)
            progress("Downloading your mirrored opus-mt-en-to-bn archive (first time only)...")

            class _SafeRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, req_obj, fp, code, msg, headers, newurl):
                    _check_url(newurl)
                    return super().redirect_request(req_obj, fp, code, msg, headers, newurl)

            opener = urllib.request.build_opener(_SafeRedirect())
            req = urllib.request.Request(url, headers={"User-Agent": "SlideDictionary-ModelLoader/1.0"})
            max_bytes = 600 * 1024 * 1024  # 600 MB ceiling
            chunks = []
            total = 0
            with opener.open(req, timeout=120) as resp:
                while True:
                    buf = resp.read(1024 * 1024)
                    if not buf:
                        break
                    total += len(buf)
                    if total > max_bytes:
                        raise RuntimeError("Model ZIP exceeded maximum allowed size.")
                    chunks.append(buf)
            raw = b"".join(chunks)
            if not raw.startswith(b"PK\x03\x04"):
                raise RuntimeError("Downloaded model archive is not a valid ZIP file.")

            stage = Path(tempfile.mkdtemp(prefix="sd_model_bn_"))
            try:
                stage_root = stage.resolve()
                with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
                    total_uncomp = 0
                    for info in zf.infolist():
                        name = info.filename.replace("\\", "/")
                        if not name or name.startswith("/") or ".." in name.split("/"):
                            raise RuntimeError(f"Unsafe path blocked in model archive: {name}")
                        if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                            raise RuntimeError(f"Symlink blocked in model archive: {name}")
                        total_uncomp += info.file_size
                        if total_uncomp > 1200 * 1024 * 1024:
                            raise RuntimeError("Model archive exceeded uncompressed size ceiling.")
                        target = (stage_root / name).resolve()
                        if target != stage_root and not str(target).startswith(str(stage_root) + os.sep):
                            raise RuntimeError(f"Path traversal blocked in model archive: {name}")
                        if info.is_dir() or name.endswith("/"):
                            target.mkdir(parents=True, exist_ok=True)
                        else:
                            target.parent.mkdir(parents=True, exist_ok=True)
                            with zf.open(info, "r") as src_f, open(target, "wb") as dst_f:
                                shutil.copyfileobj(src_f, dst_f)

                # Support either flat archive (model.bin at root) or model_bn/ wrapper folder
                src_dir = stage_root / "model_bn" if (stage_root / "model_bn" / "model.bin").is_file() else stage_root
                if not (src_dir / "model.bin").is_file():
                    raise RuntimeError("Model ZIP does not contain model.bin.")
                if dest_dir.exists():
                    shutil.rmtree(dest_dir)
                shutil.copytree(src_dir, dest_dir)
                return str(dest_dir)
            finally:
                shutil.rmtree(stage, ignore_errors=True)

        def _download_from_mirrors(mirrors: list[str], dest_dir: Path, label: str, marker: str) -> str:
            os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
            last_err = None
            for repo_id in mirrors:
                try:
                    progress(f"Downloading {label} from {repo_id} (first time only)...")
                    downloaded = snapshot_download(repo_id, local_dir=str(dest_dir))
                    if (Path(downloaded) / marker).is_file():
                        progress("Model download complete. Initializing translator...")
                        return str(downloaded)
                except Exception as exc:
                    last_err = exc
                    progress(f"Mirror {repo_id} unavailable ({exc}); trying next...")
            raise RuntimeError(
                f"Could not download {label} from any mirror ({mirrors}). "
                f"Place the offline model folder at {dest_dir} or configure models_config.json. "
                f"Last error: {last_err}"
            )

        cool_note = " to keep laptop cool" if self.cpu_profile["mode"] == "cool" else ""
        progress(
            f"CPU mode: {self.cpu_profile['mode'].title()} "
            f"({self.cpu_profile['intra_threads']} thread(s){cool_note})"
        )

        # Bengali strictly uses opus-mt-en-to-bn (model_bn/) — never IndicTrans2 when disable_indic_fallback_for_bn is True.
        bn_loaded = False
        if self.model_kind == "bn_opus":
            bn_path = _find_local_dir("model_bn", "model.bin")
            if bn_path is None and not offline_only:
                if bn_release_zip_url:
                    try:
                        bn_path = _download_bn_release_zip(bn_release_zip_url, HOME / "model_bn")
                    except Exception as exc:
                        progress(f"Release ZIP download failed ({exc})...")
                if bn_path is None and bn_mirrors:
                    try:
                        bn_path = _download_from_mirrors(bn_mirrors, HOME / "model_bn", "Bengali opus-mt-en-to-bn model", "model.bin")
                    except Exception as exc:
                        progress(f"Bengali mirror download failed ({exc})...")
            if bn_path is not None:
                try:
                    progress(f"Loading Bengali opus-mt-en-to-bn model from {bn_path}...")
                    self.model = ctranslate2.Translator(
                        bn_path,
                        device="cpu",
                        compute_type="int8",
                        intra_threads=int(self.cpu_profile["intra_threads"]),
                        inter_threads=1,
                    )
                    self.src = spm.SentencePieceProcessor(model_file=f"{bn_path}/source.spm")
                    self.tgt = spm.SentencePieceProcessor(model_file=f"{bn_path}/target.spm")
                    self.tok = None
                    bn_loaded = True
                except Exception as exc:
                    if disable_indic_for_bn:
                        raise RuntimeError(
                            f"Your local opus-mt-en-to-bn model at {bn_path} could not be loaded ({exc}). "
                            "Re-run backup_bn_model.bat or replace model_bn/ from your saved model_bn.zip."
                        ) from exc
                    progress(f"Cached Bengali model failed to load ({exc}); falling back to IndicTrans2...")
            elif disable_indic_for_bn:
                raise RuntimeError(
                    "Bengali model (opus-mt-en-to-bn) not found locally (IndicTrans2 fallback is disabled). "
                    "Run backup_bn_model.bat ONCE to save a permanent copy into model_bn/ (and create model_bn.zip "
                    "for your own GitHub Release), or paste your release URL into models_config.json -> bn_model_release_zip_url."
                )

        if not bn_loaded:
            self.model_kind = "indic"
            indic_path = _find_local_dir("model", "model.SRC")
            if indic_path is not None:
                progress(f"Loading offline IndicTrans2 model from {indic_path}...")
            elif offline_only:
                raise RuntimeError(
                    f"Offline-only mode is enabled, but no translation model was found in {HOME / 'model'}."
                )
            else:
                indic_path = _download_from_mirrors(indic_mirrors, HOME / "model", "IndicTrans2 offline model", "model.SRC")
            self.model = ctranslate2.Translator(
                indic_path,
                device="cpu",
                compute_type="int8",
                intra_threads=int(self.cpu_profile["intra_threads"]),
                inter_threads=1,
            )
            self.src = spm.SentencePieceProcessor(model_file=f"{indic_path}/model.SRC")
            self.tgt = spm.SentencePieceProcessor(model_file=f"{indic_path}/model.TGT")
            self.tok = MosesTokenizer(lang="en")

    def _mt(
        self,
        sents: list[str],
        beam: int = 1,
        progress: Callable[[str], None] | None = None,
    ) -> list[str]:
        if not sents:
            return []
        if self.model_kind == "bn_opus":
            return self._mt_bn_opus(sents, beam, progress)
        order = sorted(range(len(sents)), key=lambda i: len(sents[i]))
        batch = [
            [
                "eng_Latn",
                "ben_Beng",
                *self.src.encode(self.tok.tokenize(sents[i], return_str=True, escape=False), out_type=str),
            ][:200]
            for i in order
        ]
        chunk_size = max(1, int(self.cpu_profile["chunk_size"]))
        pause_sec = float(self.cpu_profile["pause_sec"])
        total = len(batch)
        out = [""] * total
        for start in range(0, total, chunk_size):
            end = min(start + chunk_size, total)
            chunk_toks = batch[start:end]
            max_src = max((len(t) for t in chunk_toks), default=16)
            dyn_max = min(180, max(24, int(max_src * 2.8) + 18))
            try:
                sub_res = self.model.translate_batch(
                    chunk_toks,
                    beam_size=max(1, beam),
                    max_batch_size=900 if self.cpu_profile["mode"] == "cool" else 1500,
                    batch_type="tokens",
                    max_decoding_length=dyn_max,
                    repetition_penalty=1.22,
                    no_repeat_ngram_size=3,
                )
            except TypeError:
                sub_res = self.model.translate_batch(
                    chunk_toks,
                    beam_size=max(1, beam),
                    max_batch_size=900 if self.cpu_profile["mode"] == "cool" else 1500,
                    batch_type="tokens",
                    max_decoding_length=dyn_max,
                    repetition_penalty=1.22,
                )
            for idx_in_chunk, r in enumerate(sub_res):
                orig_idx = order[start + idx_in_chunk]
                out[orig_idx] = bengali(self.tgt.decode(r.hypotheses[0]))
            if progress and total > chunk_size and (end == total or end % max(chunk_size, 12) < chunk_size):
                progress(f"Translated {end}/{total} sentences...")
            if pause_sec > 0 and end < total:
                time.sleep(pause_sec)
        return out

    def _mt_bn_opus(
        self,
        sents: list[str],
        beam: int = 1,
        progress: Callable[[str], None] | None = None,
    ) -> list[str]:
        order = sorted(range(len(sents)), key=lambda i: len(sents[i]))
        batch = []
        for i in order:
            toks = self.src.encode(sents[i], out_type=str)
            if not toks:
                toks = ["<unk>"]
            toks = toks + ["</s>"]
            batch.append(toks)
        chunk_size = max(1, int(self.cpu_profile["chunk_size"]))
        pause_sec = float(self.cpu_profile["pause_sec"])
        total = len(batch)
        out = [""] * total
        for start in range(0, total, chunk_size):
            end = min(start + chunk_size, total)
            chunk_toks = batch[start:end]
            max_src = max((len(t) for t in chunk_toks), default=16)
            dyn_max = min(180, max(24, int(max_src * 2.8) + 18))
            try:
                sub_res = self.model.translate_batch(
                    chunk_toks,
                    beam_size=max(1, beam),
                    max_batch_size=900 if self.cpu_profile["mode"] == "cool" else 1500,
                    batch_type="tokens",
                    max_decoding_length=dyn_max,
                    repetition_penalty=1.22,
                    no_repeat_ngram_size=3,
                )
            except TypeError:
                sub_res = self.model.translate_batch(
                    chunk_toks,
                    beam_size=max(1, beam),
                    max_batch_size=900 if self.cpu_profile["mode"] == "cool" else 1500,
                    batch_type="tokens",
                    max_decoding_length=dyn_max,
                    repetition_penalty=1.22,
                )
            for idx_in_chunk, r in enumerate(sub_res):
                orig_idx = order[start + idx_in_chunk]
                hyp = r.hypotheses[0]
                if hyp and hyp[-1] == "</s>":
                    hyp = hyp[:-1]
                out[orig_idx] = _dedup_repetition(self.tgt.decode(hyp))
            if progress and total > chunk_size and (end == total or end % max(chunk_size, 12) < chunk_size):
                progress(f"Translated {end}/{total} sentences...")
            if pause_sec > 0 and end < total:
                time.sleep(pause_sec)
        return out

    def prepare(self, texts: list[str], beam: int = 1, progress: Callable[[str], None] = print) -> None:
        # One shared model instance: never call CTranslate2 from two threads at once.
        with _TRANSLATION_RUN_LOCK:
            self._prepare_locked(texts, beam=beam, progress=progress)

    def _prepare_locked(self, texts: list[str], beam: int = 1, progress: Callable[[str], None] = print) -> None:
        units: dict[str, None] = {}
        for t in texts:
            if not t or skip(t):
                continue
            for u in re.split(r"(?<=[.?!])\s+(?=[A-Z])", t):
                if u not in self.cache and not self.gloss.get(u.strip().rstrip(":.").lower()):
                    units[u] = None
        todo = list(units)
        if self.test or not todo:
            return
        masked, terms = [], []
        for u in todo:
            tl: list[str] = []

            def hold(m: re.Match[str], tl: list[str] = tl) -> str:
                tl.append(self.gloss[m[0].lower()])
                return f"<ID{len(tl)}>"

            masked.append(self.rx.sub(hold, u) if self.rx else u)
            terms.append(tl)

        # Persistent sentence memory: reuse any sentence translated earlier on
        # this computer, even in another lesson or after an app restart.
        keys = [_memory_key(m) for m in masked]
        remembered = _memory_get_many(keys)
        outs = [remembered.get(key, "") for key in keys]
        missing = [idx for idx, out in enumerate(outs) if not out]
        hits = len(todo) - len(missing)
        if hits:
            progress(f"Translation memory: {hits}/{len(todo)} sentence(s) reused instantly.")
        if missing:
            progress(f"অনুবাদ চলছে: {len(missing)}টি বাক্য")
            fresh = self._mt([masked[idx] for idx in missing], beam, progress=progress)
            new_pairs: list[tuple[str, str]] = []
            for idx, out in zip(missing, fresh):
                outs[idx] = out
                new_pairs.append((keys[idx], out))
            _memory_put_many(new_pairs)
        else:
            progress("All sentences found in translation memory — model skipped.")

        redo: list[int] = []
        for k, (u, o, tl) in enumerate(zip(todo, outs, terms)):
            for i, t in enumerate(tl, 1):
                o, n = re.subn(
                    rf"<\s*(ID|আইডি)\s*[{i}{'০১২৩৪৫৬৭৮৯'[i % 10]}]\s*>",
                    t,
                    o,
                    count=1,
                    flags=re.I,
                )
                if not n:
                    redo.append(k)
                    break
            self.cache[u] = o
        if redo:
            redo_pairs: list[tuple[str, str]] = []
            for k, o in zip(redo, self._mt([todo[k] for k in redo], beam)):
                self.cache[todo[k]] = o
                redo_pairs.append((keys[k], o))
            _memory_put_many(redo_pairs)

    def sentence(self, s: str) -> str:
        exact = self.gloss.get(s.strip().rstrip(":.").lower())
        if exact:
            return exact + (":" if s.rstrip().endswith(":") else "")
        if s in self.cache:
            return self.cache[s]
        if self.test:
            return "[বাংলা] " + s
        self.prepare([s])
        return self.cache[s]

    def __call__(self, text: str) -> str:
        if not text or skip(text):
            return text
        parts = re.split(r"(?<=[.?!])\s+(?=[A-Z])", text)
        return " ".join(self.sentence(x) for x in parts)


def _resolve_glossary_key(glossary: str | Path = "") -> str:
    """Canonical registry key so prewarm and real translation share one model."""
    if not glossary:
        return ""
    try:
        p = Path(glossary).expanduser()
        if p.is_file():
            return str(p.resolve())
    except Exception:
        pass
    return str(glossary)


def _default_glossary_path() -> str:
    """The same default glossary _find_glossary() picks for downloaded files."""
    for candidate in (APP_DIR / "glossary.csv", BASE_DIR / "glossary.csv", BASE_DIR / "translation_engine" / "glossary.csv", HOME / "glossary.csv"):
        if candidate.is_file():
            return str(candidate.resolve())
    return ""


def get_translator(
    glossary: str | Path = "",
    test: bool = False,
    progress: Callable[[str], None] = print,
    cpu_mode: str = "fast",
    target_lang: str = "bn",
) -> Translator:
    """Return one shared loaded model so page/lesson translations do not reload it."""
    target_lang = (target_lang or "bn").strip().lower()
    if test:
        return Translator(glossary, test=True, progress=progress, cpu_mode=cpu_mode, target_lang=target_lang)
    key = (
        _resolve_glossary_key(glossary),
        (cpu_mode or "fast").strip().lower(),
        target_lang,
    )
    with _TRANSLATOR_REGISTRY_LOCK:
        translator = _TRANSLATORS.get(key)
        if translator is None:
            translator = Translator(glossary, test=False, progress=progress, cpu_mode=cpu_mode, target_lang=target_lang)
            _TRANSLATORS[key] = translator
        return translator


def warm_translation_model(cpu_mode: str = "fast") -> bool:
    """Load the model in the background so the first translation click is instant."""
    get_translator(_default_glossary_path(), progress=lambda _msg: None, cpu_mode=cpu_mode)
    return True


def _rect_overlap_ratio(a: fz.Rect, b: fz.Rect) -> float:
    inter = a & b
    if inter.is_empty:
        return 0.0
    denom = min(a.get_area(), b.get_area())
    return (inter.get_area() / denom) if denom > 0 else 0.0


def paragraphs(page: fz.Page, caption_rects: list[tuple[DetectedImage, fz.Rect]] | None = None) -> list[dict]:
    """(rect, text, bullet, size, color, bold, is_caption, caption_img_rect) তালিকা।"""
    data = page.get_text("dict", flags=fz.TEXTFLAGS_TEXT)["blocks"]
    lines = [l for b in data for l in b.get("lines", []) if "".join(s["text"] for s in l["spans"]).strip()]
    cells: list[fz.Rect] = []
    if len(page.get_drawings()) >= 12:
        cells = [fz.Rect(c) for t in page.find_tables().tables for c in t.cells if c]

    def cell_of(r: fz.Rect) -> int | None:
        mid = (r.tl + r.br) / 2
        return next((i for i, c in enumerate(cells) if mid in c), None)

    def caption_of(r: fz.Rect) -> tuple[DetectedImage, fz.Rect] | None:
        if not caption_rects:
            return None
        for img, crect in caption_rects:
            if _rect_overlap_ratio(r, crect) >= 0.45:
                return img, crect
        return None

    rows: list[dict] = []
    for l in sorted(lines, key=lambda l: (round(l["bbox"][3] / 4), l["bbox"][0])):
        r = fz.Rect(l["bbox"])
        s = max(l["spans"], key=lambda s: len(s["text"]))
        text = _norm_bullets("".join(x["text"] for x in l["spans"])).strip()
        p = rows[-1] if rows else None
        if (
            p
            and abs(p["r"].y1 - r.y1) < s["size"] * 0.4
            and -2 < r.x0 - p["r"].x1 < s["size"] * 4
            and cell_of(p["r"]) == cell_of(r)
            and caption_of(p["r"]) == caption_of(r)
        ):
            p["r"] |= r
            p["text"] += " " + text
        else:
            rows.append(dict(r=r, s=s, text=text))

    groups: list[dict] = []
    last: fz.Rect | None = None
    for row in rows:
        r, s, text = row["r"], row["s"], row["text"]
        cell = cell_of(r)
        cap = caption_of(r)
        g = groups[-1] if groups else None
        same_cap = (cap[0].id if cap else None) == (g["cap_id"] if g else None)
        same = (
            g
            and g["cell"] == cell
            and same_cap
            and (
                cell is not None
                or cap is not None
                or (
                    not BULLET.match(text)
                    and not re.match(r"^(?:Ex\.?|e\.g\.?|Example)\s", text, re.I)
                    and not re.match(r"^(?:Ex\.?|e\.g\.?|Example)\s", g["text"], re.I)
                    and not (
                        abs(r.x0 - g["rect"].x0) < s["size"] * 1.2
                        and len(text.split()) <= 4
                        and not g["text"].rstrip().endswith((",", ";"))
                        and len(g["text"].split()) <= 6
                        and not re.search(r"[.?!:]$", g["text"].strip())
                    )
                    and abs(s["size"] - g["size"]) < 1.5
                    and last is not None
                    and -s["size"] * 0.5 < r.y0 - last.y1 < s["size"] * 0.6
                    and r.x0 < g["rect"].x1
                    and r.x1 > g["rect"].x0
                )
            )
        )
        if same:
            g["rect"] |= r
            g["text"] += " " + text
        else:
            groups.append(
                dict(
                    rect=r,
                    text=text,
                    size=s["size"],
                    cell=cell,
                    color="#%06x" % s["color"],
                    bold=bool(s["flags"] & 16),
                    cap_id=(cap[0].id if cap else None),
                    cap_img_rect=(fz.Rect(cap[0].bbox_pt) if cap else None),
                    is_caption=bool(cap),
                )
            )
        last = r

    # Attach an orphaned bullet-only group (bullet rendered on its own line)
    # to the following group so the bullet stays with its content instead of
    # being split into an empty group and its text orphaned elsewhere.
    i = 0
    while i < len(groups) - 1:
        g = groups[i]
        nxt = groups[i + 1]
        gt = g["text"].strip()
        nt = nxt["text"].strip()
        mg = BULLET.match(gt)
        if (
            gt
            and mg
            and mg.end() >= len(gt)
            and not BULLET.match(nt)
            and g["cell"] == nxt["cell"]
            and g["cap_id"] == nxt["cap_id"]
            and abs(nxt["rect"].y0 - g["rect"].y1) <= max(g["size"], nxt["size"]) * 1.0
        ):
            nxt["text"] = g["text"] + nxt["text"]
            groups.pop(i)
            continue
        i += 1

    for g in groups:
        g["bullet"] = ""
        m = BULLET.match(g["text"])
        if m and not g["is_caption"]:
            g["bullet"], g["text"] = m[1], g["text"][m.end() :]
        g["cellrect"] = cells[g["cell"]] if g["cell"] is not None else None
    return groups


def room(
    page: fz.Page,
    g: dict,
    groups: list[dict],
    content_images: list[DetectedImage],
) -> fz.Rect:
    """Only treat *real content images* (not backgrounds/shadows) as obstacles."""
    if g["cellrect"]:
        return g["cellrect"] + (2, 1, -2, -1)

    r = fz.Rect(g["rect"])
    pr = page.rect

    if g.get("is_caption") and g.get("cap_img_rect"):
        ir: fz.Rect = g["cap_img_rect"]
        # Give captions comfortable centered width under their image
        pad = max(18.0, ir.width * 0.12)
        left = max(pr.x0 + 8, min(r.x0, ir.x0 - pad))
        right = min(pr.x1 - 8, max(r.x1, ir.x1 + pad))
        top = max(ir.y1 + 1, r.y0 - 1)
        bottom = min(pr.y1 - 8, max(r.y1 + 14, r.y0 + g["size"] * 3.0))
        for o in groups:
            if o is g:
                continue
            orct = o["rect"]
            if orct.y0 >= r.y1 - 1 and orct.x0 < right and orct.x1 > left:
                bottom = min(bottom, orct.y0 - 2)
        return fz.Rect(left, top, max(right, r.x1), max(bottom, r.y1 + 2))

    text_obstacles = [o["rect"] for o in groups if o is not g]
    image_obstacles = [fz.Rect(img.bbox_pt) for img in content_images if not img.is_slide_background]
    if r.x1 > pr.width * 0.9 and r.y1 < pr.height * 0.22 and r.x0 > pr.width * 0.3:
        return fz.Rect(min(r.x0, pr.width * 0.25), r.y0 - 1, r.x1, r.y1 + 6)

    right = pr.x1 - r.x0 * 0.5 if r.x0 < pr.width / 2 else r.x1
    bottom = pr.y1 - 8
    hit_right_image = False

    for o in text_obstacles:
        if o.y0 < r.y1 and o.y1 > r.y0 and o.x0 >= r.x1 - 2:
            right = min(right, o.x0 - 4)
    for o in image_obstacles:
        # Generous vertical margin catches lines sitting right next to/above diagram corners
        if o.y0 < r.y1 + 10.0 and o.y1 > r.y0 - 10.0 and o.x0 >= r.x0 + 36:
            if o.x0 - 8 < right:
                right = o.x0 - 8
                hit_right_image = True

    for o in text_obstacles + image_obstacles:
        if o.x0 < right and o.x1 > r.x0 and o.y0 >= r.y1 - 2:
            bottom = min(bottom, o.y0 - 3)

    final_right = max(r.x0 + 40.0, right) if hit_right_image else max(right, r.x1)
    return fz.Rect(r.x0, r.y0 - 1, min(final_right, pr.x1 - 8), max(bottom, r.y1 + 2))


def _write_reports(
    out_base: Path,
    src_name: str,
    detections: list[PageDetection],
    translations_by_img_id: dict[str, str],
    ocr_by_img_id: dict[str, str],
) -> tuple[Path, Path]:
    report_json = Path(f"{out_base}.report.json")
    captions_csv = Path(f"{out_base}.captions.csv")

    pages_with_images = [d.page_number for d in detections if d.has_images]
    payload = {
        "source_file": src_name,
        "total_pages": len(detections),
        "pages_with_images_count": len(pages_with_images),
        "pages_with_images": pages_with_images,
        "total_content_images": sum(len(d.content_images) for d in detections),
        "total_captions_found": sum(
            1 for d in detections for i in d.content_images if i.caption_text
        ),
        "pages": [],
    }

    with captions_csv.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "Page",
            "Image ID",
            "Image Size (px)",
            "Coverage (%)",
            "Caption (English)",
            "Caption (Bengali)",
            "OCR Text Inside Image (Optional)",
        ])
        for d in detections:
            pdict = d.to_dict()
            for img_d, img in zip(pdict["content_images"], d.content_images):
                bn = translations_by_img_id.get(img.id, "")
                ocr_txt = ocr_by_img_id.get(img.id, "")
                img_d["caption_translated_bn"] = bn or None
                img_d["ocr_text_inside_image"] = ocr_txt or None
                writer.writerow([
                    d.page_number,
                    img.id,
                    f"{img.width_px}x{img.height_px}" if img.width_px else "-",
                    round(img.coverage * 100),
                    img.caption_text or "",
                    bn,
                    ocr_txt,
                ])
            payload["pages"].append(pdict)

    report_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return report_json, captions_csv


def translate_pptx_native(
    src: Path,
    out: Path,
    tr: Translator,
    beam: int = 1,
    progress: Callable[[str], None] = print,
) -> Path:
    """Optional editable .pptx translation using python-pptx (shapes, tables, grouped shapes)."""
    from pptx import Presentation

    prs = Presentation(str(src))
    all_paras = []

    def collect_shape(shape):
        if shape.has_text_frame:
            for p in shape.text_frame.paragraphs:
                if p.text.strip():
                    all_paras.append(p)
        if shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    for p in cell.text_frame.paragraphs:
                        if p.text.strip():
                            all_paras.append(p)
        if hasattr(shape, "shapes"):
            for sub in shape.shapes:
                collect_shape(sub)

    for slide in prs.slides:
        for shape in slide.shapes:
            collect_shape(shape)

    tr.prepare([p.text for p in all_paras], beam=beam, progress=progress)
    for p in all_paras:
        orig = p.text
        new = tr(orig)
        if new != orig:
            if p.runs:
                p.runs[0].text = new
                for r in p.runs[1:]:
                    r.text = ""
            else:
                p.text = new
    prs.save(str(out))
    return out


_SHORT_ACRONYM_RE = re.compile(r"^[A-Z0-9/+\-&.]{1,7}$")


def _should_translate_ocr_label(text: str) -> bool:
    s = text.strip()
    if not s or skip(s):
        return False
    # Keep crisp short uppercase acronyms like LAN, WAN, PAN, MAN, CAN, SAN, EPN, TCP/IP intact
    if _SHORT_ACRONYM_RE.match(s):
        return False
    # Skip lone brand marks/noise shorter than 3 chars
    if len(re.findall(r"[A-Za-z]", s)) < 3:
        return False
    return True


def _sample_label_colors(
    pix: fz.Pixmap, x0: int, y0: int, x1: int, y1: int
) -> tuple[tuple[float, float, float], str]:
    """Sample local background RGB from the box border (clamped safely) and contrasting text hex color."""
    w, h = max(1, pix.width), max(1, pix.height)
    ix0, iy0 = max(0, min(w - 1, int(x0))), max(0, min(h - 1, int(y0)))
    ix1, iy1 = max(ix0 + 1, min(w, int(x1))), max(iy0 + 1, min(h, int(y1)))
    ring: list[tuple[int, int, int]] = []
    pad = 1  # Tight 1px ring stays inside colored ovals instead of grabbing white slide pixels
    sx = max(1, (ix1 - ix0 + 2 * pad) // 12)
    sy = max(1, (iy1 - iy0) // 8)
    for x in range(max(0, ix0 - pad), min(w, ix1 + pad), sx):
        for y in (max(0, iy0 - pad), min(h - 1, iy1 + pad)):
            px = pix.pixel(min(w - 1, max(0, x)), min(h - 1, max(0, y)))
            ring.append((int(px[0]), int(px[1]), int(px[2])))
    for y in range(iy0, min(h, iy1), sy):
        for x in (max(0, ix0 - pad), min(w - 1, ix1 + pad)):
            px = pix.pixel(min(w - 1, max(0, x)), min(h - 1, max(0, y)))
            ring.append((int(px[0]), int(px[1]), int(px[2])))
    # Also sample interior corners inside the label box for saturated oval/button fills
    for cx, cy in ((ix0, iy0), (min(w - 1, ix1 - 1), iy0), (ix0, min(h - 1, iy1 - 1)), (min(w - 1, ix1 - 1), min(h - 1, iy1 - 1))):
        px = pix.pixel(cx, cy)
        ring.append((int(px[0]), int(px[1]), int(px[2])))

    if ring:
        rs = sorted(c[0] for c in ring)
        gs = sorted(c[1] for c in ring)
        bs = sorted(c[2] for c in ring)
        mid = len(ring) // 2
        bg_r, bg_g, bg_b = rs[mid], gs[mid], bs[mid]
    else:
        bg_r, bg_g, bg_b = 255, 255, 255

    bg_lum = 0.299 * bg_r + 0.587 * bg_g + 0.114 * bg_b

    # Find highest-contrast interior pixel for natural text color (handles white text on orange bars!)
    best_dist = -1.0
    fg = (15, 23, 42) if bg_lum >= 140 else (255, 255, 255)
    step_x = max(1, (x1 - x0) // 12)
    step_y = max(1, (y1 - y0) // 6)
    for x in range(ix0, min(w, ix1), step_x):
        for y in range(iy0, min(h, iy1), step_y):
            px = pix.pixel(x, y)
            r, g, b = int(px[0]), int(px[1]), int(px[2])
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            dist = abs(lum - bg_lum)
            if dist > best_dist:
                best_dist = dist
                fg = (r, g, b)

    # Ensure crisp readability against sampled background
    fg_lum = 0.299 * fg[0] + 0.587 * fg[1] + 0.114 * fg[2]
    if abs(fg_lum - bg_lum) < 95:
        fg_hex = "#0f172a" if bg_lum >= 140 else "#ffffff"
    else:
        fg_hex = "#%02x%02x%02x" % fg

    return (bg_r / 255.0, bg_g / 255.0, bg_b / 255.0), fg_hex


def _detect_ocr_caption_below_image(
    page: fz.Page,
    img: DetectedImage,
    other_images: list[DetectedImage],
    tess: Path,
    scale: float,
    omp_threads: int,
) -> dict | None:
    """Fallback OCR scan strictly underneath an image (for rasterized/curve captions)."""
    pr = page.rect
    img_r = fz.Rect(img.bbox_pt)
    if img_r.width < 36 or img_r.height < 24:
        return None
    next_img_top = pr.y1 - 2.0
    for other in other_images:
        if other.id == img.id or other.coverage < 0.015:
            continue
        o_r = fz.Rect(other.bbox_pt)
        if o_r.y0 < img_r.y1 - 4.0:
            continue
        if min(img_r.x1, o_r.x1) - max(img_r.x0, o_r.x0) > 18.0:
            next_img_top = min(next_img_top, o_r.y0 - 2.0)
    pad_x = min(56.0, max(18.0, img_r.width * 0.18))
    strip = fz.Rect(
        max(pr.x0, img_r.x0 - pad_x),
        max(pr.y0, img_r.y1 + 1.0),
        min(pr.x1, img_r.x1 + pad_x),
        min(next_img_top, img_r.y1 + max(48.0, img_r.height * 0.24)),
    )
    if strip.width < 28 or strip.height < 14:
        return None
    pix = page.get_pixmap(clip=strip, matrix=fz.Matrix(scale, scale), alpha=False)
    raw = ocr_image_lines_tsv(
        pix.tobytes("png"), tesseract_path=str(tess), min_conf=50.0, omp_threads=omp_threads
    )
    if not raw:
        return None
    cands = []
    for lbl in raw:
        t = lbl["text"].strip()
        px0, py0, px1, py1 = lbl["bbox_px"]
        gy0, gy1 = strip.y0 + py0 / scale, strip.y0 + py1 / scale
        norm_y = (gy0 - pr.y0) / max(1.0, pr.height)
        is_explicit_cap = bool(re.match(r"^(?:fig(?:ure)?|table|diagram|chart|image|চিত্র)\b", t, re.I))
        if norm_y >= 0.855 and not is_explicit_cap:
            continue
        if norm_y >= 0.80 and LONE_PAGE_NUM_RE.match(t):
            continue
        if not _should_translate_ocr_label(t):
            continue
        cands.append({"text": t, "px": (px0, py0, px1, py1), "pt": (strip.x0 + px0 / scale, gy0, strip.x0 + px1 / scale, gy1), "h_pt": max(4.0, gy1 - gy0), "conf": lbl["conf"]})
    if not cands:
        return None
    cands.sort(key=lambda c: (c["pt"][1], c["pt"][0]))
    first = cands[0]
    if first["pt"][1] - img_r.y1 > max(40.0, img_r.height * 0.18):
        return None
    selected = [first]
    prev_y1 = first["pt"][3]
    for c in cands[1:]:
        if len(selected) >= 4 or (c["pt"][1] - prev_y1) > max(12.0, first["h_pt"] * 1.35):
            break
        selected.append(c)
        prev_y1 = max(prev_y1, c["pt"][3])
    full_text = re.sub(r"\s+", " ", " ".join(c["text"] for c in selected)).strip()
    if not full_text:
        return None
    bx0 = min(c["pt"][0] for c in selected)
    by0 = min(c["pt"][1] for c in selected)
    bx1 = max(c["pt"][2] for c in selected)
    by1 = max(c["pt"][3] for c in selected)
    bg_rgb, fg_hex = _sample_label_colors(
        pix,
        min(c["px"][0] for c in selected),
        min(c["px"][1] for c in selected),
        max(c["px"][2] for c in selected),
        max(c["px"][3] for c in selected),
    )
    pw, ph = max(1.0, float(pr.width)), max(1.0, float(pr.height))
    return {
        "img_id": img.id,
        "img_bbox_pt": (strip.x0, strip.y0, strip.x1, strip.y1),
        "text": full_text,
        "lines": [c["text"] for c in selected],
        "norm_rect": RectNorm(max(0.0, (bx0 - pr.x0) / pw), max(0.0, (by0 - pr.y0) / ph), max(0.0, (bx1 - bx0) / pw), max(0.0, (by1 - by0) / ph)),
        "bbox_pt": (bx0, by0, bx1, by1),
        "bg_rgb": bg_rgb,
        "fg_hex": fg_hex,
        "conf": round(sum(c["conf"] for c in selected) / len(selected), 1),
        "is_caption": True,
    }


def _run_optional_ocr(
    doc: fz.Document,
    detections: list[PageDetection],
    tesseract_path: str | None,
    progress: Callable[[str], None],
    cpu_mode: str = "cool",
) -> tuple[dict[str, str], dict[int, list[dict]]]:
    ocr_map: dict[str, str] = {}
    ocr_labels_by_page: dict[int, list[dict]] = {}
    tess = find_tesseract(tesseract_path)
    if tess is None:
        progress("OCR skipped: Tesseract not found (captions below images still work without it).")
        return ocr_map, ocr_labels_by_page

    profile = resolve_cpu_profile(cpu_mode)
    scale = float(profile["ocr_scale"])
    omp_threads = int(profile["ocr_threads"])
    pause_sec = float(profile["pause_sec"])
    progress(f"Scanning text inside images via Tesseract ({tess.name}, {omp_threads} thread)...")
    total_labels = 0
    for d in detections:
        page = doc[d.page_number - 1]
        page_labels: list[dict] = []
        for img in d.content_images:
            try:
                rect = fz.Rect(img.bbox_pt)
                if rect.width < 24 or rect.height < 18:
                    continue
                pix = page.get_pixmap(clip=rect, matrix=fz.Matrix(scale, scale), alpha=False)
                raw_labels = ocr_image_lines_tsv(
                    pix.tobytes("png"),
                    tesseract_path=str(tess),
                    min_conf=45.0,
                    omp_threads=omp_threads,
                )
                img_texts: list[str] = []
                for lbl in raw_labels:
                    txt = lbl["text"].strip()
                    img_texts.append(txt)
                    if not _should_translate_ocr_label(txt):
                        continue
                    px0, py0, px1, py1 = lbl["bbox_px"]
                    bg_rgb, fg_hex = _sample_label_colors(pix, px0, py0, px1, py1)
                    # Convert crop pixel coords back into PDF page points
                    pdf_rect = (
                        rect.x0 + px0 / scale,
                        rect.y0 + py0 / scale,
                        rect.x0 + px1 / scale,
                        rect.y0 + py1 / scale,
                    )
                    page_labels.append(
                        {
                            "img_id": img.id,
                            "img_bbox_pt": img.bbox_pt,
                            "text": txt,
                            "bbox_pt": pdf_rect,
                            "bg_rgb": bg_rgb,
                            "fg_hex": fg_hex,
                            "conf": lbl["conf"],
                        }
                    )
                    total_labels += 1
                if img_texts:
                    ocr_map[img.id] = " | ".join(img_texts)
                if not img.caption_text:
                    cap_ocr = _detect_ocr_caption_below_image(
                        page, img, d.content_images, tess, scale, omp_threads
                    )
                    if cap_ocr is not None:
                        img.caption_text = cap_ocr["text"]
                        img.caption_lines = cap_ocr["lines"]
                        img.caption_bbox = cap_ocr["norm_rect"]
                        img.caption_bbox_pt = cap_ocr["bbox_pt"]
                        img.caption_source = "ocr"
                        page_labels.append(cap_ocr)
                if pause_sec > 0:
                    time.sleep(min(pause_sec, 0.08))
            except Exception as exc:
                progress(f"OCR warning on page {d.page_number} image {img.id}: {exc}")
                continue
        if page_labels:
            ocr_labels_by_page[d.page_number] = page_labels
    progress(f"OCR found {total_labels} translatable label(s) inside diagram images.")
    return ocr_map, ocr_labels_by_page


_PDF_LAYOUT_ENGINE = None


def _layout_engine_module():
    global _PDF_LAYOUT_ENGINE
    if _PDF_LAYOUT_ENGINE is None:
        import pdf_layout_engine as module

        _PDF_LAYOUT_ENGINE = module
    return _PDF_LAYOUT_ENGINE


def _qt_layout_engine(layout_engine: str) -> tuple[bool, str]:
    mode = (layout_engine or "auto").strip().lower()
    if mode in ("pymupdf", "insert_htmlbox", "off"):
        return False, "pymupdf"
    try:
        module = _layout_engine_module()
    except Exception as exc:
        return False, f"pymupdf (engine unavailable: {exc})"
    if not module.layout_engine_ready():
        return False, "pymupdf (QtWebEngine host not initialized on the GUI thread)"
    return True, "qt-webengine-harfbuzz"


def _extract_page_bytes(doc: "fz.Document", index: int) -> bytes:
    tmp = fz.open()
    try:
        tmp.insert_pdf(doc, from_page=index, to_page=index)
        return tmp.tobytes()
    finally:
        tmp.close()


def _layout_blocks_for_page(jobs, ocr_labels, page_number, page):
    module = _layout_engine_module()
    LayoutBlock = module.LayoutBlock
    blocks = []
    for idx, (grp, new_text, _box) in enumerate(jobs):
        rect = grp["rect"]
        pw = max(1.0, float(page.rect.width))
        ph = max(1.0, float(page.rect.height))
        is_banner_title = (
            rect.y1 < ph * 0.24
            and float(grp["size"]) >= 16.0
            and not grp.get("is_caption")
        )
        top_right = (
            not is_banner_title
            and rect.x1 > pw * 0.9
            and rect.y1 < ph * 0.22
            and rect.x0 > pw * 0.58
        )
        if grp.get("is_caption") or is_banner_title:
            align = "center"
        elif top_right:
            align = "right"
        else:
            align = "left"
        # Use expanded room rect when available for non-banner paragraphs so long Bengali fits nicely
        blk_rect = (rect.x0, rect.y0, rect.x1, rect.y1)
        if is_banner_title:
            blk_rect = (min(rect.x0, pw * 0.10), max(0.0, rect.y0 - 4.0), max(rect.x1, pw * 0.92), min(ph * 0.24, rect.y1 + 4.0))
        elif _box is not None and not grp.get("is_caption"):
            blk_rect = (rect.x0, rect.y0, max(rect.x1, _box.x1), max(rect.y1, min(_box.y1, rect.y1 + max(10.0, float(grp["size"]) * 1.4))))
        blocks.append(
            LayoutBlock(
                rect=blk_rect,
                text=new_text,
                size_pt=float(grp["size"]),
                color=grp["color"],
                bold=bool(grp["bold"]),
                bullet=grp.get("bullet", ""),
                align=align,
                block_id=f"p{page_number + 1}-t{idx}",
                source_text=grp["text"],
                is_caption=bool(grp.get("is_caption")),
                is_title=is_banner_title,
            )
        )
    for idx, lbl in enumerate(ocr_labels or []):
        translated = lbl.get("translated_bn") or ""
        if not translated.strip():
            continue
        lr = fz.Rect(lbl["bbox_pt"])
        ir = fz.Rect(lbl["img_bbox_pt"])
        pad_x = max(2.5, lr.height * 0.28)
        pad_y = max(2.0, lr.height * 0.22)
        cover = fz.Rect(
            max(ir.x0 + 1, lr.x0 - pad_x),
            max(ir.y0 + 1, lr.y0 - pad_y),
            min(ir.x1 - 1, lr.x1 + pad_x),
            min(ir.y1 - 1, lr.y1 + pad_y),
        )
        if cover.width < 6 or cover.height < 5:
            continue
        bn_chars = max(1, len(translated.strip()))
        fs_by_w = (max(cover.width, lr.width * 1.3) / (bn_chars * 0.56)) * (1.65 if " " in translated.strip() else 1.0)
        est_fs = max(4.0, min(14.0, lr.height * 0.80, fs_by_w))
        blocks.append(
            LayoutBlock(
                rect=(cover.x0, cover.y0, cover.x1, cover.y1),
                text=translated,
                size_pt=est_fs,
                color=lbl.get("fg_hex") or "#0f172a",
                bold=True,
                align="center",
                block_id=f"p{page_number + 1}-ocr{idx}",
                source_text=lbl["text"],
                redact=False,
                is_ocr=True,
                bg_rgb=lbl.get("bg_rgb"),
                fg_hex=lbl.get("fg_hex"),
            )
        )
    return blocks


def process_document(
    src: str | Path,
    out: str | Path | None = None,
    progress: Callable[[str], None] = print,
    test: bool = False,
    detect_only: bool = False,
    min_scale: float = 0.55,
    beam: int = 1,
    detection_config: DetectionConfig | None = None,
    use_ocr: bool = False,
    libreoffice_path: str | None = None,
    tesseract_path: str | None = None,
    pptx_native: bool = False,
    keep_converted_pdf: bool = False,
    on_detected: Callable[[str, list[PageDetection]], None] | None = None,
    cpu_mode: str = "fast",
    layout_engine: str = "auto",
    min_font_px: float = 9.0,
    run_stage2: bool = False,
    target_lang: str = "bn",
) -> dict:
    src_path = Path(src).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(f"File not found: {src_path}")

    ext = src_path.suffix.lower()
    temp_dir: Path | None = None
    pdf_src = src_path
    succeeded = False

    try:
        # Handle PowerPoint input (.ppt / .pptx)
        if ext in (".ppt", ".pptx"):
            if pptx_native and ext == ".pptx" and not detect_only:
                out_pptx = Path(out) if out else src_path.with_name(f"SLIDE DICTIONARY - {src_path.stem}.pptx")
                g_path = _find_glossary(src_path)
                tr = get_translator(g_path or "", test=test, progress=progress, cpu_mode=cpu_mode, target_lang=target_lang)
                progress("Translating editable PPTX directly (python-pptx)...")
                translate_pptx_native(src_path, out_pptx, tr, beam=beam, progress=progress)
                progress(f"Saved translated presentation: {out_pptx}")
                succeeded = True
                return {
                    "output": str(out_pptx),
                    "source_pdf": None,
                    "temp_dir": None,
                    "report_json": None,
                    "captions_csv": None,
                }

            temp_dir = Path(tempfile.mkdtemp(prefix="slidedictionary_ppt_"))
            pdf_src = convert_presentation_to_pdf(
                src_path,
                out_dir=temp_dir,
                libreoffice_path=libreoffice_path,
                progress=progress,
            )

        out_pdf = Path(out) if out else src_path.with_name(f"SLIDE DICTIONARY - {src_path.stem}.pdf")
        out_base = out_pdf.with_suffix("")

        original = fz.open(str(pdf_src))
        progress("Detecting real content images and under-image captions...")
        detections = analyze_pdf_pages(original, config=detection_config or DetectionConfig())

        pages_with_imgs = [d.page_number for d in detections if d.has_images]
        cap_count = sum(1 for d in detections for i in d.content_images if i.caption_text)
        progress(
            f"Detected images on {len(pages_with_imgs)} of {len(detections)} pages "
            f"({pages_with_imgs or 'none'}), {cap_count} caption(s) directly under images."
        )

        if on_detected is not None:
            try:
                on_detected(str(pdf_src), detections)
            except Exception:
                pass

        ocr_map: dict[str, str] = {}
        ocr_labels_by_page: dict[int, list[dict]] = {}
        if not use_ocr:
            progress("Image OCR skipped: tesseract.exe not found (put Tesseract in tools\\tesseract\\tesseract.exe to translate text inside images).")
        if use_ocr:
            ocr_map, ocr_labels_by_page = _run_optional_ocr(
                original, detections, tesseract_path, progress, cpu_mode=cpu_mode
            )

        if detect_only:
            report_json, captions_csv = _write_reports(
                out_base, src_path.name, detections, {}, ocr_map
            )
            original.close()
            progress(f"Detection complete!\n  Report: {report_json}\n  Captions CSV: {captions_csv}")
            succeeded = True
            return {
                "output": None,
                "source_pdf": str(pdf_src),
                "temp_dir": str(temp_dir) if (keep_converted_pdf and temp_dir) else None,
                "report_json": str(report_json),
                "captions_csv": str(captions_csv),
                "detections": detections,
                "translated_image_labels": {},
            }

        fdir = fonts(progress=progress)
        arch = fz.Archive(str(fdir))
        css = (
            "@font-face{font-family:h;src:url(HindSiliguri-Regular.ttf);}"
            "@font-face{font-family:h;src:url(HindSiliguri-Bold.ttf);font-weight:bold;}"
            "*{font-family:h;margin:0;padding:0;line-height:1.05;}"
        )
        g_path = _find_glossary(src_path)
        tr = get_translator(g_path or "", test=test, progress=progress, cpu_mode=cpu_mode, target_lang=target_lang)

        # Gather all paragraphs + all detected under-image captions + OCR labels inside images
        all_texts: list[str] = []
        for idx, det in enumerate(detections):
            cap_rects = [
                (img, fz.Rect(img.caption_bbox_pt))
                for img in det.content_images
                if img.caption_bbox_pt is not None
            ]
            for grp in paragraphs(original[idx], cap_rects):
                all_texts.append(grp["text"])
            for img in det.content_images:
                if img.caption_text:
                    all_texts.append(img.caption_text)
            for lbl in ocr_labels_by_page.get(det.page_number, []):
                all_texts.append(lbl["text"])

        progress("Preparing translation batch...")
        tr.prepare(all_texts, progress=progress, beam=beam)

        translated_captions: dict[str, str] = {}
        for det in detections:
            for img in det.content_images:
                if img.caption_text:
                    translated_captions[img.id] = tr(img.caption_text)

        translated_image_labels: dict[int, list[dict]] = {}
        for pnum, labels in ocr_labels_by_page.items():
            out_list: list[dict] = []
            for lbl in labels:
                bn_lbl = tr(lbl["text"])
                if bn_lbl and bn_lbl.strip() != lbl["text"].strip():
                    entry = dict(lbl)
                    entry["translated_bn"] = bn_lbl
                    out_list.append(entry)
            if out_list:
                translated_image_labels[pnum] = out_list
        if use_ocr:
            total_translated_lbls = sum(len(v) for v in translated_image_labels.values())
            progress(f"Translated {total_translated_lbls} text label(s) inside image(s) across {len(translated_image_labels)} page(s).")

        use_layout_engine = False
        engine_name = "pymupdf"
        if not detect_only:
            engine_ready, engine_label = _qt_layout_engine(layout_engine)
            if engine_ready:
                use_layout_engine = True
                engine_name = engine_label
            else:
                progress(f"Layout engine unavailable; using PyMuPDF path ({engine_label}).")

        result = fz.open()
        page_map: list[list[int]] = []
        qa_pages: list[dict] = []

        for n in range(len(original)):
            result.insert_pdf(original, from_page=n, to_page=n)
            page = result[-1]
            used = [len(result)]
            rest: list[str] = []
            det = detections[n]
            cap_rects = [
                (img, fz.Rect(img.caption_bbox_pt))
                for img in det.content_images
                if img.caption_bbox_pt is not None
            ]

            try:
                groups = paragraphs(page, cap_rects)
                jobs = []
                handled_cap_ids: set[str] = set()
                for grp in groups:
                    new_text = tr(grp["text"])
                    if grp.get("cap_id"):
                        handled_cap_ids.add(grp["cap_id"])
                        if grp["cap_id"] in translated_captions:
                            new_text = translated_captions[grp["cap_id"]]
                    if new_text != grp["text"]:
                        jobs.append((grp, new_text, room(page, grp, groups, det.content_images)))

                # Safety fallback: guarantee any detected under-image caption gets translated even if missed by block grouping
                for img in det.content_images:
                    if img.caption_text and img.caption_bbox_pt and img.caption_source != "ocr" and img.id not in handled_cap_ids:
                        new_cap = translated_captions.get(img.id, tr(img.caption_text))
                        if new_cap != img.caption_text:
                            crect = fz.Rect(img.caption_bbox_pt)
                            synth_grp = dict(
                                rect=crect,
                                text=img.caption_text,
                                size=11.0,
                                cell=None,
                                cellrect=None,
                                color="#0f172a",
                                bold=False,
                                bullet="",
                                is_caption=True,
                                cap_id=img.id,
                                cap_img_rect=fz.Rect(img.bbox_pt),
                            )
                            jobs.append((synth_grp, new_cap, room(page, synth_grp, groups, det.content_images)))

                engine_ok = False
                if use_layout_engine:
                    try:
                        blocks = _layout_blocks_for_page(
                            jobs, translated_image_labels.get(det.page_number, []), n, page
                        )
                        if blocks:
                            src_bytes = _extract_page_bytes(original, n)
                            shadow_rects = []
                            for ign in getattr(det, "ignored_images", []) or []:
                                if not getattr(ign, "is_text_overlay", False):
                                    continue
                                ir = fz.Rect(ign.bbox_pt)
                                # Only remove small raster shadows strictly overlapping translated banner titles
                                for b in blocks:
                                    if getattr(b, "is_title", False):
                                        br = fz.Rect(b.rect)
                                        if not (ir & br).is_empty and ir.height < page.rect.height * 0.25:
                                            shadow_rects.append((ir.x0, ir.y0, ir.x1, ir.y1))
                                            break
                            final_bytes, qa = _layout_engine_module().translate_page_with_layout(
                                src_bytes,
                                blocks,
                                min_font_px=float(min_font_px),
                                run_stage2=bool(run_stage2),
                                shadow_rects=shadow_rects or None,
                            )
                            new_doc = fz.open(stream=final_bytes, filetype="pdf")
                            try:
                                if new_doc.page_count != 1:
                                    raise RuntimeError("layout engine produced a multi-page page")
                                result.delete_page(len(result) - 1)
                                result.insert_pdf(new_doc)
                            finally:
                                new_doc.close()
                            used = [len(result)]
                            page_qa = {
                                "page": n + 1,
                                "flagged": bool(qa.get("flagged")),
                                "ok": bool(qa.get("ok")),
                                "engine": qa.get("engine", engine_name),
                                "issues": list(qa.get("issues") or []),
                                "warnings": list(qa.get("warnings") or []),
                                "overflowBlocks": list(qa.get("overflowBlocks") or []),
                                "smallTextBlocks": list(qa.get("smallTextBlocks") or []),
                                "overlapPairs": list(qa.get("overlapPairs") or []),
                                "stage2": qa.get("stage2"),
                            }
                            qa_pages.append(page_qa)
                            engine_ok = True
                            if page_qa["flagged"]:
                                progress(
                                    f"Page {n + 1}: layout engine finished with QA flags "
                                    f"({len(page_qa['issues'])} issue(s)); re-translate suggested."
                                )
                            else:
                                progress(f"Page {n + 1}: layout engine done.")
                    except Exception as exc:
                        progress(
                            f"Layout engine failed on page {n + 1} ({exc}); "
                            "falling back to the inline PyMuPDF path."
                        )
                        engine_ok = False

                if engine_ok:
                    page_map.append(used)
                    progress(f"{n + 1}/{len(original)}")
                    continue

                for grp, _, _ in jobs:
                    page.add_redact_annot(grp["rect"], fill=False)
                page.apply_redactions(
                    images=fz.PDF_REDACT_IMAGE_NONE,
                    graphics=fz.PDF_REDACT_LINE_ART_NONE,
                )
                fb_shadows = []
                for ign in getattr(det, "ignored_images", []) or []:
                    if not getattr(ign, "is_text_overlay", False):
                        continue
                    ir = fz.Rect(ign.bbox_pt)
                    for grp, _, _ in jobs:
                        if grp["rect"].y1 < page.rect.height * 0.24 and float(grp["size"]) >= 16.0:
                            if not (ir & grp["rect"]).is_empty and ir.height < page.rect.height * 0.25:
                                fb_shadows.append(ir)
                                break
                if fb_shadows:
                    for sr in fb_shadows:
                        page.add_redact_annot(sr, fill=False)
                    page.apply_redactions(
                        images=fz.PDF_REDACT_IMAGE_REMOVE,
                        graphics=fz.PDF_REDACT_LINE_ART_NONE,
                    )

                for grp, new_text, box in jobs:
                    body = html.escape((grp["bullet"] + "  " if grp["bullet"] else "") + new_text)
                    is_title = grp["rect"].y1 < page.rect.height * 0.24 and float(grp["size"]) >= 16.0 and not grp.get("is_caption")
                    top = (not is_title) and grp["rect"].x1 > page.rect.width * 0.9 and grp["rect"].y1 < page.rect.height * 0.22 and grp["rect"].x0 > page.rect.width * 0.58
                    if grp.get("is_caption") or is_title:
                        align = "center"
                    elif top:
                        align = "right"
                    else:
                        align = "left"
                    if grp["bold"]:
                        body = f"<b>{body}</b>"
                    snippet = (
                        f'<p style="font-size:{grp["size"] * 0.85}px;'
                        f'line-height:1.18;color:{grp["color"]};text-align:{align}">{body}</p>'
                    )
                    spare, _ = page.insert_htmlbox(box, snippet, css=css, archive=arch, scale_low=min(min_scale, 0.22))
                    if spare < 0:
                        rest.append(snippet)

                # Paint translated Bengali labels cleanly over text baked inside raster diagram images
                for lbl in translated_image_labels.get(det.page_number, []):
                    try:
                        img_r = fz.Rect(lbl["img_bbox_pt"])
                        lr = fz.Rect(lbl["bbox_pt"])
                        pad_x = max(2.5, lr.height * 0.28)
                        pad_y = max(2.0, lr.height * 0.22)
                        cover_rect = fz.Rect(
                            max(img_r.x0 + 1, lr.x0 - pad_x),
                            max(img_r.y0 + 1, lr.y0 - pad_y),
                            min(img_r.x1 - 1, lr.x1 + pad_x),
                            min(img_r.y1 - 1, lr.y1 + pad_y),
                        )
                        if cover_rect.width < 6 or cover_rect.height < 5:
                            continue
                        # Draw clean background patch matching surrounding diagram pixels
                        page.draw_rect(cover_rect, color=None, fill=lbl["bg_rgb"], overlay=True)

                        # Allow Bengali text slightly wider room than original English label inside the diagram
                        text_pad = max(6.0, lr.width * 0.22)
                        text_rect = fz.Rect(
                            max(img_r.x0 + 1, cover_rect.x0 - text_pad),
                            max(img_r.y0 + 1, cover_rect.y0 - 2),
                            min(img_r.x1 - 1, cover_rect.x1 + text_pad),
                            min(img_r.y1 - 1, cover_rect.y1 + max(4.0, lr.height * 0.35)),
                        )
                        bn_txt = lbl["translated_bn"].strip()
                        bn_chars = max(1, len(bn_txt))
                        fs_by_w = (text_rect.width / (bn_chars * 0.56)) * (1.65 if " " in bn_txt else 1.0)
                        est_fs = max(4.0, min(14.0, lr.height * 0.80, fs_by_w))
                        esc_bn = html.escape(bn_txt)
                        snippet = (
                            f'<p style="font-size:{est_fs:.1f}px;color:{lbl["fg_hex"]};'
                            f'font-weight:bold;line-height:1.24;text-align:center;">{esc_bn}</p>'
                        )
                        page.insert_htmlbox(text_rect, snippet, css=css, archive=arch, scale_low=0.18)
                    except Exception:
                        continue

                # Overflow text: try hard to fit on existing page area first.
                if rest:
                    # Last attempt: put overflow at bottom margin of current page with small scale.
                    overflow_story = "".join(rest)
                    rest = []
                    bottom_box = fz.Rect(page.rect.x0 + 36, page.rect.y1 - 72, page.rect.x1 - 36, page.rect.y1 - 18)
                    try:
                        spare2, _ = page.insert_htmlbox(bottom_box, overflow_story, css=css, archive=arch, scale_low=0.25)
                        if spare2 < 0:
                            rest = [overflow_story]
                    except Exception:
                        rest = [overflow_story]

                overflow_pages = 0
                while rest and overflow_pages < 2:
                    # Insert continuation immediately after this page (not at document end)
                    insert_at = used[-1]  # 0-based insert position
                    extra = result.new_page(pno=insert_at, width=page.rect.width, height=page.rect.height)
                    used.append(insert_at + 1)
                    story = "".join(rest)
                    rest = []
                    extra.insert_htmlbox(extra.rect + (36, 30, -36, -30), story, css=css, archive=arch, scale_low=0.25)
                    overflow_pages += 1
                    page = result[used[0] - 1]
            except Exception as exc:
                progress(f"Page {n + 1} had an issue ({exc}); keeping original page.")
                try:
                    # Roll back damaged/partial page(s) for this source page.
                    while len(result) >= used[0]:
                        result.delete_page(len(result) - 1)
                    result.insert_pdf(original, from_page=n, to_page=n)
                    used = [len(result)]
                    rest = []
                except Exception:
                    pass

            page_map.append(used)
            progress(f"{n + 1}/{len(original)}")
            if (n + 1) % 30 == 0 and n + 1 < len(original):
                result.save(str(out_pdf), garbage=0, deflate=False)

        result.subset_fonts()
        result.save(str(out_pdf), garbage=3, deflate=True)
        out_pdf.with_suffix(".map.json").write_text(json.dumps(page_map), encoding="utf-8")
        qa_json_path = str(out_base) + ".qa.json"
        qa_record = {
            "engine": engine_name,
            "minFontPx": float(min_font_px),
            "stage2Enabled": bool(run_stage2),
            "pages": qa_pages,
            "flaggedPages": [int(p.get("page", 0)) for p in qa_pages if p.get("flagged")],
        }
        try:
            Path(qa_json_path).write_text(
                json.dumps(qa_record, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception as exc:
            progress(f"Could not write QA report: {exc}")
            qa_json_path = None
        report_json, captions_csv = _write_reports(
            out_base, src_path.name, detections, translated_captions, ocr_map
        )
        original.close()
        result.close()
        progress(
            f"Done!\n  Translated PDF: {out_pdf}\n  Report JSON: {report_json}\n  Captions CSV: {captions_csv}"
        )
        if qa_json_path:
            progress(f"  QA report: {qa_json_path}")
        succeeded = True
        return {
            "output": str(out_pdf),
            "source_pdf": str(pdf_src),
            "temp_dir": str(temp_dir) if (keep_converted_pdf and temp_dir) else None,
            "report_json": str(report_json),
            "captions_csv": str(captions_csv),
            "qa_json": str(qa_json_path) if qa_json_path else None,
            "qa_pages": qa_pages,
            "layout_engine": engine_name,
            "min_font_px": float(min_font_px),
            "page_map": page_map,
            "detections": detections,
            "translated_captions": translated_captions,
            "translated_image_labels": translated_image_labels,
        }
    finally:
        if temp_dir and temp_dir.exists() and not (keep_converted_pdf and succeeded):
            shutil.rmtree(temp_dir, ignore_errors=True)


def translate_pdf(
    src: str | Path,
    out: str | Path | None = None,
    progress: Callable[[str], None] = print,
    test: bool = False,
    min_scale: float = 0.55,
    beam: int = 1,
):
    """Backward-compatible wrapper matching the original script signature."""
    res = process_document(
        src=src,
        out=out,
        progress=progress,
        test=test,
        min_scale=min_scale,
        beam=beam,
    )
    return Path(res["output"]), res["page_map"]


def main() -> None:
    if "--credits" in sys.argv:
        print(CREDITS)
        return

    parser = argparse.ArgumentParser(
        description="Slide Dictionary Offline Translator with Smart Image & Under-Image Caption Detection"
    )
    parser.add_argument("input", nargs="?", help="Path to PDF, PPT, or PPTX file")
    parser.add_argument("-o", "--output", help="Optional output file path")
    parser.add_argument("--test", action="store_true", help="Layout test without downloading AI model")
    parser.add_argument("--detect-only", action="store_true", help="Detect images & captions only (no translation)")
    parser.add_argument("--fast", action="store_true", help="Use beam=1 for faster CPU translation")
    parser.add_argument("--ocr", action="store_true", help="Optional Tesseract OCR for text baked inside images")
    parser.add_argument("--pptx-native", action="store_true", help="Translate .pptx directly via python-pptx")
    parser.add_argument("--keep-backgrounds", action="store_true", help="Do not ignore slide background images")
    parser.add_argument("--keep-shadows", action="store_true", help="Do not ignore text shadow/overlay rasters")
    parser.add_argument("--keep-dividers", action="store_true", help="Do not ignore thin decorative dividers")
    parser.add_argument("--include-masks", action="store_true", help="Include 1-bit stencil masks")
    parser.add_argument("--min-px", type=int, default=24, help="Minimum image dimension in pixels (default: 24)")
    parser.add_argument(
        "--cpu-mode",
        choices=["cool", "balanced", "fast"],
        default="fast",
        help="CPU load profile: fast (default, quickest), balanced, or cool (quiet fan)",
    )
    parser.add_argument("--libreoffice", help="Explicit path to soffice.exe or LibreOfficePortable.exe")
    parser.add_argument("--tesseract", help="Explicit path to tesseract.exe")
    parser.add_argument(
        "--layout-engine",
        choices=["auto", "qt-webengine", "pymupdf"],
        default="auto",
        help="PDF text layout engine (auto uses QtWebEngine/HarfBuzz when available)",
    )
    parser.add_argument(
        "--min-font-px",
        type=float,
        default=9.0,
        help="Minimum readable font size in CSS px before a block is flagged (default: 9)",
    )
    parser.add_argument(
        "--stage2",
        action="store_true",
        help="Run Stage 2 thumbnail/ONNX QA on pages flagged by Stage 1",
    )
    args = parser.parse_args()

    target = args.input
    if not target:
        from tkinter import Tk, filedialog

        Tk().withdraw()
        target = filedialog.askopenfilename(
            title="Select PDF, PPT, or PPTX file",
            filetypes=[("Documents", "*.pdf *.pptx *.ppt"), ("PDF", "*.pdf"), ("PowerPoint", "*.pptx *.ppt")],
        )
        if not target:
            return

    cfg = DetectionConfig(
        min_dimension_px=args.min_px,
        include_masks=args.include_masks,
        exclude_backgrounds=not args.keep_backgrounds,
        exclude_text_overlays=not args.keep_shadows,
        exclude_thin_dividers=not args.keep_dividers,
    )

    process_document(
        src=target,
        out=args.output,
        test=args.test,
        detect_only=args.detect_only,
        beam=1 if args.fast else 2,
        detection_config=cfg,
        use_ocr=args.ocr,
        libreoffice_path=args.libreoffice,
        tesseract_path=args.tesseract,
        pptx_native=args.pptx_native,
        cpu_mode=args.cpu_mode,
        layout_engine=args.layout_engine,
        min_font_px=args.min_font_px,
        run_stage2=args.stage2,
    )


if __name__ == "__main__":
    main()
