# Slide Dictionary — GitHub Auto-Update Guide

Your desktop app now automatically checks your GitHub repository
(`shaikmimshoad/slidedictionary`, branch `main`) every time a user opens
`SlideDictionary.bat`.

## How to Push an Update to All Users

### Option A — Upload files directly on GitHub.com (no tools needed)
1. Upload/edit your changed files in `shaikmimshoad/slidedictionary` on the `main` branch.
   - If you edited React UI files in `web_ui/src/`, also upload the rebuilt `web_ui/dist/` folder so users do **not** need Node.js.
2. Open `version.json` on GitHub and increase `"build"` by 1 (for example, `200` -> `201`).
3. Commit your changes. The next time any user launches `SlideDictionary.bat`, it downloads and applies the update automatically.

### Option B — One-click from your PC (`publish_update.bat`)
1. Double-click `publish_update.bat` inside your project folder.
2. Enter a short note and press Enter — it bumps `version.json`, rebuilds `web_ui/dist/` (if installed), commits, and pushes to GitHub automatically.

## What Is Protected on User PCs
Updates **never** overwrite or delete:
- `.venv/` / `venv/` (Python environment)
- `tools/` (Tesseract OCR, LibreOffice Portable)
- `models/` (offline translation models)
- `user_data/`, `data/`, `backups/`, `*.db`, `*.sqlite*` (user courses, PDFs, history)
- `.env`, `office_tools_config.json`, `.sd_update_state.json`, `*.log`

## Safety & Opt-Out
- Uses HTTPS only from official GitHub hosts (`raw.githubusercontent.com`, `codeload.github.com`).
- Strictly blocks older builds (no accidental downgrades), unsafe archive paths, and symlinks.
- Backs up replaced files to `.sd_update_backup/` and rolls back automatically if anything fails.
- Set `SLIDEDICT_AUTO_UPDATE=0` to temporarily disable update checks.
