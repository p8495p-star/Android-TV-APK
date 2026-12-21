#!/usr/bin/env python3
"""Rebrand the pinned TVCleanzer source release as TV Assistant.

The upstream URLs and third-party notice files are deliberately preserved.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(sys.argv[1]).resolve()
URL_RE = re.compile(r"""https?://[^\s"'<>]+""")
TEXT_SUFFIXES = {
    ".dart", ".java", ".kt", ".xml", ".gradle", ".kts", ".yaml", ".yml",
    ".json", ".md", ".txt", ".sh", ".ps1", ".properties", ".plist",
    ".entitlements", ".strings", ".swift", ".xcconfig", ".bat", ".cpp",
    ".h", ".m", ".mm", ".html", ".css", ".toml", ".ini"
}

def _replace_brand_tokens(segment: str) -> str:
    segment = segment.replace("com.tvcleanzer.tvcleanzer", "com.p8495pstar.tvassistant")
    segment = segment.replace("com.tvcleanzer.launcher", "com.p8495pstar.tvassistant.launcher")
    segment = segment.replace("com.tvcleanzer.app", "com.p8495pstar.tvassistant")
    segment = segment.replace("com.tvcleanzer", "com.p8495pstar.tvassistant")
    segment = segment.replace("TVCleanzer", "TV Assistant")
    segment = segment.replace("tvcleanzer", "tvassistant")
    segment = segment.replace("TVCLEANZER", "TVASSISTANT")
    return segment

def replace_non_url_text(text: str) -> str:
    # Transform every text segment, not only the prefix before the first URL.
    # Preserve matched URLs byte-for-byte, including upstream links in credits/docs.
    pieces = []
    cursor = 0
    for match in URL_RE.finditer(text):
        pieces.append(_replace_brand_tokens(text[cursor:match.start()]))
        pieces.append(match.group(0))
        cursor = match.end()
    pieces.append(_replace_brand_tokens(text[cursor:]))
    return "".join(pieces)

# Guard against regressions in URL-aware replacement.
_probe = "TVCleanzer https://example.com/tvcleanzer TVCleanzer"
_expected_probe = "TV Assistant https://example.com/tvcleanzer TV Assistant"
if replace_non_url_text(_probe) != _expected_probe:
    raise SystemExit("URL-preserving rebrand self-test failed.")

def remove_empty_parents(path: Path, stop: Path) -> None:
    parent = path.parent
    while parent != stop and stop in parent.parents:
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent

def move_package_tree(old: Path, new: Path) -> None:
    if not old.exists():
        return
    new.parent.mkdir(parents=True, exist_ok=True)
    if new.exists():
        raise RuntimeError(f"Refusing to overwrite package tree: {new}")
    shutil.move(str(old), str(new))
    remove_empty_parents(old, ROOT)

def make_brand_assets() -> None:
    icon_dir = ROOT / "assets" / "icon"
    icon_dir.mkdir(parents=True, exist_ok=True)
    size = 512

    def draw_mark(draw: ImageDraw.ImageDraw, offset=(0, 0), scale=1.0, color=(240, 248, 255, 255)):
        ox, oy = offset
        def p(v): return int(v * scale)
        # A TV outline and a clear check mark: neutral, independent visual identity.
        draw.rounded_rectangle(
            (ox+p(76), oy+p(126), ox+p(436), oy+p(354)),
            radius=p(42), outline=color, width=max(4, p(18))
        )
        draw.rounded_rectangle(
            (ox+p(104), oy+p(154), ox+p(408), oy+p(326)),
            radius=p(24), outline=(98, 185, 255, 255), width=max(3, p(8))
        )
        draw.line(
            [(ox+p(178), oy+p(244)), (ox+p(226), oy+p(288)), (ox+p(330), oy+p(190))],
            fill=(97, 235, 206, 255), width=max(6, p(24)), joint="curve"
        )
        draw.line(
            [(ox+p(202), oy+p(372)), (ox+p(310), oy+p(372))],
            fill=color, width=max(4, p(16))
        )
        draw.line(
            [(ox+p(256), oy+p(355)), (ox+p(256), oy+p(372))],
            fill=color, width=max(4, p(16))
        )
        draw.line(
            [(ox+p(190), oy+p(106)), (ox+p(222), oy+p(78)),
             (ox+p(256), oy+p(106)), (ox+p(290), oy+p(78)),
             (ox+p(322), oy+p(106))],
            fill=color, width=max(3, p(9))
        )

    # Full-colour rounded app icon.
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pix = icon.load()
    for y in range(size):
        t = y / (size - 1)
        c1, c2 = (11, 17, 32), (27, 55, 94)
        c = tuple(round(c1[k] * (1-t) + c2[k] * t) for k in range(3)) + (255,)
        for x in range(size):
            pix[x, y] = c
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size-1, size-1), radius=108, fill=255)
    icon.putalpha(mask)
    draw_mark(ImageDraw.Draw(icon))
    icon.save(icon_dir / "icon.png")

    # Android adaptive foreground and background.
    fg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw_mark(ImageDraw.Draw(fg), offset=(42, 44), scale=0.84)
    fg.save(icon_dir / "icon_fg.png")
    bg = Image.new("RGBA", (size, size), (11, 17, 32, 255))
    bg.save(icon_dir / "icon_bg.png")
    icon.resize((512, 512), Image.Resampling.LANCZOS).save(icon_dir / "splash.png")

    # TV launcher icon.
    launcher_icon = ROOT / "launcher" / "res" / "mipmap-xhdpi" / "ic_launcher.png"
    launcher_icon.parent.mkdir(parents=True, exist_ok=True)
    icon.resize((192, 192), Image.Resampling.LANCZOS).save(launcher_icon)

    # Android TV banner, with the same mark and the new name.
    banner = Image.new("RGBA", (640, 360), (11, 17, 32, 255))
    bd = ImageDraw.Draw(banner)
    for y in range(360):
        t = y / 359
        c = tuple(round((11, 17, 32)[k] * (1-t) + (27, 55, 94)[k] * t) for k in range(3)) + (255,)
        bd.line((0, y, 639, y), fill=c)
    mark = icon.resize((224, 224), Image.Resampling.LANCZOS)
    banner.alpha_composite(mark, (40, 68))
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    font = ImageFont.truetype(font_path, 42) if Path(font_path).exists() else ImageFont.load_default()
    bd = ImageDraw.Draw(banner)
    bd.text((296, 135), "TV ASSISTANT", font=font, fill=(245, 249, 255, 255))
    banner_path = ROOT / "launcher" / "res" / "drawable-xhdpi" / "banner.png"
    banner_path.parent.mkdir(parents=True, exist_ok=True)
    banner.save(banner_path)


def replace_once(path: Path, old: str, new: str, label: str) -> None:
    content = path.read_text(encoding="utf-8")
    count = content.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected exactly one source match, found {count} in {path}")
    path.write_text(content.replace(old, new, 1), encoding="utf-8")


