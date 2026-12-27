# Slide Dictionary Image-Translation Patch (v3)

This patch connects **image & diagram translation directly INSIDE your existing GitHub software (`shaikmimshoad/slidedictionary`)** — it is NOT a separate app.

## What was broken in Slide Dictionary & what this fixes

1. **Image OCR was never turned on (`slidedictionary.py`)**
   - All 4 calls to `_pt.process_document(...)` now pass `use_ocr=bool(_pt.find_tesseract())`.
   - The 4th call (single-page re-translate) now also uses your QtWebEngine `layout_engine`, `min_font_px`, and `run_stage2`.
   - `_doc_cache_key` now tracks `ocr=0/1` and `TRANSLATION_MEMORY_VERSION` is bumped to `bn-opus-v3-ocr`, so old cached PDFs without image translation are automatically replaced instead of reused.

2. **Colored diagram ovals & tiny labels were missed (`office_tools.py` + `slidedictionary_translate.py`)**
   - `find_tesseract()` now checks `tools\tesseract\tesseract.exe`, `tools\Tesseract-OCR\tesseract.exe`, `tesseract\tesseract.exe`, `%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe`, Program Files, and `PATH`.
   - `ocr_image_lines_tsv()` now runs **two upscaled passes**: normal high-contrast (dark text on light diagrams like `Raw Data`) + **inverted high-contrast** (white text inside dark blue/red/navy ovals like `Communication`, `Hardware`, `Servers`, `Database`, `Internet`, `Security`, `Network`, `Software`, `Support`, `Applications`, `Information Technology`), merged cleanly with overlap dedup and 2-line box joining.
   - `_sample_label_colors()` uses a safe clamped 1px ring + interior corners so colored ovals keep their real fill color and never throw out-of-bounds errors that silently dropped images.
   - Progress bar now clearly reports if `tesseract.exe` is missing, any OCR warning, and the exact count of image labels translated.

3. **Repetition loops (`জাতীয় ব্যবস্থা জাতীয় ব্যবস্থা ...`) (`slidedictionary_translate.py`)**
   - Raises `repetition_penalty=1.22`, adds `no_repeat_ngram_size=3`, dynamic output length cap, `_dedup_repetition()`, list-line splitting, and filters poisoned entries from SQLite translation memory.

4. **Orange banner ghost text, shifted titles & clipped Bengali text (`pdf_layout_engine.py` + `slidedictionary_translate.py`)**
   - Fixes the invalid double `@font-face@font-face` CSS bug that broke `HindSiliguri-Regular.ttf`.
   - Flex-centers banner titles vertically and removes tiny overlapping raster shadow images behind titles (keeping the orange photo banner untouched).
   - Allows sentences/captions to shrink cleanly down to `5.5px` (and diagram labels down to `3.5px`) with `overflow-wrap: break-word` and taller Bengali line height so nothing is cut off.

5. **Slide footers falsely treated as image captions (`image_detector.py`)**
   - Blocks repeated bottom-edge footers (`CSC 103`, author name, etc.) from being grabbed as captions.

## How to put this into your `slidedictionary` folder

1. Extract this ZIP directly into your **`slidedictionary`** repo folder (the folder with `SlideDictionary.bat` and `translation_engine\`).
2. Replace these **5 files** inside `slidedictionary\translation_engine\`:
   - `slidedictionary.py`
   - `slidedictionary_translate.py`
   - `pdf_layout_engine.py`
   - `image_detector.py`
   - `office_tools.py`
3. Make sure `tesseract.exe` is installed (or placed in `slidedictionary\tools\tesseract\tesseract.exe`).
4. Run **`SlideDictionary.bat`** — your existing Slide Dictionary app will now translate PPT/PDF **including text inside images and diagrams**!
5. Push to GitHub:
   ```bat
   git add translation_engine LICENSE THIRD_PARTY_NOTICES.md
   git commit -m "Enable and fix OCR image translation inside Slide Dictionary"
   git push
   ```
