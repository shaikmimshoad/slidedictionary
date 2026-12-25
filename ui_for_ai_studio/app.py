"""Slide Dictionary -- single desktop application.

Runs the SlideDictionary GUI. No browser extension and no native messaging.
"""
from __future__ import annotations

import os
import sys

# Make sibling modules importable regardless of launch directory.
_HERE = os.path.dirname(os.path.abspath(__file__))
if not os.path.exists(os.path.join(_HERE, "slidediction.py")):
    _ENGINE = os.path.join(_HERE, "translation_engine")
    if os.path.exists(os.path.join(_ENGINE, "slidediction.py")):
        sys.path.insert(0, _ENGINE)

# QtWebEngine sandbox disabled inside the single app.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from slidediction import main  # noqa: E402

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