def patch_slideshow_photo_cap() -> None:
    """Remove the 30-photo cap on the phone and TV while retaining safe batching."""
    pubspec = ROOT / "pubspec.yaml"
    replace_once(pubspec, "version: 1.3.308+332", "version: 1.3.322+346", "App version bump")

    # Two Android plugins in the upstream lockfile moved to Dart JNI:
    # path_provider_android 2.3.0 and shared_preferences_android 2.5.0.
    # This Infinix Android 16 tombstone reports SIGSEGV with
    # "JNI is not initialized" on a Flutter worker. Keep the equivalent
    # pre-JNI implementations until the initialization regression is resolved.
    pubspec_source = pubspec.read_text(encoding="utf-8")
    if "dependency_overrides:" in pubspec_source:
        raise RuntimeError("Unexpected existing dependency_overrides; inspect before modifying.")
    pubspec.write_text(
        pubspec_source.rstrip()
        + "\n\ndependency_overrides:\n"
        + "  path_provider_android: 2.2.22\n"
        + "  shared_preferences_android: 2.4.28\n",
        encoding="utf-8",
    )
    app_log = ROOT / "lib/services/app_log.dart"
    replace_once(app_log, "const appVersion = '1.3.308';", "const appVersion = '1.3.322';", "In-app version constant")

    dart = ROOT / "lib/screens/launcher_edit_screen.dart"
    dart_source = dart.read_text(encoding="utf-8")
    if "import 'dart:typed_data';" not in dart_source:
        dart_source = dart_source.replace(
            "import 'dart:io';\n",
            "import 'dart:io';\nimport 'dart:typed_data';\n",
            1,
        )
        dart.write_text(dart_source, encoding="utf-8")

    old_method = """  Future<void> _addPhotos() async {
    List<XFile> picked;
    try {
      picked = await ImagePicker().pickMultiImage(maxWidth: 1920, maxHeight: 1920, imageQuality: 92, limit: 30);
    } catch (e) {
      AppLog.error('pick photos', e);
      _snack(tr('Нет доступа к фото. Разрешите его в настройках телефона.'));
      return;
    }
    if (picked.isEmpty) return;
    final bytes = <Uint8List>[];
    for (final x in picked.take(30)) {
      final b = await x.readAsBytes();
      if (b.isNotEmpty) bytes.add(b);
    }
    if (bytes.isEmpty) {
      _snack(tr('Не удалось прочитать фото. Выберите другое.'));
      return;
    }
    setState(() => _photoStep = tr('Отправляем фото {0} из {1}…', [1, bytes.length]));
    try {
      await ref.read(adbServiceProvider).addPhotos(widget.tv, bytes, onProgress: (done, total) {
        if (mounted && done < total) {
          setState(() => _photoStep = tr('Отправляем фото {0} из {1}…', [done + 1, total]));
        }
      });
      HapticFeedback.mediumImpact();
      _snack(tr('Фото добавлены: {0}', [bytes.length]));
    } on AdbException catch (e) {
      AppLog.error('photos', e);
      _snack(e.message);
    } catch (e) {
      AppLog.error('photos', e);
      _snack(tr('Не получилось: телевизор не отвечает.'));
    }
    if (mounted) setState(() => _photoStep = null);
    await _load();
  }

"""
    new_method = """  Future<void> _addPhotos() async {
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
  }

"""
    replace_once(dart, old_method, new_method, "Phone photo picker")
    replace_once(
        dart,
        """        Text(tr('До 30 фото. Они уменьшаются до 1920 пикселей и занимают немного места.'),
            style: TextStyle(color: AppColors.fgMuted, fontSize: 12, height: 1.4))""",
        """        Text(tr('Количество фото не ограничено. Они уменьшаются до 1920 пикселей и занимают немного места.'),
            style: TextStyle(color: AppColors.fgMuted, fontSize: 12, height: 1.4))""",
        "Phone slideshow limit label",
    )

    # The TV-side storage used to discard older images once it reached 30.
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

    files_activity = launcher_src / "FilesActivity.java"
    replace_once(
        files_activity,
        """        status.setText(wallpaper ? T.t("Выберите фото для фона главного экрана.")
                : T.f("Фото для фоторамки и заставки (до {0}). Сейчас: {1}.", Photos.MAX, Photos.count(this)));""",
        """        status.setText(wallpaper ? T.t("Выберите фото для фона главного экрана.")
                : T.f("Фото для фоторамки и заставки. Сейчас: {0}.", Photos.count(this)));""",
        "USB photo count label",
    )
    replace_once(
        files_activity,
        """        int room = Photos.MAX - Photos.count(this);
        if (room <= 0) {
            Toast.makeText(this, T.f("В фоторамке уже {0} фото — сначала уберите лишние.", Photos.MAX), Toast.LENGTH_LONG).show();
            return;
        }
        busy = true;
        final List<File> take = files.subList(0, Math.min(room, files.size()));""",
        """        busy = true;
        // Snapshot the complete selection; photos are copied one at a time on the worker thread.
        final List<File> take = new ArrayList<>(files);""",
        "USB photo import cap",
    )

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
            // Adding photos only bumps the revision. Never trim older slideshow images.
            p.bumpPhotos();
        }""",
        "Photo trim broadcast",
    )

    # Keep localization keys aligned with the revised Russian source strings.
    l10n = ROOT / "tools/l10n"
    old_photo_help = "До 30 фото. Они уменьшаются до 1920 пикселей и занимают немного места."
    new_photo_help = "Количество фото не ограничено. Они уменьшаются до 1920 пикселей и занимают немного места."
    key_file = l10n / "keys.json"
    keys = json.loads(key_file.read_text(encoding="utf-8"))
    if old_photo_help not in keys:
        raise RuntimeError("The slideshow photo-help key was not found in tools/l10n/keys.json.")
    photo_help_index = keys.index(old_photo_help)
    keys[photo_help_index] = new_photo_help
    key_file.write_text(json.dumps(keys, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    array_translations = {
        "tr_en.json": "No fixed photo-count limit. Photos are scaled down to 1920 pixels and take little space.",
        "tr_fr.json": "Aucune limite fixe sur le nombre de photos. Elles sont réduites à 1920 pixels et prennent peu de place.",
        "tr_uk.json": "Кількість фото не обмежена. Вони зменшуються до 1920 пікселів і займають небагато місця.",
    }
    translated_arrays = 0
    for path in l10n.glob("tr_*.json"):
        try:
            values = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(values, list) or photo_help_index >= len(values):
            continue
        replacement = array_translations.get(path.name, new_photo_help)
        if values[photo_help_index] != replacement:
            values[photo_help_index] = replacement
            path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            translated_arrays += 1
    if translated_arrays == 0:
        raise RuntimeError("No phone slideshow localization arrays were updated.")

    # Launcher strings are key/value dictionaries; strip only the old parenthetical
    # cap and renumber the remaining current-count placeholder.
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
        raise RuntimeError("No launcher photo-count translation dictionaries were updated.")

    # Fail fast if any of the slideshow-specific caps survived. Keep the separate
    # 30-track music playlist limit intact; this request is only about slideshow photos.
    dart_check = dart.read_text(encoding="utf-8")
    photos_check = photos.read_text(encoding="utf-8")
    files_check = files_activity.read_text(encoding="utf-8")
    receiver_check = receiver.read_text(encoding="utf-8")
    version_check = pubspec.read_text(encoding="utf-8")
    app_log_check = app_log.read_text(encoding="utf-8")
    if "const appVersion = '1.3.322';" not in app_log_check:
        raise SystemExit("Internal appVersion is not aligned with pubspec.")
    if "limit: 30" in dart_check or "picked.take(30)" in dart_check:
        raise SystemExit("Phone slideshow photo picker still contains a 30-item cap.")
    if "Photos.MAX" in photos_check or "MAX = 30" in photos_check or "void trim(Context c)" in photos_check:
        raise SystemExit("TV slideshow storage still contains a 30-photo cap.")
    if "Photos.MAX" in files_check or "Photos.trim(context)" in receiver_check:
        raise SystemExit("TV/USB slideshow import still contains a 30-photo cap.")
    if old_photo_help in dart_check or old_status_key in files_check:
        raise SystemExit("A slideshow label still advertises the 30-photo cap.")
    if "version: 1.3.322+346" not in version_check:
        raise SystemExit("TV Assistant app version was not updated.")
    if "files = files.take(30).toList();" not in dart_check:
        raise SystemExit("The unrelated music playlist cap changed unexpectedly.")
    print("Slideshow photo cap removed: phone picker, phone upload, TV storage, and USB import.")


def patch_startup_error_dialog() -> None:
    """Show a Russian diagnostic dialog for startup, framework and async failures."""
    dart = ROOT / "lib/main.dart"
    source = dart.read_text(encoding="utf-8")

    if "import 'dart:async';" not in source:
        source = source.replace(
            "import 'widgets/whats_new_card.dart';",
            "import 'dart:async';\nimport 'dart:ui' show PlatformDispatcher;\n\nimport 'widgets/whats_new_card.dart';",
            1,
        )
    elif "import 'dart:ui' show PlatformDispatcher;" not in source:
        source = source.replace(
            "import 'dart:async';",
            "import 'dart:async';\nimport 'dart:ui' show PlatformDispatcher;",
            1,
        )

    replacement = r'''final GlobalKey<NavigatorState> _appNavigatorKey = GlobalKey<NavigatorState>();
Object? _queuedAppError;
StackTrace? _queuedAppErrorStack;
String _queuedAppErrorStage = 'Запуск приложения';
bool _appErrorDialogShowing = false;
String _currentStartupStage = 'Инициализация приложения';

void _reportAppError(String stage, Object error, StackTrace stack) {
  _queuedAppError = error;
  _queuedAppErrorStack = stack;
  _queuedAppErrorStage = stage;
  AppLog.error(stage, '$error\n$stack');
  WidgetsBinding.instance.addPostFrameCallback((_) => _showQueuedAppError());
}

void _showQueuedAppError() {
  if (_appErrorDialogShowing) return;
  final navigator = _appNavigatorKey.currentState;
  final error = _queuedAppError;
  if (navigator == null || error == null) return;

  _queuedAppError = null;
  final details = 'Этап: $_queuedAppErrorStage\n\n'
      'Ошибка: $error\n\n'
      'Стек вызовов:\n' + (_queuedAppErrorStack?.toString() ?? 'Не предоставлен');
  _appErrorDialogShowing = true;

  showDialog<void>(
    context: navigator.context,
    barrierDismissible: false,
    builder: (dialogContext) => AlertDialog(
      title: const Text('Ошибка TV Assistant'),
      content: SizedBox(
        width: 720,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxHeight: 520),
          child: SingleChildScrollView(
            child: SelectableText(
              details,
              style: const TextStyle(fontFamily: 'monospace', fontSize: 13),
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Clipboard.setData(ClipboardData(text: details)),
          child: const Text('Копировать ошибку'),
        ),
        TextButton(
          onPressed: () => Navigator.of(dialogContext).pop(),
          child: const Text('Закрыть'),
        ),
      ],
    ),
  ).whenComplete(() {
    _appErrorDialogShowing = false;
    if (_queuedAppError != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _showQueuedAppError());
    }
  });
}

void _installAppErrorHandlers() {
  FlutterError.onError = (details) {
    final context = [
      details.library,
      details.context?.toDescription(),
    ].whereType<String>().where((value) => value.isNotEmpty).join(', ');
    final stage = context.isEmpty ? 'Ошибка интерфейса' : 'Ошибка интерфейса: $context';
    _reportAppError(stage, details.exception, details.stack ?? StackTrace.current);
    FlutterError.presentError(details);
  };

  PlatformDispatcher.instance.onError = (error, stack) {
    _reportAppError('Необработанная ошибка платформы', error, stack);
    return true;
  };

  ErrorWidget.builder = (details) => Material(
        color: const Color(0xFF8B1E1E),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Text(
            'Ошибка отображения. Причина будет показана во всплывающем окне.',
            style: const TextStyle(color: Colors.white, fontSize: 16),
          ),
        ),
      );
}

void main() {
  runZonedGuarded(() async {
    WidgetsFlutterBinding.ensureInitialized();
    _installAppErrorHandlers();

    try {
      _currentStartupStage = 'Загрузка информации об изменениях';
      await WhatsNew.init();

      _currentStartupStage = 'Загрузка языковых настроек';
      initLanguage();

      _currentStartupStage = 'Загрузка имён телевизоров';
      await TvNames.load();

      _currentStartupStage = 'Настройка системных панелей';
      SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
      SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(
        statusBarColor: Colors.transparent,
        statusBarIconBrightness: Brightness.light,
        statusBarBrightness: Brightness.dark,
        systemNavigationBarColor: Colors.transparent,
        systemNavigationBarDividerColor: Colors.transparent,
        systemNavigationBarIconBrightness: Brightness.light,
        systemNavigationBarContrastEnforced: false,
      ));

      _currentStartupStage = 'Настройка ориентации экрана';
      await SystemChrome.setPreferredOrientations([
        DeviceOrientation.portraitUp,
        DeviceOrientation.portraitDown,
      ]);

      _currentStartupStage = 'Инициализация сервисов приложения';
      TipJar.instance.init();
      Supporter.instance.init();

      _currentStartupStage = 'Загрузка оформления приложения';
      await AppLookController.instance.init();

      _currentStartupStage = 'Показ главного экрана';
      runApp(const ProviderScope(child: TvCleanzerApp()));
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _currentStartupStage = 'Работа приложения';
      });
    } catch (error, stack) {
      final failedStage = _currentStartupStage;
      _reportAppError(failedStage, error, stack);
      runApp(_StartupFailureApp(stage: failedStage, error: error));
    }
  }, (error, stack) {
    _reportAppError(_currentStartupStage, error, stack);
  });
}

class _StartupFailureApp extends StatelessWidget {
  const _StartupFailureApp({required this.stage, required this.error});

  final String stage;
  final Object error;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      navigatorKey: _appNavigatorKey,
      debugShowCheckedModeBanner: false,
      home: Scaffold(
        backgroundColor: const Color(0xFF111827),
        body: SafeArea(
          child: Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.error_outline, color: Colors.redAccent, size: 56),
                  const SizedBox(height: 16),
                  const Text(
                    'TV Assistant не удалось запустить',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 12),
                  Text('Этап: $stage', style: const TextStyle(color: Colors.white70)),
                  const SizedBox(height: 8),
                  Text(error.toString(), textAlign: TextAlign.center,
                      style: const TextStyle(color: Colors.white)),
                  const SizedBox(height: 16),
                  ElevatedButton(
                    onPressed: _showQueuedAppError,
                    child: const Text('Показать подробности'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class TvCleanzerApp'''

    pattern = re.compile(r"Future<void> main\(\) async \{.*?\n\}\n\nclass TvCleanzerApp", re.S)
    source, count = pattern.subn(lambda _: replacement, source, count=1)
    if count != 1:
        raise RuntimeError("Could not replace the original main() startup sequence.")

    dart.write_text(source, encoding="utf-8")
    replace_once(
        dart,
        "      title: 'TV Assistant',\n",
        "      title: 'TV Assistant',\n      navigatorKey: _appNavigatorKey,\n",
        "Application navigator key for crash dialogs",
    )


    # A Flutter/Dart exception handler cannot catch a process death in Android
    # startup or a native SIGSEGV. Install a native Application handler and read
    # Android 11+ ApplicationExitInfo on the next launch.
    kotlin_dir = ROOT / "android/app/src/main/kotlin/com/p8495pstar/tvassistant"
    application_file = kotlin_dir / "TvAssistantApplication.kt"
    application_source = r'''package com.p8495pstar.tvassistant

import android.app.ActivityManager
import android.app.Application
import android.app.ApplicationExitInfo
import android.content.ContentValues
import android.os.Build
import android.os.Environment
import android.os.Process
import android.provider.MediaStore
import android.util.Log
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class TvAssistantApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        recordPreviousProcessExit()
        ensureStoredReportFile()

        val previousHandler = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, error ->
            try {
                val report = buildString {
                    appendLine("TV Assistant — необработанная ошибка Android")
                    appendLine("Версия приложения: 1.3.322")
                    appendLine("Устройство: ${Build.MANUFACTURER} ${Build.MODEL}")
                    appendLine("Android: ${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT})")
                    appendLine("Поток: ${thread.name}")
                    appendLine()
                    append(Log.getStackTraceString(error))
                }.take(MAX_REPORT_LENGTH)
                getSharedPreferences(PREFS_NAME, MODE_PRIVATE)
                    .edit()
                    .putString(REPORT_KEY, report)
                    .commit()
            } catch (_: Throwable) {
                // Never let diagnostics replace the original crash.
            }

            if (previousHandler != null) {
                previousHandler.uncaughtException(thread, error)
            } else {
                Process.killProcess(Process.myPid())
            }
        }
    }

    private fun saveReportToDownloads(report: String, fileName: String): String? {
        // Android 10+ allows writing into the public Downloads collection without storage permission.
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            return try {
                val dir = getExternalFilesDir(Environment.DIRECTORY_DOCUMENTS)
                    ?.let { File(it, "TV Assistant") } ?: return null
                if (!dir.exists() && !dir.mkdirs()) return null
                File(dir, fileName).writeText(report, Charsets.UTF_8)
                null
            } catch (e: Exception) {
                Log.e("TVAssistantCrash", "Cannot save private diagnostic file", e)
                null
            }
        }

        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, fileName)
            put(MediaStore.MediaColumns.MIME_TYPE, "text/plain")
            put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/TV Assistant")
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return null
        return try {
            contentResolver.openOutputStream(uri)?.use { output ->
                output.write(report.toByteArray(Charsets.UTF_8))
            } ?: throw IllegalStateException("Cannot open Downloads output stream")
            val published = ContentValues().apply {
                put(MediaStore.MediaColumns.IS_PENDING, 0)
            }
            contentResolver.update(uri, published, null, null)
            uri.toString()
        } catch (e: Exception) {
            contentResolver.delete(uri, null, null)
            Log.e("TVAssistantCrash", "Cannot save diagnostic file to Downloads", e)
            null
        }
    }

    private fun ensureStoredReportFile() {
        val prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE)
        val report = prefs.getString(REPORT_KEY, null)?.takeIf { it.isNotBlank() } ?: return
        if (!prefs.getString(REPORT_FILE_URI_KEY, null).isNullOrBlank()) return

        val fileName = "TV-Assistant-crash-${SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())}.txt"
        val fileContent = report + "\n\nФайл: Downloads/TV Assistant/$fileName"
        val fileUri = saveReportToDownloads(fileContent, fileName)
        val updatedReport = report + if (fileUri != null) {
            "\n\nОтчёт сохранён: Downloads/TV Assistant/$fileName"
        } else {
            "\n\nНе удалось сохранить файл в Downloads; текст отчёта доступен для копирования."
        }
        prefs.edit()
            .putString(REPORT_KEY, updatedReport)
            .putString(REPORT_FILE_URI_KEY, fileUri)
            .apply()
    }

    private fun recordPreviousProcessExit() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return
        try {
            val manager = getSystemService(ACTIVITY_SERVICE) as? ActivityManager ?: return
            val prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE)
            val lastProcessedTimestamp = prefs.getLong(LAST_EXIT_TIMESTAMP_KEY, 0L)
            val diagnosticReasons = setOf(
                ApplicationExitInfo.REASON_CRASH,
                ApplicationExitInfo.REASON_CRASH_NATIVE,
                ApplicationExitInfo.REASON_ANR,
                ApplicationExitInfo.REASON_LOW_MEMORY,
                ApplicationExitInfo.REASON_INITIALIZATION_FAILURE,
                ApplicationExitInfo.REASON_DEPENDENCY_DIED,
                ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE
            )
            // An app update or normal exit can be newer than the crash. Search the history
            // for the newest unprocessed diagnostic exit instead of inspecting only entry 0.
            val lastExit = manager.getHistoricalProcessExitReasons(packageName, 0, 10)
                .asSequence()
                .filter { it.timestamp > lastProcessedTimestamp }
                .filter { it.reason in diagnosticReasons }
                .maxByOrNull { it.timestamp } ?: return

            val reason = when (lastExit.reason) {
                ApplicationExitInfo.REASON_CRASH -> "Java/Kotlin crash"
                ApplicationExitInfo.REASON_CRASH_NATIVE -> "Нативный сбой (SIGSEGV/SIGABRT и т.п.)"
                ApplicationExitInfo.REASON_ANR -> "ANR: приложение не отвечало"
                ApplicationExitInfo.REASON_LOW_MEMORY -> "Android завершил процесс из-за нехватки памяти"
                ApplicationExitInfo.REASON_INITIALIZATION_FAILURE -> "Ошибка инициализации процесса"
                ApplicationExitInfo.REASON_DEPENDENCY_DIED -> "Завершился зависимый системный процесс"
                ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE -> "Превышено потребление системных ресурсов"
                else -> return
            }

            val trace = try {
                lastExit.traceInputStream?.bufferedReader()?.use { it.readText().take(12000) }
            } catch (e: Exception) {
                "Не удалось получить системный trace: $e"
            }

            val date = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)
                .format(Date(lastExit.timestamp))
            var report = buildString {
                appendLine("TV Assistant — Android зарегистрировал завершение предыдущего процесса")
                appendLine("Версия приложения: 1.3.322")
                appendLine("Устройство: ${Build.MANUFACTURER} ${Build.MODEL}")
                appendLine("Android: ${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT})")
                appendLine("Время: $date")
                appendLine("Причина: $reason (код ${lastExit.reason})")
                appendLine("Статус: ${lastExit.status}")
                appendLine("Описание Android: ${lastExit.description ?: "нет"}")
                appendLine("Память RSS: ${lastExit.rss} байт")
                if (!trace.isNullOrBlank()) {
                    appendLine()
                    appendLine("Системный trace:")
                    appendLine(trace)
                }
            }.take(MAX_REPORT_LENGTH)
            val fileName = "TV-Assistant-crash-${SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date(lastExit.timestamp))}.txt"
            val fileContent = report + "\n\nФайл: Downloads/TV Assistant/$fileName"
            val fileUri = saveReportToDownloads(fileContent, fileName)
            report += if (fileUri != null) {
                "\n\nОтчёт сохранён: Downloads/TV Assistant/$fileName"
            } else {
                "\n\nНе удалось сохранить файл в Downloads; текст отчёта доступен для копирования."
            }
            prefs.edit()
                .putLong(LAST_EXIT_TIMESTAMP_KEY, lastExit.timestamp)
                .putString(REPORT_KEY, report)
                .putString(REPORT_FILE_URI_KEY, fileUri)
                .apply()
        } catch (e: Exception) {
            Log.e("TVAssistantCrash", "Cannot read ApplicationExitInfo", e)
        }
    }

    companion object {
        const val PREFS_NAME = "tv_assistant_crash_report"
        const val REPORT_KEY = "last_report"
        const val REPORT_FILE_URI_KEY = "last_report_file_uri"
        const val LAST_EXIT_TIMESTAMP_KEY = "last_exit_timestamp"
        const val MAX_REPORT_LENGTH = 18000
    }
}
'''
    application_file.write_text(application_source, encoding="utf-8")

    manifest_path = ROOT / "android/app/src/main/AndroidManifest.xml"
    replace_once(
        manifest_path,
        'android:name="${applicationName}"',
        'android:name=".TvAssistantApplication"',
        "Native crash-reporting Application class",
    )
    manifest_source = manifest_path.read_text(encoding="utf-8")

    activity = kotlin_dir / "MainActivity.kt"
    activity_source = activity.read_text(encoding="utf-8")
    activity_source = activity_source.replace(
        "import android.app.Activity\n",
        "import android.app.Activity\nimport android.app.AlertDialog\nimport android.content.ClipData\nimport android.content.ClipboardManager\n",
        1,
    )
    activity.write_text(activity_source, encoding="utf-8")
    activity_block = r'''class MainActivity : FlutterActivity() {
    override fun onCreate(savedInstanceState: android.os.Bundle?) {
        super.onCreate(savedInstanceState)
        // The previous process may have died before Flutter could display its own dialog.
        window.decorView.post { showPreviousCrashIfAny() }
    }

    private fun showPreviousCrashIfAny() {
        val prefs = getSharedPreferences(TvAssistantApplication.PREFS_NAME, MODE_PRIVATE)
        val report = prefs.getString(TvAssistantApplication.REPORT_KEY, null)
            ?.takeIf { it.isNotBlank() } ?: return

        AlertDialog.Builder(this)
            .setTitle("Диагностика вылета TV Assistant")
            .setMessage(report)
            .setPositiveButton("Копировать") { _, _ ->
                val clipboard = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
                clipboard.setPrimaryClip(ClipData.newPlainText("TV Assistant crash report", report))
            }
            .setNeutralButton("Очистить") { _, _ ->
                prefs.edit().remove(TvAssistantApplication.REPORT_KEY).apply()
            }
            .setNegativeButton("Закрыть", null)
            .show()
    }

    companion object {'''
    if "showPreviousCrashIfAny" in activity_source:
        raise RuntimeError("Native crash dialog is already present in MainActivity.")
    replace_once(
        activity,
        "class MainActivity : FlutterActivity() {\n    companion object {",
        activity_block,
        "Native crash dialog injection",
    )
    activity_source = activity.read_text(encoding="utf-8")
    activity.write_text(activity_source, encoding="utf-8")


    # A lightweight native launcher gate runs before Flutter. It can show the
    # stored Android process-exit report even if Flutter fails during startup.
    gate_source = r'''package com.p8495pstar.tvassistant

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle

class CrashGateActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) routeToAppOrReport()
    }

    private fun routeToAppOrReport() {
        val prefs = getSharedPreferences(TvAssistantApplication.PREFS_NAME, MODE_PRIVATE)
        val report = prefs.getString(TvAssistantApplication.REPORT_KEY, null)
            ?.takeIf { it.isNotBlank() }

        if (report == null) {
            openMainApp()
            return
        }

        AlertDialog.Builder(this)
            .setTitle("TV Assistant: причина предыдущего вылета")
            .setMessage(report)
            .setPositiveButton("Отправить файл") { _, _ -> shareReport(report, prefs) }
            .setNeutralButton("Копировать текст") { _, _ ->
                runCatching {
                    val clipboard = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
                    clipboard.setPrimaryClip(ClipData.newPlainText("TV Assistant crash report", report))
                }
                clearReport(prefs)
                openMainApp()
            }
            .setNegativeButton("Открыть приложение") { _, _ ->
                clearReport(prefs)
                openMainApp()
            }
            .setOnCancelListener { finish() }
            .show()
    }

    private fun shareReport(report: String, prefs: android.content.SharedPreferences) {
        val uri = prefs.getString(TvAssistantApplication.REPORT_FILE_URI_KEY, null)?.let(Uri::parse)
        val send = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_SUBJECT, "TV Assistant — отчёт об ошибке")
            putExtra(Intent.EXTRA_TEXT, report)
            if (uri != null) {
                putExtra(Intent.EXTRA_STREAM, uri)
                clipData = ClipData.newUri(contentResolver, "TV Assistant crash report", uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
        }
        clearReport(prefs)
        startActivity(Intent.createChooser(send, "Отправить отчёт об ошибке"))
        finish()
    }

    private fun clearReport(prefs: android.content.SharedPreferences) {
        prefs.edit()
            .remove(TvAssistantApplication.REPORT_KEY)
            .remove(TvAssistantApplication.REPORT_FILE_URI_KEY)
            .apply()
    }

    private fun openMainApp() {
        startActivity(Intent(this, MainActivity::class.java))
        finish()
    }
}
'''
    gate_file = kotlin_dir / "CrashGateActivity.kt"
    gate_file.write_text(gate_source, encoding="utf-8")

    # Move the MAIN/LAUNCHER intent filter from FlutterActivity to the native gate.
    launcher_filter = """            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
