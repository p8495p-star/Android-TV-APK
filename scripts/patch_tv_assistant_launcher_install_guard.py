#!/usr/bin/env python3
"""Stop destructive launcher reinstalls when APK signatures or user install state conflict."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
manager = ROOT / "lib/services/adb_package_manager.dart"


def replace_once(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text and old not in text:
        return
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor in {path}, got {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


source = manager.read_text(encoding="utf-8")
start = "      var res = await _installOne(adb, apk, const Duration(seconds: 90), flags: '-r');\n"
end = "      if (!keep) await adb.shell(_applyCommand(skin, look));\n"
if "Signature conflict: refusing to uninstall TV launcher data" not in source:
    if source.count(start) != 1 or source.count(end) != 1:
        raise SystemExit("Launcher install flow anchors changed; refusing a broad edit.")
    a = source.index(start)
    b = source.index(end, a)
    replacement = """      var res = await _installOne(adb, apk, const Duration(seconds: 90), flags: '-r');
      final keep = keepSettings;

      // A different signing certificate cannot be repaired by reinstalling. The launcher
      // stores original photos, videos and music in its private app directory; removing it
      // would destroy those files. Stop here and never uninstall it automatically.
      if (!res.contains('Success') && needsCleanReinstall(res)) {
        AppLog.error('launcher install', 'Signature conflict: refusing to uninstall TV launcher data: ${_installReason(res)}');
        throw AdbException(_installError(res, launcher: true));
      }
      if (!res.contains('Success')) throw AdbException(_installError(res, launcher: true));

      // Re-enable an existing package for the current Android user when possible. If firmware
      // still reports it absent, stop rather than uninstalling the package or its private data.
      if (await _notForUser(adb)) {
        final ex = await adb.shell('cmd package install-existing --user 0 $launcherPkg 2>&1');
        AppLog.error('launcher install', 'not installed for the user; install-existing: ${ex.trim()}');
        if (await _notForUser(adb)) {
          throw AdbException(tr('Android не разрешил включить установленный лаунчер для пользователя. Удаление остановлено, чтобы не потерять фото, видео и музыку.'));
        }
      }

"""
    manager.write_text(source[:a] + replacement + source[b:], encoding="utf-8")

# Remove the old favourite-only restore path; the protected flow never uninstalls/reinstalls.
source = manager.read_text(encoding="utf-8")
old = """      if (saved != null) {
        try {
          final favs = saved.apps.where((a) => a.fav >= 0).toList()..sort((a, b) => a.fav.compareTo(b.fav));
          await applyLauncher(device,
              favorites: favs.map((a) => a.pkg).toList(),
              hidden: saved.apps.where((a) => a.hidden).map((a) => a.pkg).toSet(),
              kidsApps: saved.apps.where((a) => a.kids).map((a) => a.pkg).toSet());
        } catch (e) {
          AppLog.error('launcher reinstall lists', e);
        }
      }
"""
if old in source:
    manager.write_text(source.replace(old, "", 1), encoding="utf-8")

replace_once(
    manager,
    "      return tr('Старый лаунчер не удалось заменить: {0}. Пришлите отчёт через «?».', [_installReason(o)]);",
    "      return tr('Подписи APK не совпадают: {0}. Обновление остановлено, чтобы не удалить локальные фото, видео и музыку. Не удаляйте лаунчер до резервного копирования.', [_installReason(o)]);",
    "Explain signature mismatch without data loss",
)

source = manager.read_text(encoding="utf-8")
a = source.index("  Future<LauncherBind> installLauncher(")
b = source.index("  /// The launcher's package is on the TV", a)
install_body = source[a:b]
if "pm uninstall" in install_body:
    raise SystemExit("Unsafe pm uninstall remains in installLauncher; refusing to build.")
if "Signature conflict: refusing to uninstall TV launcher data" not in install_body:
    raise SystemExit("Safe signature-conflict guard is missing.")
print("Launcher install guard: signature conflicts and missing-user cases stop without uninstalling private data.")
