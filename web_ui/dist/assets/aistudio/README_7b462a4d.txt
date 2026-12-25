# Read feature files (for Google AI Studio)

These are the files involved when the user presses **Read** in Slide Dictionary.

## Flow
1. english.html - Read button calls eadLessonFor() -> ridge.openSplitReader(originalPath, translatedPath)
2. slidediction.py - Bridge.openSplitReader() -> MainWindow.show_reader() creates ReaderPanel
3. eader_panel.py - the reader UI shown after pressing Read (pages, top bar, notes, page manager, re-translate)

## What to modify
Edit these files in Google AI Studio as you want, then send them back so they can be replaced in the project.

## Notes
- Main file to redesign/change: eader_panel.py
- Keep method names/signals used by slidediction.py (ReaderPanel, ack_requested, show_reader/close_reader integration) unless you also update slidediction.py.
