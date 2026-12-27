"""Create a permanent, self-owned backup of opus-mt-en-to-bn (Apache-2.0).

Run this ONCE on your PC:
1. If you already have model_bn/ cached locally (in this folder, translation_engine/,
   or ~/.slidedictionary/model_bn/), it copies it cleanly into ./model_bn/.
2. Otherwise it downloads shhossain/opus-mt-en-to-bn and converts it to
   CTranslate2 int8 directly into ./model_bn/.
3. It writes ./model_bn/MODEL_INFO.json with SHA-256 hashes and creates
   ./model_bn.zip so you can upload it to your own GitHub Release:
     https://github.com/shaikmimshoad/slidedictionary/releases
   Then paste that Release ZIP URL into models_config.json ->
   "bn_model_release_zip_url". After that, your software NEVER depends on
   shhossain/opus-mt-en-to-bn or Hugging Face again.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "translation_engine"
HOME = Path.home() / ".slidedictionary"
DEST_DIR = ROOT / "model_bn"
OUT_ZIP = ROOT / "model_bn.zip"
SOURCE_REPO = "shhossain/opus-mt-en-to-bn"
REQUIRED_FILES = ("model.bin", "source.spm", "target.spm")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_valid_bn_dir(path: Path) -> bool:
    return path.is_dir() and all((path / f).is_file() for f in REQUIRED_FILES)


def _find_existing_bn_dir() -> Path | None:
    for cand in (DEST_DIR, ENGINE / "model_bn", HOME / "model_bn"):
        if _is_valid_bn_dir(cand):
            return cand
    return None


def _copy_dir_clean(src: Path, dst: Path) -> None:
    if src.resolve() == dst.resolve():
        return
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def _download_and_convert(dst: Path) -> None:
    print(f"Downloading {SOURCE_REPO} (Apache-2.0) and converting to CTranslate2 int8...")
    tmp = Path(tempfile.mkdtemp(prefix="sd_bn_convert_"))
    try:
        from huggingface_hub import snapshot_download
        raw_dir = tmp / "hf_raw"
        snapshot_download(SOURCE_REPO, local_dir=str(raw_dir))

        out_dir = tmp / "ct2_out"
        converter = shutil.which("ct2-transformers-converter")
        if converter:
            cmd = [
                converter,
                "--model", str(raw_dir),
                "--output_dir", str(out_dir),
                "--quantization", "int8",
                "--force",
            ]
        else:
            cmd = [
                sys.executable, "-m", "ctranslate2.converters.transformers",
                "--model", str(raw_dir),
                "--output_dir", str(out_dir),
                "--quantization", "int8",
                "--force",
            ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0:
            raise RuntimeError(
                "CTranslate2 conversion failed. Install required converter packages once with: "
                "pip install ctranslate2 transformers sentencepiece torch huggingface_hub"
            )
        # Ensure SentencePiece files are present alongside model.bin
        for spm_name in ("source.spm", "target.spm"):
            src_spm = raw_dir / spm_name
            dst_spm = out_dir / spm_name
            if src_spm.is_file() and not dst_spm.is_file():
                shutil.copy2(src_spm, dst_spm)
        if not _is_valid_bn_dir(out_dir):
            raise RuntimeError(f"Converted folder missing required files: {REQUIRED_FILES}")
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(out_dir, dst)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _write_manifest(folder: Path) -> dict:
    hashes = {}
    for fp in sorted(folder.iterdir()):
        if fp.is_file() and fp.name != "MODEL_INFO.json":
            hashes[fp.name] = {
                "size": fp.stat().st_size,
                "sha256": _sha256(fp),
            }
    info = {
        "model": SOURCE_REPO,
        "format": "ctranslate2-int8",
        "license": "Apache-2.0",
        "files": hashes,
    }
    (folder / "MODEL_INFO.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    return info


def _build_release_zip(folder: Path, out_zip: Path) -> int:
    tmp = out_zip.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in sorted(folder.rglob("*")):
            if fp.is_file():
                arc = f"model_bn/{fp.relative_to(folder).as_posix()}"
                zf.write(fp, arcname=arc)
    os.replace(tmp, out_zip)
    return out_zip.stat().st_size


def main() -> int:
    print("=== Slide Dictionary Permanent Bengali Model Backup ===")
    existing = _find_existing_bn_dir()
    if existing:
        print(f"Found existing opus-mt-en-to-bn CTranslate2 model at: {existing}")
        _copy_dir_clean(existing, DEST_DIR)
    else:
        print("No local model_bn/ found yet.")
        _download_and_convert(DEST_DIR)

    info = _write_manifest(DEST_DIR)
    zip_bytes = _build_release_zip(DEST_DIR, OUT_ZIP)
    print(f"\n[OK] Permanent local copy saved: {DEST_DIR} ({len(info['files'])} files)")
    print(f"[OK] Release ZIP ready: {OUT_ZIP} ({zip_bytes / (1024 * 1024):.1f} MB)")
    print("\nNext step (so shhossain deleting their repo can NEVER break your software):")
    print("  1. Upload model_bn.zip to a GitHub Release in shaikmimshoad/slidedictionary")
    print("     (for example tag: model-bn-v1).")
    print("  2. Copy the direct HTTPS download link to model_bn.zip.")
    print('  3. Paste it into models_config.json under "bn_model_release_zip_url".')
    print("  4. Push models_config.json and bump version.json build so all users get it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
