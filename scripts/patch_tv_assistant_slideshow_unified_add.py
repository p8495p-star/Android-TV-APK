#!/usr/bin/env python3
"""Use one mixed image/video picker for slideshow uploads."""
from __future__ import annotations

import json
import sys
import subprocess
import re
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


def replace_between(path: Path, start: str, end: str, replacement: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if replacement.strip() in text:
        return
    a = text.find(start)
    if a >= 0:
        # Replace an existing implementation, even if other call sites mention the same method.
        b = text.find(end, a + len(start))
        if b < 0:
            raise SystemExit(f"{label}: cannot find the end of the existing method in {path}")
        updated = text[:a] + replacement.rstrip() + "\n\n" + text[b:]
    else:
        # First installation: insert the combined picker immediately before the video uploader.
        b = text.find(end)
        if b < 0:
            raise SystemExit(f"{label}: cannot find the video uploader insertion point in {path}")
        updated = text[:b] + replacement.rstrip() + "\n\n" + text[b:]
    path.write_text(updated, encoding="utf-8")


# Bind by the callback rather than the surrounding Row layout: the video patch may
# change that layout while keeping the same photo-add callback.
source = screen.read_text(encoding="utf-8")
source, callback_count = re.subn(
    r"(?m)^([ \t]*)onPressed:\s*busy\s*\?\s*null\s*:\s*_addPhotos,\s*$",
    r"\1onPressed: busy ? null : _addSlideshowMedia,",
    source,
    count=1,
)
if callback_count == 0 and "_addSlideshowMedia" not in source:
    raise SystemExit("Cannot find the photo-add callback to bind to the mixed-media picker.")
if "Добавить фото и видео" not in source:
    source, label_count = re.subn(
        r"(?m)^([ \t]*)label:\s*Text\(tr\('Добавить фото'\)\),\s*$",
        r"\1label: Text(tr('Добавить фото и видео')),",
        source,
        count=1,
    )
    if label_count == 0:
        raise SystemExit("Cannot find the photo button label to rename for mixed-media selection.")
screen.write_text(source, encoding="utf-8")

source = screen.read_text(encoding="utf-8")
video_button = """        const Gap(8),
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
if video_button in source:
    source = source.replace(video_button, "", 1)
    screen.write_text(source, encoding="utf-8")
elif "onPressed: busy ? null : _addFrameVideos" in source:
    raise SystemExit("Separate video button layout changed; refusing a broad removal.")

mixed_picker = r'''  Future<void> _addSlideshowMedia() async {
    // One native picker returns a mixed list of images and videos. On Android this
    // uses the system Photo Picker, so both types can be selected in the same pass.
    List<XFile> selected;
    try {
      selected = await ImagePicker().pickMultipleMedia(
        maxWidth: 1920,
        maxHeight: 1920,
        imageQuality: 92,
        requestFullMetadata: false,
      );
    } catch (e) {
      AppLog.error('pick slideshow media', e);
      _snack(tr('Нет доступа к фото. Разрешите его в настройках телефона.'));
      return;
    }
    if (selected.isEmpty) return;

    const imageExtensions = {
      'jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'heic', 'heif', 'tif', 'tiff',
    };
    final videoExtensions = AdbPackageManager.frameVideoExtensions.toSet();
    final photos = <XFile>[];
    final videos = <XFile>[];
    var unsupported = 0;

    for (final file in selected) {
      final ext = file.name.contains('.') ? file.name.split('.').last.toLowerCase() : '';
      if (videoExtensions.contains(ext)) {
        videos.add(file);
      } else if (imageExtensions.contains(ext)) {
        photos.add(file);
      } else {
        unsupported++;
      }
    }

    var photosAdded = 0;
    var videosAdded = 0;
    String? photoError;
    String? videoError;

    // Photos are already resized/compressed by pickMultipleMedia. Send them in
    // small batches so a large selection never stays in RAM all at once.
    if (photos.isNotEmpty) {
      setState(() => _photoStep = tr('Отправляем фото {0} из {1}…', [1, photos.length]));
      try {
        const batchSize = 8;
        final api = ref.read(adbServiceProvider);
        for (var start = 0; start < photos.length; start += batchSize) {
          final end = start + batchSize < photos.length ? start + batchSize : photos.length;
          final batch = <Uint8List>[];
          for (final item in photos.sublist(start, end)) {
            try {
              final bytes = await item.readAsBytes();
              if (bytes.isNotEmpty) batch.add(bytes);
            } catch (e) {
              AppLog.error('read slideshow photo', e);
            }
          }
          if (batch.isEmpty) continue;
          final offset = start;
          await api.addPhotos(widget.tv, batch, onProgress: (done, total) {
            if (mounted && done < total) {
              setState(() => _photoStep = tr(
                'Отправляем фото {0} из {1}…',
                [offset + done + 1, photos.length],
              ));
            }
          });
          photosAdded += batch.length;
        }
        if (photosAdded == 0) {
          photoError = tr('Не удалось прочитать фото. Выберите другое.');
        }
      } on AdbException catch (e) {
        AppLog.error('slideshow photos', e);
        photoError = e.message;
      } catch (e) {
        AppLog.error('slideshow photos', e);
        photoError = tr('Не получилось: телевизор не отвечает.');
      }
    }

    // Videos are streamed from their XFile paths; they are never read completely into RAM.
    if (videos.isNotEmpty) {
      final streamFiles = <({String name, int length, Stream<List<int>> Function() open})>[];
      for (final item in videos) {
        try {
          final length = await item.length();
          if (length <= 0) continue;
          streamFiles.add((
            name: item.name,
            length: length,
            open: () => item.openRead(),
          ));
        } catch (e) {
          AppLog.error('read slideshow video', e);
        }
      }

      if (streamFiles.isEmpty) {
        videoError = tr('Не удалось прочитать видео. Сохраните его в «Файлы» и попробуйте снова.');
      } else {
        setState(() => _videoStep = tr('Добавляем видео {0} из {1}…', [1, streamFiles.length]));
        try {
          videosAdded = await ref.read(adbServiceProvider).addFrameVideos(
            widget.tv,
            streamFiles,
            onProgress: (done, total) {
              if (mounted && done < total) {
                setState(() => _videoStep = tr(
                  'Добавляем видео {0} из {1}…',
                  [done + 1, total],
                ));
              }
            },
          );
        } on AdbException catch (e) {
          AppLog.error('slideshow videos', e);
          videoError = e.message;
        } catch (e) {
          AppLog.error('slideshow videos', e);
          videoError = tr('Не получилось: телевизор не отвечает.');
        }
      }
    }

    if (mounted) {
      setState(() {
        _photoStep = null;
        _videoStep = null;
      });
    }
    await _load();
    if (!mounted) return;

    if (photosAdded > 0) _snack(tr('Фото добавлены: {0}', [photosAdded]));
    if (videosAdded > 0) _snack(tr('Видео добавлены: {0}', [videosAdded]));
    if (unsupported > 0) {
      _snack('Пропущено неподдерживаемых файлов: $unsupported');
    }
    if (photoError != null) _snack(photoError);
    if (videoError != null) _snack(videoError);
  }

'''
replace_between(
    screen,
    "  Future<void> _addSlideshowMedia() async {",
    "  Future<void> _addFrameVideos() async {",
    mixed_picker,
    "Replace choice sheet with mixed media picker",
)

# Add the combined-action label to the localization source of truth when it is absent.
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
        path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    keys.append(key)
    keys_path.write_text(json.dumps(keys, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")

subprocess.run([sys.executable, str(ROOT / "tools/l10n/gen.py")], cwd=ROOT, check=True)

updated = screen.read_text(encoding="utf-8")
start = updated.index("  Future<void> _addSlideshowMedia() async {")
end = updated.index("  Future<void> _addFrameVideos() async {", start)
method_body = updated[start:end]
checks = {
    "one combined add button": "Добавить фото и видео" in updated and "_addSlideshowMedia" in updated,
    "single mixed picker": "pickMultipleMedia(" in method_body and "showModalBottomSheet" not in method_body,
    "photos and videos classified": "imageExtensions" in method_body and "videoExtensions" in method_body,
    "photo streaming batches": "api.addPhotos(widget.tv, batch" in method_body,
    "video upload remains streamed": "addFrameVideos(" in method_body and "item.openRead()" in method_body,
    "video picker is not called separately": "ImagePicker().pickVideo" not in method_body,
    "separate video button removed": "onPressed: busy ? null : _addFrameVideos" not in updated,
    "legacy photo and video handlers preserved": "Future<void> _addPhotos()" in updated and "Future<void> _addFrameVideos()" in updated,
}
failed = [name for name, ok in checks.items() if not ok]
if failed:
    raise SystemExit("Mixed slideshow picker validation failed: " + ", ".join(failed))
print("Slideshow: one system media picker selects photos and videos together; photos upload in batches and videos by stream.")
