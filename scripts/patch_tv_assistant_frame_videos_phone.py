#!/usr/bin/env python3
"""Phone-side streaming upload, preview grid and deletion for TV photo-frame videos."""
from __future__ import annotations
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()

def once(path: Path, old: str, new: str, label: str) -> None:
    s = path.read_text(encoding="utf-8")
    if new in s and old not in s: return
    n = s.count(old)
    if n != 1: raise SystemExit(f"{label}: expected one anchor in {path}, got {n}")
    path.write_text(s.replace(old, new, 1), encoding="utf-8")

def method(path: Path, start: str, end: str, replacement: str, required: tuple[str, ...], label: str) -> None:
    s = path.read_text(encoding="utf-8")
    if replacement.strip() in s: return
    if s.count(start) != 1 or s.count(end) != 1:
        raise SystemExit(f"{label}: method anchors changed in {path}")
    a = s.index(start); b = s.index(end, a + len(start))
    old = s[a:b]
    miss = [x for x in required if x not in old]
    if miss: raise SystemExit(f"{label}: missing expected source markers: {miss}")
    path.write_text(s[:a] + replacement.rstrip() + "\n\n" + s[b:], encoding="utf-8")

manager = ROOT / "lib/services/adb_package_manager.dart"
video_api = r'''  // ── Videos in the photo frame (TV launcher 2.89+) ────────────────────────

  static const frameVideoExtensions = ['mp4', 'm4v', '3gp', 'webm'];
  static String frameVideoExt(String name) {
    final ext = name.contains('.') ? name.split('.').last.toLowerCase() : '';
    return frameVideoExtensions.contains(ext) ? ext : 'mp4';
  }

  /// Streams video files from disk to the TV; the phone never loads the whole clip into RAM.
  Future<int> addFrameVideos(
      TvDevice device,
      List<({String name, int length, Stream<List<int>> Function() open})> videos,
      {void Function(int done, int total)? onProgress}) async {
    const tmp = '/data/local/tmp/tvassistant_frame_video';
    final adb = AdbClient.open(host: device.ipAddress, port: device.port);
    try {
      await adb.connect();
      await _requireLauncher(adb);
      final totalBytes = videos.fold<int>(0, (a, v) => a + v.length);
      final freeKb = await _dataFreeKb(adb);
      final needKb = totalBytes ~/ 1024 * 2 + 128 * 1024;
      if (freeKb > 0 && freeKb < needKb) {
        throw AdbException(tr('На телевизоре мало места: нужно {0} МБ, свободно {1} МБ.',
            [(needKb ~/ 1024).toString(), (freeKb ~/ 1024).toString()]));
      }
      final sdk = int.tryParse((await adb.shell('getprop ro.build.version.sdk')).trim()) ?? 0;
      var stored = 0;
      for (var i = 0; i < videos.length; i++) {
        onProgress?.call(i, videos.length);
        final v = videos[i];
        final ext = frameVideoExt(v.name);
        await adb.execInStream('cat > $tmp', v.open(),
            timeout: Duration(seconds: max(180, v.length ~/ (1024 * 1024))));
        final size = int.tryParse((await adb.shell('wc -c < $tmp')).trim().split(RegExp(r'\s+')).first);
        if (size != v.length) {
          AppLog.error('frame video upload', v.name + ': received ' + size.toString() + ' of ' + v.length.toString() + ' bytes');
          continue;
        }
        var ok = false;
        if (sdk >= 29) {
          ok = (await adb.shell(
              'content write --uri content://$launcherPkg.state/video/$ext < $tmp && echo TVC_OK',
              timeout: Duration(seconds: max(90, v.length ~/ (2 * 1024 * 1024)))))
              .contains('TVC_OK');
        }
        if (!ok) {
          final name = 'v' + DateTime.now().millisecondsSinceEpoch.toString() + '_' + i.toString() + '.' + ext;
          ok = (await adb.shell('mkdir -p $_launcherFiles/frame-videos && cp $tmp $_launcherFiles/frame-videos/$name '
                  '&& chmod 666 $_launcherFiles/frame-videos/$name && echo TVC_OK',
              timeout: Duration(seconds: max(120, v.length ~/ (2 * 1024 * 1024)))))
              .contains('TVC_OK');
        }
        if (ok) stored++;
      }
      await adb.shell('rm -f $tmp');
      await _broadcast(adb, '--es videos added');
      onProgress?.call(videos.length, videos.length);
      if (stored == 0) {
        throw AdbException(tr('Телевизор не дал сохранить видео. Обновите лаунчер на ТВ и попробуйте снова.'));
      }
      return stored;
    } finally {
      adb.close();
    }
  }

  Future<void> clearFrameVideos(TvDevice device) => _apply(device, '--es videos clear');

  Future<List<String>> frameVideoNames(TvDevice device) async {
    final adb = AdbClient.open(host: device.ipAddress, port: device.port);
    try {
      await adb.connect();
      final out = await adb.shell('content query --uri content://$launcherPkg.state/videos 2>/dev/null');
      return [
        for (final m in RegExp(r'name=([^,\s]+)').allMatches(out))
          if (_photoName.hasMatch(m.group(1)!)) m.group(1)!,
      ];
    } finally {
      adb.close();
    }
  }

  Future<void> frameVideoThumbs(TvDevice device, List<String> names,
      void Function(String name, Uint8List? jpeg) onThumb, {bool Function()? cancelled}) async {
    final adb = AdbClient.open(host: device.ipAddress, port: device.port);
    try {
      await adb.connect();
      for (final name in names) {
        if (cancelled?.call() ?? false) return;
        Uint8List? jpeg;
        try {
          final bytes = await adb.execOut(
              'content read --uri content://$launcherPkg.state/video-thumb/$name',
              timeout: const Duration(seconds: 45));
          if (bytes.length > 3 && bytes[0] == 0xFF && bytes[1] == 0xD8) jpeg = bytes;
        } catch (e) {
          AppLog.error('frame video thumbnail', e);
        }
        onThumb(name, jpeg);
      }
    } finally {
      adb.close();
    }
  }

  Future<void> deleteFrameVideos(TvDevice device, List<String> names) {
    final safe = names.where(_photoName.hasMatch).toList();
    if (safe.isEmpty) return Future.value();
    return _apply(device, '--es videoDel ' + safe.join(','));
  }

'''
once(manager,
    "  // ── Music in the photo frame (launcher 0.61+) ────────────────────────────\n",
    video_api + "  // ── Music in the photo frame (launcher 0.61+) ────────────────────────────\n",
    "Add video upload, list, previews and deletion API")

