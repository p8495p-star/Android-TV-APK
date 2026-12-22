#!/usr/bin/env python3
"""Remove the slideshow photo-count cap on the phone, TV storage and USB import."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()


def replace_once(path: Path, old: str, new: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    if new in source and old not in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source match in {path}, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")


def replace_method(path: Path, start_marker: str, end_marker: str, new_method: str,
                   required_tokens: tuple[str, ...], label: str) -> None:
    source = path.read_text(encoding="utf-8")
    if new_method.strip() in source:
        return
    if source.count(start_marker) != 1 or source.count(end_marker) != 1:
        raise SystemExit(f"{label}: method anchors changed in {path}; refusing a broad edit")
    start = source.index(start_marker)
    end = source.index(end_marker, start + len(start_marker))
    if end <= start:
        raise SystemExit(f"{label}: invalid method boundaries in {path}")
    old_method = source[start:end]
    missing = [token for token in required_tokens if token not in old_method]
    if missing:
        raise SystemExit(f"{label}: expected cap markers not found in {path}: {missing}")
    path.write_text(source[:start] + new_method.rstrip() + "\n\n" + source[end:], encoding="utf-8")


# Phone: remove the picker limit and upload in small batches to avoid retaining
# every selected image in memory at once.
dart = ROOT / "lib/screens/launcher_edit_screen.dart"
dart_source = dart.read_text(encoding="utf-8")
if "import 'dart:typed_data';" not in dart_source:
    if "import 'dart:io';\n" not in dart_source:
        raise SystemExit("Cannot find the Dart import anchor for Uint8List.")
    dart_source = dart_source.replace(
        "import 'dart:io';\n",
        "import 'dart:io';\nimport 'dart:typed_data';\n",
        1,
    )
    dart.write_text(dart_source, encoding="utf-8")

new_add_photos = """  Future<void> _addPhotos() async {
    List<XFile> picked;
    try {
      picked = await ImagePicker().pickMultiImage(maxWidth: 1920, maxHeight: 1920, imageQuality: 92);
    } catch (e) {
      AppLog.error('pick photos', e);
      _snack(tr('Нет доступа к фото. Разрешите его в настройках телефона.'));
      return;
    }
    if (picked.isEmpty) return;

    // No application count limit. Read and send small batches so a large selection
    // does not keep every JPEG in phone memory at the same time.
    const batchSize = 8;
    final total = picked.length;
    var uploaded = 0;
    setState(() => _photoStep = tr('Отправляем фото {0} из {1}…', [1, total]));
    try {
      for (var start = 0; start < total; start += batchSize) {
        final end = start + batchSize < total ? start + batchSize : total;
        final batch = <Uint8List>[];
        for (final x in picked.sublist(start, end)) {
          try {
            final bytes = await x.readAsBytes();
            if (bytes.isNotEmpty) batch.add(bytes);
          } catch (e) {
            AppLog.error('read photo', e);
          }
        }
        if (batch.isEmpty) continue;

        final batchOffset = start;
        await ref.read(adbServiceProvider).addPhotos(widget.tv, batch, onProgress: (done, batchTotal) {
          if (mounted && done < batchTotal) {
            setState(() => _photoStep = tr('Отправляем фото {0} из {1}…', [batchOffset + done + 1, total]));
          }
        });
        uploaded += batch.length;
      }
      if (uploaded == 0) {
        _snack(tr('Не удалось прочитать фото. Выберите другое.'));
      } else {
        HapticFeedback.mediumImpact();
        _snack(tr('Фото добавлены: {0}', [uploaded]));
      }
    } on AdbException catch (e) {
      AppLog.error('photos', e);
      _snack(e.message);
    } catch (e) {
      AppLog.error('photos', e);
      _snack(tr('Не получилось: телевизор не отвечает.'));
    }
    if (mounted) setState(() => _photoStep = null);
    await _load();
  }"""
replace_method(
    dart,
    "  Future<void> _addPhotos() async {",
    "  Future<void> _pickPhoto() async {",
    new_add_photos,
    ("limit: 30", "picked.take(30)", "adbServiceProvider"),
    "Phone slideshow picker",
)

old_help = """        Text(tr('До 30 фото. Они уменьшаются до 1920 пикселей и занимают немного места.'),
            style: TextStyle(color: AppColors.fgMuted, fontSize: 12, height: 1.4))"""
new_help = """        Text(tr('Количество фото не ограничено. Они уменьшаются до 1920 пикселей и занимают немного места.'),
            style: TextStyle(color: AppColors.fgMuted, fontSize: 12, height: 1.4))"""
replace_once(dart, old_help, new_help, "Phone slideshow limit label")

# TV storage: remove the hard maximum and automatic deletion of older photos.
launcher_src = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher"
photos = launcher_src / "Photos.java"
replace_once(
    photos,
    " * sends them already scaled to ≤1920 px (a few hundred KB each), at most [MAX]; only the\n",
    " * sends them already scaled to ≤1920 px (a few hundred KB each). Only the\n",
    "Photo storage comment",
)
replace_once(photos, "    static final int MAX = 30;\n\n", "", "Photo MAX constant")
replace_once(
    photos,
    """    /** Keeps the newest [MAX]. */
    static void trim(Context c) {
        List<File> all = list(c);
        for (int i = 0; i < all.size() - MAX; i++) {
            //noinspection ResultOfMethodCallIgnored
            all.get(i).delete();
        }
    }

