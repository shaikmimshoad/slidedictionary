"""Slide Dictionary -- single desktop application.

Runs the SlideDictionary GUI. No browser extension and no native messaging.
"""
from __future__ import annotations

import os
import sys

# Make sibling modules importable regardless of launch directory.
_FROZEN = bool(getattr(sys, "frozen", False))
_HERE = os.path.dirname(os.path.abspath(sys.executable if _FROZEN else __file__))
_BUNDLE = getattr(sys, "_MEIPASS", _HERE)
for _cand in (_BUNDLE, _HERE, os.path.join(_BUNDLE, "translation_engine"), os.path.join(_HERE, "translation_engine")):
    if os.path.isdir(_cand) and _cand not in sys.path:
        sys.path.insert(0, _cand)

# QtWebEngine sandbox disabled inside the single app.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# Check GitHub for newer Slide Dictionary builds before importing slidedictionary,
# so updated Python files and web_ui/dist take effect on this exact launch.
if not _FROZEN:
    try:
        from auto_updater import auto_update_on_launch
        auto_update_on_launch()
    except Exception:
        pass

from slidedictionary import main  # noqa: E402

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