dart = ROOT / "lib/screens/launcher_edit_screen.dart"
once(dart, "  String? _photoStep; // photo upload progress\n",
     "  String? _photoStep; // photo upload progress\n  String? _videoStep; // frame-video upload progress\n",
     "Add video progress state")
once(dart, "    final count = int.tryParse(st.settings['photos'] ?? '') ?? 0;\n",
     "    final count = int.tryParse(st.settings['photos'] ?? '') ?? 0;\n    final videoCount = int.tryParse(st.settings['videos'] ?? '') ?? 0;\n",
     "Read TV video count")
once(dart, "    final busy = _saving || _photoStep != null || _musicStep != null;\n",
     "    final busy = _saving || _photoStep != null || _videoStep != null || _musicStep != null;\n",
     "Include video upload in busy state")
once(dart,
'''        Text(tr('На телевизоре фото: {0}', [count]),
            style: TextStyle(color: AppColors.fg, fontSize: 14)),
''',
'''        Text(tr('На телевизоре фото: {0}', [count]),
            style: TextStyle(color: AppColors.fg, fontSize: 14)),
        const Gap(3),
        Text(tr('На телевизоре видео: {0}', [videoCount]),
            style: TextStyle(color: AppColors.fg, fontSize: 14)),
''', "Show video count in the frame panel")
once(dart,
'''        // 1.3.259: see the photos and delete only the chosen ones
        if (count > 0) ...[
''',
'''        if (_videoStep != null) ...[
          const Gap(8),
          Row(children: [
            const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)),
            const Gap(10),
            Expanded(child: Text(_videoStep!, style: TextStyle(color: AppColors.fgMid, fontSize: 13))),
          ]),
        ],
        const Gap(8),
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
        Text(tr('Поддерживаются MP4, M4V, 3GP и WebM. Видео отправляются потоком, без загрузки целиком в память телефона.'),
            style: TextStyle(color: AppColors.fgMuted, fontSize: 12, height: 1.4)),
        // Photos and videos can be selected and removed individually.
        if (count + videoCount > 0) ...[
''', "Add video picker and mixed-media management action")
once(dart, "              label: Text(tr('Посмотреть и удалить выбранные')),\n",
     "              label: Text(tr('Управлять фото и видео')),\n", "Rename gallery action")
