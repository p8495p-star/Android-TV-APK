#!/usr/bin/env python3
"""Hide the radio TextView during slideshow without changing radio playback."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
radio = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher/FrameRadio.java"
source = radio.read_text(encoding="utf-8")

gone = "        label.setVisibility(View.GONE);"
if gone not in source:
    anchor = "        started = true;\n"
    if source.count(anchor) != 1:
        raise SystemExit("Cannot find unique FrameRadio.start() activation point.")
    source = source.replace(anchor, anchor + gone + "\n", 1)

source, visible_count = re.subn(
    r"(?m)^[ \t]*label\.setVisibility\(View\.VISIBLE\);\s*\n",
    "",
    source,
)
source, text_count = re.subn(
    r"(?m)^[ \t]*label\.setText\(.*?\);\s*\n",
    "",
    source,
)

if "label.setVisibility(View.VISIBLE)" in source or "label.setText(" in source:
    raise SystemExit("Radio overlay label is still being shown or updated.")

# Do not remove the media player work while silencing its overlay.
required = [
    "prepared.setVolume(volume, volume);",
    "prepared.start();",
    "private void playCurrent()",
    "applyActiveVolume",
]
missing = [item for item in required if item not in source]
if missing:
    raise SystemExit("Radio playback guard failed; missing: " + ", ".join(missing))

if visible_count not in (0, 2):
    raise SystemExit(f"Expected 0 or 2 visible-label calls, found {visible_count}")
if text_count not in (0, 6):
    raise SystemExit(f"Expected 0 or 6 station/status labels, found {text_count}")

radio.write_text(source, encoding="utf-8")
print(
    "Radio overlay: station/status label is hidden; "
    f"removed {visible_count} show calls and {text_count} text updates. Playback remains wired."
)