"""
    replace_once(manifest_path, launcher_filter, "", "Move launcher intent filter from FlutterActivity")
    manifest_source = manifest_path.read_text(encoding="utf-8")
    gate_manifest = """        <activity
            android:name=".CrashGateActivity"
            android:exported="true"
            android:label="TV Assistant"
            android:theme="@style/LaunchTheme">
            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
        </activity>
"""
    service_marker = '        <service\n            android:name=".MirrorService"'
    if manifest_source.count(service_marker) != 1:
        raise RuntimeError("Could not locate the MirrorService manifest insertion point.")
    manifest_source = manifest_source.replace(service_marker, gate_manifest + service_marker, 1)
    manifest_path.write_text(manifest_source, encoding="utf-8")

    # Work around native GPU-driver crashes on some Mali Android 16 devices:
    # use Flutter's Skia renderer instead of the default Impeller/Vulkan path.
    replace_once(
        manifest_path,
        '    </application>',
        '        <meta-data\n'
        '            android:name="io.flutter.embedding.android.EnableImpeller"\n'
        '            android:value="false" />\n'
        '    </application>',
        "Disable Impeller for Mali compatibility test",
    )
    manifest_source = manifest_path.read_text(encoding="utf-8")
    if 'android:name="io.flutter.embedding.android.EnableImpeller"' not in manifest_source:
        raise SystemExit("Impeller opt-out was not written to AndroidManifest.xml.")
    if 'android:value="false"' not in manifest_source:
        raise SystemExit("Impeller must be disabled for the Mali compatibility test.")

    if 'android:name=".CrashGateActivity"' not in manifest_source:
        raise SystemExit("Native crash gate is not registered.")
    if manifest_source.count('android.intent.action.MAIN') != 1 or manifest_source.count('android.intent.category.LAUNCHER') != 1:
        raise SystemExit("Expected exactly one launcher intent filter after adding CrashGateActivity.")
    if "class CrashGateActivity" not in gate_source or "openMainApp()" not in gate_source:
        raise SystemExit("Native crash gate source is incomplete.")

    if 'android:name=".TvAssistantApplication"' not in manifest_source:
        raise SystemExit("Native Application class is not registered in AndroidManifest.xml.")
    for token in ("REASON_CRASH_NATIVE", "getHistoricalProcessExitReasons", "setDefaultUncaughtExceptionHandler"):
        if token not in application_source:
            raise SystemExit(f"Native crash handler missing: {token}")
    for token in ("showPreviousCrashIfAny", "Диагностика вылета TV Assistant", "Копировать"):
        if token not in activity_source:
            raise SystemExit(f"Native crash dialog missing: {token}")
    print("Native Android crash diagnostics installed; Impeller disabled to test Mali GPU compatibility on Android 16.")

    check = dart.read_text(encoding="utf-8")
    required = [
        "runZonedGuarded",
        "PlatformDispatcher.instance.onError",
        "FlutterError.onError",
        "_StartupFailureApp",
        "Ошибка TV Assistant",
        "Копировать ошибку",
        "navigatorKey: _appNavigatorKey",
    ]
    missing = [item for item in required if item not in check]
    if missing:
        raise SystemExit(f"Startup diagnostics check failed; missing: {missing}")
    print("Startup diagnostics installed: startup exceptions, Flutter UI errors and uncaught async errors show a detailed dialog.")


def patch_manual_connect_diagnostics() -> None:
    """Explain per-app ADB authorization and distinguish TCP, auth and pairing failures."""
    dart = ROOT / "lib/widgets/manual_connect.dart"
    source = dart.read_text(encoding="utf-8")

    if "import 'dart:async';" not in source:
        source = source.replace(
            "import 'package:flutter/material.dart';",
            "import 'dart:async';\nimport 'dart:io';\n\nimport 'package:flutter/material.dart';",
            1,
        )
    elif "import 'dart:io';" not in source:
        source = source.replace(
            "import 'dart:async';",
            "import 'dart:async';\nimport 'dart:io';",
            1,
        )
    if "import '../services/adb_client.dart';" not in source:
        source = source.replace(
            "import '../services/adb_package_manager.dart';",
            "import '../services/adb_client.dart';\nimport '../services/adb_package_manager.dart';",
            1,
        )
    source = source.replace(
        "import '../screens/pair_screen.dart' show AddrFormatter;",
        "import '../screens/pair_screen.dart';",
        1,
    )

    old_state = """  bool _busy = false;
  String? _error;"""
    new_state = """  bool _busy = false;
  bool _awaitingApproval = false;
  String? _error;

  String _connectionError(Object error, String host, int port) {
    if (error is SocketException) {
      final os = error.osError?.message ?? error.message;
      final lines = <String>[
        'Не удалось открыть TCP-соединение с $host:$port.',
        if (os.trim().isNotEmpty) os,
        if (port == 5555)
          'Если на ТВ включена «Беспроводная отладка» (Google TV / Android 11+), порт 5555 не подходит. Вернитесь назад и выберите «Подключить по коду»: после сопряжения нужен порт с главного экрана «Беспроводная отладка».',
        'Проверьте, что телефон и ТВ находятся в одной сети Wi-Fi, а VPN на телефоне выключен.',
      ];
      if (os.toLowerCase().contains('operation not permitted')) {
        lines.add('Android запретил доступ к локальной сети. Проверьте разрешение «Устройства поблизости» для TV Assistant в настройках приложений.');
      }
      return lines.join('\\n');
    }
    if (error is AdbAuthException || error is AdbException) {
      final detail = error is AdbException ? error.message : error.toString();
      final lower = detail.toLowerCase();
      if (lower.contains('timed out waiting for approval')) {
        return 'Телевизор ответил, но не получил разрешение для TV Assistant. На ТВ примите запрос «Разрешить отладку?» и включите «Всегда разрешать с этого устройства». У TV Assistant отдельный ADB-ключ: разрешение, выданное оригинальному TVCleanzer, автоматически не переносится.';
      }
      if (lower.contains('did not respond') || lower.contains('network debugging')) {
        return 'TCP-порт доступен не как ADB. Проверьте, что включена именно «Отладка по сети» на порту 5555. Для Google TV / Android 11+ используйте «Подключить по коду».\\nДетали: $detail';
      }
      return 'Телевизор ответил, но ADB-подключение не завершилось. Проверьте запрос авторизации на экране ТВ.\\nДетали: $detail';
    }
    if (error is TimeoutException) {
      return 'Телевизор не ответил за отведённое время. Проверьте IP, порт и доступность ТВ в той же сети Wi-Fi.\\nДетали: $error';
    }
    return 'Не удалось подключиться к $host:$port.\\nДетали: $error';
  }"""
    if source.count(old_state) != 1:
        raise RuntimeError("Manual-connect state block changed; refusing to patch.")
    source = source.replace(old_state, new_state, 1)

    old_connect = """  Future<void> _connect() async {
    final a = ManualTvs.parse(_addr.text);
    if (a == null) {
      return setState(() => _error = tr('Введите IP-адрес телевизора, например 192.168.1.50'));
    }
    setState(() { _busy = true; _error = null; });
    try {
      final tv = await ref
          .read(adbServiceProvider)
          .getDeviceInfo(a.$1, port: a.$2)
          .timeout(const Duration(seconds: 80));
      await ManualTvs.remember(a.$1, a.$2);
      await ref.read(currentTvProvider.notifier).select(tv);
      ref.read(discoveryProvider.notifier).add(tv);
      if (mounted) Navigator.pop(context, tv);
    } catch (e) {
      AppLog.error('manual connect ${a.$2}', e);
      if (mounted) {
        setState(() => _error = tr('Не удалось подключиться к {0}. Проверьте адрес, что отладка включена и что на экране телевизора нажали «Разрешить».', [_addr.text.trim()]));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }"""
    new_connect = """  Future<void> _connect() async {
    final a = ManualTvs.parse(_addr.text);
    if (a == null) {
      return setState(() => _error = tr('Введите IP-адрес телевизора, например 192.168.1.50'));
    }
    setState(() { _busy = true; _awaitingApproval = false; _error = null; });
    try {
      final tv = await ref
          .read(adbServiceProvider)
          .getDeviceInfo(
            a.$1,
            port: a.$2,
            onAwaitingApproval: () {
              if (mounted) setState(() => _awaitingApproval = true);
            },
          )
          .timeout(const Duration(seconds: 80));
      await ManualTvs.remember(a.$1, a.$2);
      await ref.read(currentTvProvider.notifier).select(tv);
      ref.read(discoveryProvider.notifier).add(tv);
      if (mounted) Navigator.pop(context, tv);
    } catch (e) {
      AppLog.error('manual connect ${a.$2}', e);
      if (mounted) {
        setState(() => _error = _connectionError(e, a.$1, a.$2));
      }
    } finally {
      if (mounted) setState(() { _busy = false; _awaitingApproval = false; });
    }
  }

  void _openPairScreen() {
    final navigator = Navigator.of(context);
    navigator.pop();
    navigator.push(MaterialPageRoute(builder: (_) => const PairScreen()));
  }"""
    if source.count(old_connect) != 1:
        raise RuntimeError("Manual-connect method changed; refusing to patch.")
    source = source.replace(old_connect, new_connect, 1)

    old_intro = """            Text(
                tr('Если поиск не находит телевизор, хотя отладка включена. IP есть на ТВ: Настройки → Об устройстве → Статус (или Сеть).'),
                style: TextStyle(fontSize: 13, color: AppColors.fgMid, height: 1.4)),
            const Gap(16),"""
    new_intro = """            Text(
                tr('Если поиск не находит телевизор, хотя отладка включена. IP есть на ТВ: Настройки → Об устройстве → Статус (или Сеть).'),
                style: TextStyle(fontSize: 13, color: AppColors.fgMid, height: 1.4)),
            const Gap(8),
            Text(
              'Важно: у TV Assistant отдельный ADB-ключ. При первом подключении телевизор должен отдельно разрешить именно это приложение — разрешение оригинального TVCleanzer не переносится.',
              style: TextStyle(fontSize: 12, color: AppColors.accent, height: 1.4),
            ),
            const Gap(16),"""
    if source.count(old_intro) != 1:
        raise RuntimeError("Manual-connect intro block changed; refusing to patch.")
    source = source.replace(old_intro, new_intro, 1)

    old_helper = "helperText: tr('Порт 5555 подставится сам. Для другого порта: адрес:порт'),"
    new_helper = "helperText: tr('Порт 5555 подставится сам. Для другого порта: адрес:порт. Для Google TV / Android 11+ с «Беспроводной отладкой» используйте подключение по коду.'),"
    if source.count(old_helper) != 1:
        raise RuntimeError("Manual-connect helper text changed; refusing to patch.")
    source = source.replace(old_helper, new_helper, 1)

    old_busy = """            if (_busy) ...[
              const Gap(12),
              Text(tr('На экране телевизора может появиться «Разрешить отладку?» — отметьте «Всегда разрешать» и нажмите «Разрешить».'),
                  style: TextStyle(fontSize: 13, color: AppColors.accent, height: 1.4)),
            ],"""
    new_busy = """            if (_busy) ...[
              const Gap(12),
              Text(
                _awaitingApproval
                    ? 'TV Assistant отправил телевизору новый ADB-ключ. На ТВ должно появиться «Разрешить отладку?». Отметьте «Всегда разрешать с этого устройства» и нажмите «Разрешить».'
                    : tr('На экране телевизора может появиться «Разрешить отладку?» — отметьте «Всегда разрешать» и нажмите «Разрешить».'),
                style: TextStyle(fontSize: 13, color: AppColors.accent, height: 1.4),
              ),
            ],"""
    if source.count(old_busy) != 1:
        raise RuntimeError("Manual-connect busy hint changed; refusing to patch.")
    source = source.replace(old_busy, new_busy, 1)

    old_button = """            FilledButton(
              onPressed: _busy ? null : _connect,
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
              child: _busy
                  ? SizedBox(width: 20, height: 20,
                      child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.bg))
                  : Text(tr('Подключить')),
            ),"""
    new_button = """            FilledButton(
              onPressed: _busy ? null : _connect,
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
              child: _busy
                  ? SizedBox(width: 20, height: 20,
                      child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.bg))
                  : Text(tr('Подключить')),
            ),
            const Gap(8),
            Center(
              child: TextButton.icon(
                onPressed: _busy ? null : _openPairScreen,
                icon: const Icon(Icons.pin_rounded, size: 18),
                label: const Text('Google TV / Android 11+ — подключить по коду'),
              ),
            ),"""
    if source.count(old_button) != 1:
        raise RuntimeError("Manual-connect action block changed; refusing to patch.")
    source = source.replace(old_button, new_button, 1)

    required = [
        "onAwaitingApproval:",
        "AdbAuthException",
        "SocketException",
        "У TV Assistant отдельный ADB-ключ",
        "_openPairScreen",
        "Google TV / Android 11+ — подключить по коду",
    ]
    missing = [item for item in required if item not in source]
    if missing:
        raise SystemExit(f"Manual-connect diagnostics check failed: {missing}")
    dart.write_text(source, encoding="utf-8")
    print("Manual connection now explains per-app ADB authorization, distinguishes socket/auth failures and links to Wireless debugging pairing.")


def patch_monte_carlo_radio() -> None:
    """Replace local slideshow tracks with the Monte Carlo live stream."""
    launcher_src = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher"
    photo_frame = launcher_src / "PhotoFrame.java"
    # Raise embedded launcher version so the phone recognizes this as an update.
    launcher_manifest = ROOT / "launcher/AndroidManifest.xml"
    replace_once(launcher_manifest, 'android:versionCode="274"', 'android:versionCode="275"', "TV launcher versionCode")
    replace_once(launcher_manifest, 'android:versionName="2.74"', 'android:versionName="2.75"', "TV launcher versionName")
    adb_manager = ROOT / "lib/services/adb_package_manager.dart"
    replace_once(adb_manager, "static const bundledLauncherVersion = 274;", "static const bundledLauncherVersion = 275;", "Bundled launcher version constant")
    source = photo_frame.read_text(encoding="utf-8")
    start_marker = "    // ── Music (0.61+): the owner's tracks, shuffled, while the frame is on screen ──"
    end_marker = "    private final Runnable next = new Runnable() {"
    start = source.find(start_marker)
    end = source.find(end_marker, start + 1)
    if start < 0 or end < 0 or source.find(start_marker, start + 1) >= 0:
        raise RuntimeError("PhotoFrame music section changed; refusing to patch.")
    radio_code = """    // ── Radio Monte Carlo: live internet stream while the photo frame is visible ──
    // AAC is the primary stream; MP3 is a compatibility fallback for older TV decoders.
    private static final String[] RADIO_STREAMS = {
            "https://montecarlo.hostingradio.ru/montecarlo96.aacp",
            "https://montecarlo.hostingradio.ru/montecarlo128.mp3"
    };
    private android.media.MediaPlayer player;
    private int radioStream;
    private int radioStreamFailures;
    private int radioRetryCount;
    private long radioStartedAt;
    private float level;

    private final Runnable musicFade = new Runnable() {
        @Override public void run() {
            android.media.MediaPlayer current = player;
            if (current == null) return;
            level = Math.min(1f, level + 0.05f);
            try { current.setVolume(level, level); } catch (Exception ignored) {}
            if (level < 1f && player == current) handler.postDelayed(this, 100);
        }
    };

    private final Runnable radioRetry = () -> {
        if (started && prefs != null && prefs.frameMusic() && player == null) startRadio();
    };

    private void startMusic() {
        if (!prefs.frameMusic()) return;
        radioStream = 0;
        radioStreamFailures = 0;
        radioRetryCount = 0;
        level = 0f;
        startRadio();
    }

    /** Opens the live stream asynchronously; never blocks the slideshow UI thread. */
    private void startRadio() {
        if (!started || prefs == null || !prefs.frameMusic() || player != null) return;
        final android.media.MediaPlayer m = new android.media.MediaPlayer();
        player = m;
        try {
            m.setAudioAttributes(new android.media.AudioAttributes.Builder()
                    .setUsage(android.media.AudioAttributes.USAGE_MEDIA)
                    .setContentType(android.media.AudioAttributes.CONTENT_TYPE_MUSIC).build());
            m.setDataSource(RADIO_STREAMS[radioStream]);
            m.setOnPreparedListener(mp -> {
                if (player != mp || !started || !prefs.frameMusic()) {
                    releaseRadio(mp);
                    return;
                }
                radioStartedAt = android.os.SystemClock.elapsedRealtime();
                level = 0f;
                try {
                    mp.setVolume(0f, 0f);
                    mp.start();
                    handler.removeCallbacks(musicFade);
                    handler.post(musicFade);
                    // Reset the backoff only after the station has played steadily for 30 seconds.
                    handler.postDelayed(() -> {
                        if (player == mp) {
                            radioRetryCount = 0;
                            radioStreamFailures = 0;
                        }
                    }, 30_000L);
                } catch (Exception e) {
                    radioFailed(mp, "start", e);
                }
            });
            m.setOnCompletionListener(mp -> radioFailed(mp, "stream ended", null));
            m.setOnErrorListener((mp, what, extra) -> {
                radioFailed(mp, "decoder/network error " + what + "/" + extra, null);
                return true;
            });
            m.prepareAsync();
        } catch (Exception e) {
            radioFailed(m, "prepare", e);
        }
    }

    private void radioFailed(android.media.MediaPlayer mp, String reason, Exception error) {
        if (player != mp) {
            try { mp.release(); } catch (Exception ignored) {}
            return;
        }
        long played = radioStartedAt == 0 ? 0
                : android.os.SystemClock.elapsedRealtime() - radioStartedAt;
        releaseRadio(mp);
        handler.removeCallbacks(musicFade);
        radioStartedAt = 0;
        if (played >= 30_000L) {
            radioRetryCount = 0;
            radioStreamFailures = 0;
        }
        radioStreamFailures++;
        if (radioStreamFailures >= 2) {
            radioStream = (radioStream + 1) % RADIO_STREAMS.length;
            radioStreamFailures = 0;
        }
        if (error != null) android.util.Log.w("TVAssistant", "Monte Carlo " + reason, error);
        else android.util.Log.w("TVAssistant", "Monte Carlo " + reason);
        scheduleRadioRetry();
    }

    private void scheduleRadioRetry() {
        if (!started || prefs == null || !prefs.frameMusic()) return;
        long delaySeconds = Math.min(60L, 3L << Math.min(radioRetryCount, 4));
        radioRetryCount++;
        handler.removeCallbacks(radioRetry);
        handler.postDelayed(radioRetry, delaySeconds * 1000L);
    }

    private void releaseRadio(android.media.MediaPlayer mp) {
        if (player == mp) player = null;
        try { mp.reset(); } catch (Exception ignored) {}
        try { mp.release(); } catch (Exception ignored) {}
    }

    private void stopMusic() {
        handler.removeCallbacks(musicFade);
        handler.removeCallbacks(radioRetry);
        android.media.MediaPlayer m = player;
        player = null;
        radioStartedAt = 0;
        if (m != null) {
            try { if (m.isPlaying()) m.stop(); } catch (Exception ignored) {}
            try { m.release(); } catch (Exception ignored) {}
        }
    }