edit_method = r'''  Future<void> _editPhotos(LauncherState st) async {
    if (st.version < AdbPackageManager.frameVideoLauncher) {
      _snack(tr('Эта настройка появилась в новой версии лаунчера: обновите его на вкладке «Лаунчер».'));
      return;
    }
    final deleted = await Navigator.of(context).push<bool>(
        MaterialPageRoute(builder: (_) => PhotoFrameEditScreen(tv: widget.tv)));
    if (deleted == true) {
      _snack(tr('Фото и видео удалены'));
      await _load();
    }
  }'''
method(dart, "  Future<void> _editPhotos(LauncherState st) async {",
       "  Future<void> _addPhotos() async {", edit_method,
       ("PhotoFrameEditScreen(tv: widget.tv)", "photoEditLauncher"), "Update frame media editor entry")

video_picker = r'''  Future<void> _addFrameVideos() async {
    List<PlatformFile> files = [];
    try {
      files = await FilePicker.pickFiles(
          type: FileType.custom,
          allowedExtensions: AdbPackageManager.frameVideoExtensions,
          allowMultiple: true,
          withReadStream: true);
    } catch (e) {
      AppLog.error('pick frame videos', e);
      _snack(tr('Не удалось прочитать видео. Сохраните его в «Файлы» и попробуйте снова.'));
      return;
    }
    if (files.isEmpty) return;

    final videos = <({String name, int length, Stream<List<int>> Function() open})>[];
    for (final f in files) {
      final path = f.path;
      final file = path == null ? null : File(path);
      try {
        final length = file != null ? await file.length() : await f.length();
        if (length == null || length <= 0) continue;
        videos.add((name: f.name, length: length,
            open: () => file?.openRead() ?? f.readAsByteStream()));
      } catch (e) {
        AppLog.error('read frame video', e);
      }
    }
    if (!mounted) return;
    if (videos.isEmpty) {
      _snack(tr('Не удалось прочитать видео. Сохраните его в «Файлы» и попробуйте снова.'));
      return;
    }

    setState(() => _videoStep = tr('Добавляем видео {0} из {1}…', [1, videos.length]));
    try {
      final added = await ref.read(adbServiceProvider).addFrameVideos(widget.tv, videos,
          onProgress: (done, total) {
        if (mounted && done < total) {
          setState(() => _videoStep = tr('Добавляем видео {0} из {1}…', [done + 1, total]));
        }
      });
      HapticFeedback.mediumImpact();
      _snack(tr('Видео добавлены: {0}', [added]));
    } on AdbException catch (e) {
      AppLog.error('frame videos', e);
      _snack(e.message);
    } catch (e) {
      AppLog.error('frame videos', e);
      _snack(tr('Не получилось: телевизор не отвечает.'));
    }
    if (mounted) setState(() => _videoStep = null);
    await _load();
  }

'''
once(dart, "  Future<void> _addPhotos() async {\n",
     video_picker + "  Future<void> _addPhotos() async {\n", "Add phone video picker and uploader")

