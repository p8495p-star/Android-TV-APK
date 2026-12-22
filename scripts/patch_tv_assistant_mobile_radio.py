#!/usr/bin/env python3
"""Wire the TV launcher radio preference into the phone's Launcher -> Wallpapers screen."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()


def replace_once(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    markers = {
        "Expose frameRadio through TV state": 'c.addRow(new Object[]{"frameRadio"',
        "Accept frameRadio updates from phone": 'intent.hasExtra("frameRadio")',
        "Add phone-side frameRadio ADB command": "setFrameRadio(TvDevice device",
        "Add radio settings block to Wallpapers tab": "..._radioBlock(st, busy)",
        "Expose demo frameRadio state": "'frameRadio': s.look['frameRadio']",
        "Parse frameRadio broadcast in Demo TV": "frameMusic|frameRadio|",
    }
    marker = markers.get(label)
    if (marker is not None and marker in text) or new in text:
        return
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count} in {path}")
    path.write_text(text.replace(old, new), encoding="utf-8")


# The radio preference is provided by the TV radio patcher. Verify that we are
# patching the expected launcher generation before exposing it in the phone app.
launcher = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher"
prefs = (launcher / "Prefs.java").read_text(encoding="utf-8")
if "boolean frameRadio()" not in prefs or "void setFrameRadio(boolean" not in prefs:
    raise SystemExit("TV radio preference is missing; the radio patch must run first.")

state_provider = launcher / "StateProvider.java"
replace_once(
    state_provider,
    '            c.addRow(new Object[]{"frameMusic", p.frameMusic() ? 1 : 0});\n',
    '            c.addRow(new Object[]{"frameMusic", p.frameMusic() ? 1 : 0});\n'
    '            c.addRow(new Object[]{"frameRadio", p.frameRadio() ? 1 : 0});\n',
    "Expose frameRadio through TV state",
)

receiver = launcher / "ConfigReceiver.java"
replace_once(
    receiver,
    '        if (intent.hasExtra("frameMusic")) p.setFrameMusic(intent.getBooleanExtra("frameMusic", true));\n',
    '        if (intent.hasExtra("frameMusic")) p.setFrameMusic(intent.getBooleanExtra("frameMusic", true));\n'
    '        if (intent.hasExtra("frameRadio")) p.setFrameRadio(intent.getBooleanExtra("frameRadio", true));\n',
    "Accept frameRadio updates from phone",
)

manager = ROOT / "lib/services/adb_package_manager.dart"
replace_once(
    manager,
    "  Future<void> setFrameMusic(TvDevice device, bool on) => _apply(device, '--ez frameMusic $on');\n",
    "  Future<void> setFrameMusic(TvDevice device, bool on) => _apply(device, '--ez frameMusic $on');\n"
    "  Future<void> setFrameRadio(TvDevice device, bool on) => _apply(device, '--ez frameRadio $on');\n",
    "Add phone-side frameRadio ADB command",
)

screen = ROOT / "lib/screens/launcher_edit_screen.dart"
replace_once(
    screen,
    "        ..._musicBlock(st, busy),\n",
    "        ..._musicBlock(st, busy),\n"
    "        const Gap(8),\n"
    "        ..._radioBlock(st, busy),\n",
    "Add radio settings block to Wallpapers tab",
)

radio_method = """  /// Internet radio in the TV photo frame; the launcher owns playback and station state.
  List<Widget> _radioBlock(LauncherState st, bool busy) {
    final enabled = st.settings['frameRadio'] != '0';
    return [
      Text(tr('Интернет-радио в заставке'),
          style: TextStyle(color: AppColors.fg, fontSize: 15, fontWeight: FontWeight.w600)),
      const Gap(4),
      if (st.version < AdbPackageManager.bundledLauncherVersion)
        Text(tr('Обновите лаунчер на телевизоре до версии 2.88, чтобы включить интернет-радио.'),
            style: TextStyle(color: AppColors.warn, fontSize: 12, height: 1.4))
      else ...[
        Text(tr('Играет из интернета, пока телевизор показывает фоторамку. Переключение станций — кнопками вверх/вниз на пульте.'),
            style: TextStyle(color: AppColors.fgMid, fontSize: 13, height: 1.4)),
        Material(
          type: MaterialType.transparency,
          child: SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: enabled,
            activeThumbColor: AppColors.accent,
            title: Text(tr('Включить интернет-радио'), style: TextStyle(color: AppColors.fg, fontSize: 14)),
            onChanged: busy ? null : (v) => _run(tr('Сохранено'), () async {
              await ref.read(adbServiceProvider).setFrameRadio(widget.tv, v);
              await _load();
            }),
          ),
        ),
      ],
    ];
  }

