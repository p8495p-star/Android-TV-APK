#!/usr/bin/env python3
"""Replace separate photo/video add controls with one media picker."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
screen = ROOT / "lib/screens/launcher_edit_screen.dart"


def once(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text and old not in text:
        return
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor in {path}, got {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


# The video patch adds a second button. Keep the two upload implementations but expose
# them through a single action so the photo-frame panel has one unified media entry point.
once(
    screen,
    "              label: Text(tr('Добавить фото')),\n              onPressed: busy ? null : _addPhotos,",
    "              label: Text(tr('Добавить фото и видео')),\n              onPressed: busy ? null : _addSlideshowMedia,",
    "Unify slideshow photo and video add action",
)

source = screen.read_text(encoding="utf-8")
video_start = """        const Gap(8),
        SizedBox(
          width: double.infinity,
          child: OutlinedButton.icon(
            style: OutlinedButton.styleFrom(
              foregroundColor: AppColors.fg,
              side: BorderSide(color: AppColors.cardBd),
            ),
            icon: const Icon(Icons.video_library_outlined, size: 18),
            label: Text(tr('Добавить видео')),
            onPressed: busy ? null : _addFrameVideos,
          ),
        ),
"""
if video_start in source:
    source = source.replace(video_start, "", 1)
    screen.write_text(source, encoding="utf-8")
elif "onPressed: busy ? null : _addFrameVideos" in source:
    raise SystemExit("Separate video button layout changed; refusing a broad removal.")

method = r'''  Future<void> _addSlideshowMedia() async {
    final choice = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: AppColors.card,
      builder: (sheetContext) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              leading: const Icon(Icons.photo_library_outlined),
              title: Text(tr('Добавить фото')),
              onTap: () => Navigator.pop(sheetContext, 'photos'),
            ),
            ListTile(
              leading: const Icon(Icons.video_library_outlined),
              title: Text(tr('Добавить видео')),
              onTap: () => Navigator.pop(sheetContext, 'videos'),
            ),
          ],
        ),
      ),
    );
    if (!mounted || choice == null) return;
    if (choice == 'photos') {
      await _addPhotos();
    } else if (choice == 'videos') {
      await _addFrameVideos();
    }
  }

'''
anchor = "  Future<void> _addFrameVideos() async {"
source = screen.read_text(encoding="utf-8")
if method.strip() not in source:
    if source.count(anchor) != 1:
        raise SystemExit("Cannot find _addFrameVideos() method anchor.")
    screen.write_text(source.replace(anchor, method + anchor, 1), encoding="utf-8")

# A single source key is enough; gen.py fills generated dictionaries with the fallback key.
keys_path = ROOT / "tools/l10n/keys.json"
keys = json.loads(keys_path.read_text(encoding="utf-8"))
key = "Добавить фото и видео"
if key not in keys:
    langs = json.loads((ROOT / "tools/l10n/langs.json").read_text(encoding="utf-8"))
    expected = len(keys)
    for lang in langs:
        path = ROOT / f"tools/l10n/tr_{lang}.json"
        values = json.loads(path.read_text(encoding="utf-8"))
        if len(values) != expected:
            raise SystemExit(f"{path.name}: expected {expected} translations, found {len(values)}")
        values.append("Add photos and videos" if lang == "en" else "")
        path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    keys.append(key)
    keys_path.write_text(json.dumps(keys, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

import subprocess
subprocess.run([sys.executable, str(ROOT / "tools/l10n/gen.py")], cwd=ROOT, check=True)

updated = screen.read_text(encoding="utf-8")
checks = {
    "one combined add button": "Добавить фото и видео" in updated and "_addSlideshowMedia" in updated,
    "photo upload retained": "Future<void> _addPhotos()" in updated,
    "video upload retained": "Future<void> _addFrameVideos()" in updated,
    "bottom sheet has both choices": "Navigator.pop(sheetContext, 'photos')" in updated and "Navigator.pop(sheetContext, 'videos')" in updated,
    "separate video button removed": "onPressed: busy ? null : _addFrameVideos" not in updated,
}
failed = [name for name, ok in checks.items() if not ok]
if failed:
    raise SystemExit("Unified slideshow media picker validation failed: " + ", ".join(failed))
print("Slideshow: one Add photos and videos button opens a choice sheet; both upload flows are retained.")