editor = ROOT / "lib/screens/photo_frame_edit_screen.dart"
editor.write_text(r'''import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../l10n/l10n.dart';
import '../models/tv_device.dart';
import '../services/adb_client.dart';
import '../services/adb_package_manager.dart';
import '../services/app_log.dart';
import '../theme/app_theme.dart';

class PhotoFrameEditScreen extends ConsumerStatefulWidget {
  final TvDevice tv;
  const PhotoFrameEditScreen({super.key, required this.tv});

  @override
  ConsumerState<PhotoFrameEditScreen> createState() => _PhotoFrameEditScreenState();
}

class _FrameMedia {
  final String name;
  final bool video;
  const _FrameMedia(this.name, this.video);
  String get key => (video ? 'v:' : 'p:') + name;
}

class _PhotoFrameEditScreenState extends ConsumerState<PhotoFrameEditScreen> {
  List<_FrameMedia>? _items;
  final Map<String, Uint8List?> _thumbs = {};
  final Set<String> _picked = {};
  String? _error;
  bool _deleting = false;
  bool _gone = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _gone = true;
    super.dispose();
  }

  Future<void> _load() async {
    final api = ref.read(adbServiceProvider);
    try {
      final results = await Future.wait([
        api.photoNames(widget.tv),
        api.frameVideoNames(widget.tv),
      ]);
      if (!mounted) return;
      final photos = results[0] as List<String>;
      final videos = results[1] as List<String>;
      final items = <_FrameMedia>[
        ...photos.map((name) => _FrameMedia(name, false)),
        ...videos.map((name) => _FrameMedia(name, true)),
      ];
      items.sort((a, b) => a.name.compareTo(b.name));
      setState(() {
        _items = items;
        _error = null;
      });
      await api.photoThumbs(widget.tv, photos, (name, jpeg) {
        if (mounted) setState(() => _thumbs['p:$name'] = jpeg);
      }, cancelled: () => _gone);
      await api.frameVideoThumbs(widget.tv, videos, (name, jpeg) {
        if (mounted) setState(() => _thumbs['v:$name'] = jpeg);
      }, cancelled: () => _gone);
    } catch (e) {
      AppLog.error('frame media list', e);
      if (mounted && _items == null) {
        setState(() => _error = tr('Не получилось: телевизор не отвечает.'));
      }
    }
  }

  Future<void> _delete() async {
    final items = _items ?? const <_FrameMedia>[];
    final photos = items.where((m) => !m.video && _picked.contains(m.key)).map((m) => m.name).toList();
    final videos = items.where((m) => m.video && _picked.contains(m.key)).map((m) => m.name).toList();
    if (photos.isEmpty && videos.isEmpty) return;
    setState(() => _deleting = true);
    try {
      if (photos.isNotEmpty) await ref.read(adbServiceProvider).deletePhotos(widget.tv, photos);
      if (videos.isNotEmpty) await ref.read(adbServiceProvider).deleteFrameVideos(widget.tv, videos);
      HapticFeedback.mediumImpact();
      if (mounted) Navigator.of(context).pop(true);
    } on AdbException catch (e) {
      AppLog.error('frame media delete', e);
      _snack(e.message);
    } catch (e) {
      AppLog.error('frame media delete', e);
      _snack(tr('Не получилось: телевизор не отвечает.'));
    }
    if (mounted) setState(() => _deleting = false);
  }

  void _snack(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
  }

  @override
  Widget build(BuildContext context) {
    final items = _items;
    final all = items != null && items.isNotEmpty && _picked.length == items.length;
    return Scaffold(
      backgroundColor: AppColors.bg,
      appBar: AppBar(
        title: Text(tr('Фото и видео на ТВ')),
        actions: [
          if (items != null && items.isNotEmpty)
            TextButton(
              onPressed: _deleting
                  ? null
                  : () => setState(() => all ? _picked.clear() : _picked.addAll(items.map((m) => m.key))),
              child: Text(all ? tr('Снять выбор') : tr('Выбрать все')),
            ),
        ],
      ),
      body: SafeArea(
        child: Column(children: [
          Expanded(child: _body(items)),
          if (items != null && items.isNotEmpty)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
              child: SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(backgroundColor: AppColors.danger, foregroundColor: Colors.white),
                  icon: _deleting
                      ? const SizedBox(width: 18, height: 18,
                          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                      : const Icon(Icons.delete_outline_rounded),
                  label: Text(_picked.isEmpty
                      ? tr('Отметьте файлы, которые убрать')
                      : tr('Удалить выбранные файлы: {0}', [_picked.length])),
                  onPressed: _picked.isEmpty || _deleting ? null : _delete,
                ),
              ),
            ),
        ]),
      ),
    );
  }

  Widget _body(List<_FrameMedia>? items) {
    if (_error != null) {
      return Center(child: Padding(
        padding: const EdgeInsets.all(24),
        child: Text(_error!, textAlign: TextAlign.center, style: TextStyle(color: AppColors.fgMid)),
      ));
    }
    if (items == null) return const Center(child: CircularProgressIndicator());
    if (items.isEmpty) {
      return Center(child: Text(tr('На телевизоре нет фото и видео'), style: TextStyle(color: AppColors.fgMid)));
    }
    return GridView.builder(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
          crossAxisCount: 3, mainAxisSpacing: 8, crossAxisSpacing: 8, childAspectRatio: 16 / 10),
      itemCount: items.length,
      itemBuilder: (_, i) {
        final item = items[i];
        final picked = _picked.contains(item.key);
        final has = _thumbs.containsKey(item.key);
        final jpeg = _thumbs[item.key];
        return GestureDetector(
          onTap: _deleting
              ? null
              : () {
                  HapticFeedback.selectionClick();
                  setState(() => picked ? _picked.remove(item.key) : _picked.add(item.key));
                },
          child: ClipRRect(
            borderRadius: BorderRadius.circular(10),
            child: Stack(fit: StackFit.expand, children: [
              Container(color: AppColors.bgCard),
              if (jpeg != null)
                Image.memory(jpeg, fit: BoxFit.cover, cacheWidth: 360, gaplessPlayback: true)
              else
                Center(child: has
                    ? Text((i + 1).toString(), style: TextStyle(color: AppColors.fgMid, fontSize: 16))
                    : const SizedBox(width: 18, height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2))),
              if (item.video)
                Positioned(
                  left: 6, bottom: 6,
                  child: Container(
                    padding: const EdgeInsets.all(4),
                    decoration: BoxDecoration(color: Colors.black.withValues(alpha: .58),
                        borderRadius: BorderRadius.circular(7)),
                    child: const Icon(Icons.play_arrow_rounded, color: Colors.white, size: 18),
                  ),
                ),
              if (picked) Container(color: Colors.black.withValues(alpha: .45)),
              Positioned(
                top: 6, right: 6,
                child: Container(
                  width: 24, height: 24,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: picked ? AppColors.danger : Colors.black.withValues(alpha: .35),
                    border: Border.all(color: Colors.white, width: 1.5),
                  ),
                  child: picked ? const Icon(Icons.check_rounded, size: 16, color: Colors.white) : null,
                ),
              ),
            ]),
          ),
        );
      },
    );
  }
}
''', encoding="utf-8")