"""
    source = source[:start] + radio_code + source[end:]
    photo_frame.write_text(source, encoding="utf-8")

    # The TV's own Settings page exposes the same radio on/off switch.
    settings = launcher_src / "SettingsActivity.java"
    old_settings = """        if (Music.count(this) > 0) {
            addToggle(skin, T.t("Музыка в фоторамке"), prefs.frameMusic(), T.t("Играет"), T.t("Без музыки"),
                    prefs::setFrameMusic);
            addRow(skin, T.t("Убрать музыку"), "", () -> {
                Music.clear(this);
                Toast.makeText(this, T.t("Музыка убрана"), Toast.LENGTH_SHORT).show();
            });
        }"""
    new_settings = """        addToggle(skin, T.t("Радио Monte Carlo"), prefs.frameMusic(), T.t("Включено"), T.t("Выключено"),
                prefs::setFrameMusic);"""
    replace_once(settings, old_settings, new_settings, "TV radio settings")

    # Remove the phone-side local music importer and replace it with a radio toggle.
    dart = ROOT / "lib/screens/launcher_edit_screen.dart"
    dart_source = dart.read_text(encoding="utf-8")
    dart_source = dart_source.replace("import 'package:file_picker/file_picker.dart';\n", "")
    dart_source = dart_source.replace("  String? _musicStep; // music upload progress\n", "")
    dart_source = dart_source.replace(
        "final busy = _saving || _photoStep != null || _musicStep != null;",
        "final busy = _saving || _photoStep != null;",
    )
    dart_source = dart_source.replace("..._musicBlock(st, busy)", "..._radioBlock(st, busy)")
    old_start = "  /// Music in the photo frame (launcher 0.61+): the owner's tracks, shuffled, while the frame is on."
    old_end = "  Future<void> _editPhotos(LauncherState st) async {"
    start = dart_source.find(old_start)
    end = dart_source.find(old_end, start + 1)
    if start < 0 or end < 0 or dart_source.find(old_start, start + 1) >= 0:
        raise RuntimeError("Phone local-music UI section changed; refusing to patch.")
    new_radio_ui = """  /// Live Radio Monte Carlo in the photo frame.
  List<Widget> _radioBlock(LauncherState st, bool busy) {
    final enabled = st.settings['frameMusic'] != '0';
    return [
      Text(tr('Радио Monte Carlo'),
          style: TextStyle(color: AppColors.fg, fontSize: 15, fontWeight: FontWeight.w600)),
      const Gap(4),
      Text(tr('Прямой эфир Radio Monte Carlo играет во время фоторамки. Для воспроизведения нужен интернет.'),
          style: TextStyle(color: AppColors.fgMid, fontSize: 13, height: 1.4)),
      const Gap(6),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        value: enabled,
        activeThumbColor: AppColors.accent,
        title: Text(tr('Воспроизводить радио вместе с фото'),
            style: TextStyle(color: AppColors.fg, fontSize: 14)),
        subtitle: Text(tr('При обрыве сети радио подключится повторно.'),
            style: TextStyle(color: AppColors.fgMuted, fontSize: 12)),
        onChanged: busy ? null : (v) => _run(tr('Сохранено'), () async {
          await ref.read(adbServiceProvider).setFrameMusic(widget.tv, v);
          await _load();
        }),
      ),
    ];
  }