""",
    "",
    "Photo auto-trim method",
)

# TV USB import: accept the whole selection and copy each file on the worker thread.
files_activity = launcher_src / "FilesActivity.java"
replace_once(
    files_activity,
    """        status.setText(wallpaper ? T.t("Выберите фото для фона главного экрана.")
                : T.f("Фото для фоторамки и заставки (до {0}). Сейчас: {1}.", Photos.MAX, Photos.count(this)));""",
    """        status.setText(wallpaper ? T.t("Выберите фото для фона главного экрана.")
                : T.f("Фото для фоторамки и заставки. Сейчас: {0}.", Photos.count(this)));""",
    "USB photo count label",
)
new_usb_method = """    private void addPhotos(List<File> files) {
        if (busy) return;
        busy = true;
        // Snapshot the complete selection; photos are copied one at a time on the worker thread.
        final List<File> take = new ArrayList<>(files);
        new Thread(() -> {
            int done = 0;
            for (int i = 0; i < take.size(); i++) {
                final int n = i + 1;
                runOnUiThread(() -> status.setText(T.f("Добавляем фото: {0} из {1}…", n, take.size())));
                if (copyScaled(take.get(i), Photos.newFile(this))) done++;
            }
            final int added = done;
            runOnUiThread(() -> {
                busy = false;
                prefs.bumpPhotos();
                Toast.makeText(this, T.f("Добавлено фото: {0}", added), Toast.LENGTH_SHORT).show();
                if (dir != null) show(dir);
            });
        }).start();
    }"""
replace_method(
    files_activity,
    "    private void addPhotos(List<File> files) {",
    "    /** Decodes [src]",
    new_usb_method,
    ("Photos.MAX", "int room =", "files.subList(0, Math.min(room, files.size()))"),
    "USB slideshow import",
)

# Upload batches must only bump the TV photo revision, never trim the directory.
receiver = launcher_src / "ConfigReceiver.java"
replace_once(
    receiver,
    """        if (intent.hasExtra("photos")) {
            String what = intent.getStringExtra("photos");
            if ("clear".equals(what)) Photos.clear(context); else Photos.trim(context);
            p.bumpPhotos();
        }""",
    """        if (intent.hasExtra("photos")) {
            if ("clear".equals(intent.getStringExtra("photos"))) Photos.clear(context);
            // Upload batches only bump the revision. Never trim older slideshow photos.
            p.bumpPhotos();
        }""",
    "Photo upload broadcast trim",
)

# Keep the localization source-of-truth arrays and launcher status dictionaries in sync.
l10n = ROOT / "tools/l10n"
old_photo_help = "До 30 фото. Они уменьшаются до 1920 пикселей и занимают немного места."
new_photo_help = "Количество фото не ограничено. Они уменьшаются до 1920 пикселей и занимают немного места."
key_file = l10n / "keys.json"
keys = json.loads(key_file.read_text(encoding="utf-8"))
if keys.count(old_photo_help) != 1:
    raise SystemExit("Expected one old photo-help key in tools/l10n/keys.json.")
photo_help_index = keys.index(old_photo_help)
keys[photo_help_index] = new_photo_help
key_file.write_text(json.dumps(keys, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

array_translations = {
    "tr_en.json": "No fixed photo-count limit. Photos are scaled down to 1920 pixels and take little space.",
    "tr_fr.json": "Aucune limite fixe sur le nombre de photos. Elles sont réduites à 1920 pixels et prennent peu de place.",
    "tr_uk.json": "Кількість фото не обмежена. Вони зменшуються до 1920 пікселів і займають небагато місця.",
}
arrays_updated = 0
for path in l10n.glob("tr_*.json"):
    values = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(values, list) or len(values) != len(keys):
        raise SystemExit(f"{path.name}: translation array length does not match keys.json.")
    values[photo_help_index] = array_translations.get(path.name, new_photo_help)
    path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    arrays_updated += 1
if arrays_updated == 0:
    raise SystemExit("No phone translation arrays were updated.")

old_status_key = "Фото для фоторамки и заставки (до {0}). Сейчас: {1}."
new_status_key = "Фото для фоторамки и заставки. Сейчас: {0}."
obsolete_error_key = "В фоторамке уже {0} фото — сначала уберите лишние."
launcher_translations = 0
launcher_l10n = l10n / "launcher"
for path in launcher_l10n.glob("*.json"):
    data = json.loads(path.read_text(encoding="utf-8"))
    if old_status_key not in data and obsolete_error_key not in data:
        continue
    updated = {}
    for key, value in data.items():
        if key == obsolete_error_key:
            continue
        if key == old_status_key:
            value = re.sub(r"\s*[（(][^（）()]*\{0\}[^（）()]*[）)]", "", value)
            value = value.replace("{1}", "{0}")
            key = new_status_key
        updated[key] = value
    path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    launcher_translations += 1
if launcher_translations == 0:
    raise SystemExit("No launcher photo-count translation dictionaries were updated.")

# Fail closed if any slideshow-specific cap remains. Keep the unrelated 30-track
# local-music playlist limit unchanged.
dart_check = dart.read_text(encoding="utf-8")
photos_check = photos.read_text(encoding="utf-8")
files_check = files_activity.read_text(encoding="utf-8")
receiver_check = receiver.read_text(encoding="utf-8")
keys_check = key_file.read_text(encoding="utf-8")
if "limit: 30" in dart_check or "picked.take(30)" in dart_check:
    raise SystemExit("Phone slideshow picker still contains a 30-photo cap.")
if "static final int MAX = 30;" in photos_check or "void trim(Context c)" in photos_check:
    raise SystemExit("TV slideshow storage still contains a 30-photo cap.")
if "Photos.MAX" in files_check or "Photos.trim" in receiver_check:
    raise SystemExit("TV/USB slideshow import still contains a 30-photo cap.")
if old_photo_help in dart_check or old_photo_help in keys_check or old_status_key in files_check:
    raise SystemExit("A slideshow label still advertises the 30-photo cap.")
if "files = files.take(30).toList();" not in dart_check:
    raise SystemExit("The unrelated local-music playlist limit changed unexpectedly.")

print("Slideshow photo cap removed: phone picker, batched phone upload, TV storage and USB import.")
print(f"Updated {arrays_updated} phone translation arrays and {launcher_translations} launcher dictionaries.")