l10n = ROOT / "tools/l10n"
key_file = l10n / "keys.json"
keys = json.loads(key_file.read_text(encoding="utf-8"))
strings = [
    "На телевизоре видео: {0}", "Добавить видео", "Фото и видео на ТВ",
    "Управлять фото и видео", "Отметьте файлы, которые убрать",
    "Удалить выбранные файлы: {0}", "На телевизоре нет фото и видео",
    "Поддерживаются MP4, M4V, 3GP и WebM. Видео отправляются потоком, без загрузки целиком в память телефона.",
    "Не удалось прочитать видео. Сохраните его в «Файлы» и попробуйте снова.",
    "Добавляем видео {0} из {1}…", "Видео добавлены: {0}", "Фото и видео удалены",
]
added = [s for s in strings if s not in keys]
keys.extend(added)
key_file.write_text(json.dumps(keys, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
en = {
    "На телевизоре видео: {0}": "Videos on TV: {0}",
    "Добавить видео": "Add videos",
    "Фото и видео на ТВ": "Photos and videos on TV",
    "Управлять фото и видео": "Manage photos and videos",
    "Отметьте файлы, которые убрать": "Select files to remove",
    "Удалить выбранные файлы: {0}": "Delete selected files: {0}",
    "На телевизоре нет фото и видео": "There are no photos or videos on the TV",
    "Поддерживаются MP4, M4V, 3GP и WebM. Видео отправляются потоком, без загрузки целиком в память телефона.": "MP4, M4V, 3GP and WebM are supported. Videos are streamed without loading the entire file into phone memory.",
    "Не удалось прочитать видео. Сохраните его в «Файлы» и попробуйте снова.": "Could not read the video. Save it to Files and try again.",
    "Добавляем видео {0} из {1}…": "Adding video {0} of {1}…",
    "Видео добавлены: {0}": "Videos added: {0}",
    "Фото и видео удалены": "Photos and videos deleted",
}
langs = json.loads((l10n / "langs.json").read_text(encoding="utf-8"))
for lang in langs:
    path = l10n / f"tr_{lang}.json"
    values = json.loads(path.read_text(encoding="utf-8"))
    if len(values) != len(keys) - len(added):
        raise SystemExit(f"{path.name}: translation array length mismatch before adding video keys")
    for key in added:
        if lang == "en": values.append(en[key])
        elif lang == "uk":
            values.append(key.replace("На телевизоре", "На телевізорі")
                .replace("Фото и видео", "Фото та відео")
                .replace("Добавить видео", "Додати відео")
                .replace("Удалить", "Видалити"))
        else: values.append(key)
    path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
subprocess.run([sys.executable, str(ROOT / "tools/l10n/gen.py")], cwd=ROOT, check=True)

checks = {
    "video upload API": "Future<int> addFrameVideos(" in manager.read_text(encoding="utf-8"),
    "video thumbnails API": "Future<void> frameVideoThumbs(" in manager.read_text(encoding="utf-8"),
    "video deletion API": "Future<void> deleteFrameVideos(" in manager.read_text(encoding="utf-8"),
    "phone video picker": "Future<void> _addFrameVideos()" in dart.read_text(encoding="utf-8"),
    "mixed photo/video manager": "api.frameVideoThumbs" in editor.read_text(encoding="utf-8"),
}
failed = [name for name, ok in checks.items() if not ok]
if failed: raise SystemExit("Phone video patch validation failed: " + ", ".join(failed))
print("Phone: video selection and streaming upload, per-item previews and mixed-media deletion are wired.")