"""
    dart_source = dart_source[:start] + new_radio_ui + dart_source[end:]
    if "_musicBlock" in dart_source or "_addMusic" in dart_source or "_musicStep" in dart_source:
        raise SystemExit("Local music upload UI remains after radio migration.")
    dart.write_text(dart_source, encoding="utf-8")

    # Guard the important behavior before packaging the launcher.
    photo_check = photo_frame.read_text(encoding="utf-8")
    manifest = (ROOT / "launcher/AndroidManifest.xml").read_text(encoding="utf-8")
    if "Music.list(ctx)" in photo_check or "music" in photo_check.lower() and "RADIO_STREAMS" not in photo_check:
        raise SystemExit("Photo frame still references local music playback.")
    if "montecarlo.hostingradio.ru/montecarlo96.aacp" not in photo_check:
        raise SystemExit("Monte Carlo AAC stream URL is missing.")
    if "montecarlo.hostingradio.ru/montecarlo128.mp3" not in photo_check:
        raise SystemExit("Monte Carlo MP3 fallback URL is missing.")
    if 'android.permission.INTERNET' not in manifest:
        raise SystemExit("TV launcher has no INTERNET permission for radio playback.")
    if "_musicBlock" in dart.read_text(encoding="utf-8"):
        raise SystemExit("Phone app still exposes local music controls.")
    print("Photo frame now plays Monte Carlo live radio with asynchronous startup, stream fallback and reconnect backoff.")

def main() -> None:
    if not (ROOT / "pubspec.yaml").is_file() or not (ROOT / "launcher" / "build.sh").is_file():
        raise SystemExit("Unexpected upstream source layout; refusing to rebrand.")

    # Move source files to match their new Java/Kotlin package declarations.
    move_package_tree(
        ROOT / "android/app/src/main/kotlin/com/tvcleanzer/tvcleanzer",
        ROOT / "android/app/src/main/kotlin/com/p8495pstar/tvassistant"
    )
    move_package_tree(
        ROOT / "launcher/src/com/tvcleanzer/launcher",
        ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher"
    )

    changed = 0
    for path in list(ROOT.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in {".git", "build"} for part in path.parts):
            continue
        if path.name.lower() in {"notice.md"} or path.name.lower().startswith("license"):
            continue
        try:
            old = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new = replace_non_url_text(old)
        if path.name == "pubspec.yaml":
            new = new.replace('image_path: "assets/icon/ny/icon.png"',
                              'image_path: "assets/icon/icon.png"')
            new = new.replace('adaptive_icon_foreground: "assets/icon/ny/icon_fg.png"',
                              'adaptive_icon_foreground: "assets/icon/icon_fg.png"')
            new = new.replace('adaptive_icon_background: "assets/icon/ny/icon_bg.png"',
                              'adaptive_icon_background: "#0B1120"')
        if new != old:
            path.write_text(new, encoding="utf-8")
            changed += 1

    # Rename source paths and filenames, deepest-first.
    for path in sorted(ROOT.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if path == ROOT:
            continue
        new_name = path.name.replace("TVCleanzer", "TVAssistant").replace(
            "tvcleanzer", "tvassistant").replace("TVCLEANZER", "TVASSISTANT")
        if new_name != path.name:
            target = path.with_name(new_name)
            if target.exists():
                raise RuntimeError(f"Path rename collision: {target}")
            path.rename(target)

    patch_slideshow_photo_cap()
    patch_startup_error_dialog()
    patch_manual_connect_diagnostics()
    patch_monte_carlo_radio()

    make_brand_assets()

    gradle = (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8")
    if 'applicationId = "com.p8495pstar.tvassistant"' not in gradle:
        raise SystemExit("Android applicationId rebrand check failed.")
    launcher_manifest_path = ROOT / "launcher/AndroidManifest.xml"
    manifest = launcher_manifest_path.read_text(encoding="utf-8")
    old_launcher_package = 'package="com.tvcleanzer.launcher"'
    new_launcher_package = 'package="com.p8495pstar.tvassistant.launcher"'
    if old_launcher_package in manifest:
        manifest = manifest.replace(old_launcher_package, new_launcher_package, 1)
        launcher_manifest_path.write_text(manifest, encoding="utf-8")
    if new_launcher_package not in manifest:
        raise SystemExit(f"TV launcher package rebrand check failed: {manifest[:500]}")
    app_manifest = (ROOT / "android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    if 'android:label="TV Assistant"' not in app_manifest:
        raise SystemExit("Phone app label rebrand check failed.")
    print(f"Rebrand complete: TV Assistant; modified {changed} text files and regenerated app/TV icons.")

if __name__ == "__main__":
    main()