"""
replace_once(
    screen,
    "  Future<void> _addMusic() async {\n",
    radio_method + "  Future<void> _addMusic() async {\n",
    "Insert phone-side radio settings method",
)

# The in-app demo TV must round-trip the setting just like a real StateProvider.
demo = ROOT / "lib/services/demo_tv.dart"
ensure_insert(
    demo,
    "'frameRadio': s.look['frameRadio']",
    "'music': s.music, ...s.look};",
    "'music': s.music, 'frameRadio': s.look['frameRadio'] ?? '1', ...s.look};",
    "Expose demo frameRadio state",
)
ensure_insert(
    demo,
    "frameMusic|frameRadio|",
    "photoSec|homePhotos|frameMusic|liveWallOn|",
    "photoSec|homePhotos|frameMusic|frameRadio|liveWallOn|",
    "Parse frameRadio broadcast in Demo TV",
)

# Keep the new phone UI strings in the same source-of-truth translation tables.
keys_path = ROOT / "tools/l10n/keys.json"
keys = json.loads(keys_path.read_text(encoding="utf-8"))
new_strings = [
    ("Интернет-радио в заставке", "Internet radio in the photo frame"),
    ("Обновите лаунчер на телевизоре до версии 2.88, чтобы включить интернет-радио.",
     "Update the TV launcher to version 2.88 to enable internet radio."),
    ("Играет из интернета, пока телевизор показывает фоторамку. Переключение станций — кнопками вверх/вниз на пульте.",
     "Streams from the internet while the photo frame is on. Use Up/Down on the TV remote to change stations."),
    ("Включить интернет-радио", "Enable internet radio"),
]
langs = json.loads((ROOT / "tools/l10n/langs.json").read_text(encoding="utf-8"))
for source, english in new_strings:
    if source in keys:
        continue
    expected = len(keys)
    for lang in langs:
        path = ROOT / f"tools/l10n/tr_{lang}.json"
        values = json.loads(path.read_text(encoding="utf-8"))
        if len(values) != expected:
            raise SystemExit(f"{path.name}: expected {expected} translations, found {len(values)}")
        values.append(english if lang == "en" else "")
        path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    keys.append(source)
keys_path.write_text(json.dumps(keys, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

subprocess.run([sys.executable, str(ROOT / "tools/l10n/gen.py")], cwd=ROOT, check=True)
radio_files = list((ROOT / "launcher/src").rglob("FrameRadio.java"))
photo_frame = (launcher / "PhotoFrame.java").read_text(encoding="utf-8")
frame_activity = (launcher / "FrameActivity.java").read_text(encoding="utf-8")
settings_activity = (launcher / "SettingsActivity.java").read_text(encoding="utf-8")
manifest = (ROOT / "launcher/AndroidManifest.xml").read_text(encoding="utf-8")
if len(radio_files) != 1 or "new FrameRadio(ctx, prefs, handler, radioLabel)" not in photo_frame:
    raise SystemExit("FrameRadio is not wired into PhotoFrame.")
if "KEYCODE_DPAD_UP" not in frame_activity or "KEYCODE_DPAD_DOWN" not in frame_activity:
    raise SystemExit("TV remote up/down station switching is missing.")
if "Интернет-радио в заставке" not in settings_activity:
    raise SystemExit("The TV launcher radio setting is missing.")
if "android.permission.INTERNET" not in manifest:
    raise SystemExit("The TV launcher manifest has no INTERNET permission.")

test_path = ROOT / "test/launcher_radio_test.dart"
test_source = """import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:tvcleanzer/services/adb_package_manager.dart';
import 'package:tvcleanzer/services/demo_tv.dart';

void main() {
  test('phone radio switch is stored on the TV and read back', () async {
    DemoTv.reset();
    final api = AdbPackageManager();
    final tv = DemoTv.device();
    final bind = await api.installLauncher(tv, Uint8List(100), 'neon');
    expect(bind, LauncherBind.role);
    expect(await api.launcherVersion(tv), AdbPackageManager.bundledLauncherVersion);

    var state = await api.launcherState(tv);
    expect(state.settings['frameRadio'], '1');

    await api.setFrameRadio(tv, false);
    state = await api.launcherState(tv);
    expect(state.settings['frameRadio'], '0');

    await api.setFrameRadio(tv, true);
    state = await api.launcherState(tv);
    expect(state.settings['frameRadio'], '1');
  });
}
"""
if test_path.exists():
    existing = test_path.read_text(encoding="utf-8")
    if existing != test_source:
        raise SystemExit("test/launcher_radio_test.dart already exists with different content")
else:
    test_path.write_text(test_source, encoding="utf-8")

print("Phone-side internet-radio switch added; TV state and ADB command are wired.")
