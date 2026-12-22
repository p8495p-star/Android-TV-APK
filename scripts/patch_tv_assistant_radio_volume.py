#!/usr/bin/env python3
"""Add persistent 0/25/50/75/100% radio volume control to the photo frame."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
LAUNCHER = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher"


def once(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text:
        return
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor in {path}, got {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def replace_method(path: Path, start: str, end: str, replacement: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if replacement.strip() in text:
        return
    if text.count(start) != 1 or text.count(end) != 1:
        raise SystemExit(f"{label}: method anchors changed in {path}")
    a = text.index(start)
    b = text.index(end, a + len(start))
    path.write_text(text[:a] + replacement.rstrip() + "\n\n" + text[b:], encoding="utf-8")


# TV-side persisted setting. A missing value defaults to full volume for existing installations.
prefs = LAUNCHER / "Prefs.java"
once(
    prefs,
    '    int radioIndex()         { return Math.max(0, sp.getInt("radioIndex", 0)); }\n'
    '    void setRadioIndex(int v) { sp.edit().putInt("radioIndex", Math.max(0, v)).apply(); }\n',
    '    int radioIndex()         { return Math.max(0, sp.getInt("radioIndex", 0)); }\n'
    '    void setRadioIndex(int v) { sp.edit().putInt("radioIndex", Math.max(0, v)).apply(); }\n'
    '    int radioVolume()        { return Math.max(0, Math.min(100, sp.getInt("radioVolume", 100))); }\n'
    '    void setRadioVolume(int v) { sp.edit().putInt("radioVolume", Math.max(0, Math.min(100, v))).apply(); }\n',
    "Persist radio volume in TV preferences",
)

state = LAUNCHER / "StateProvider.java"
once(
    state,
    '            c.addRow(new Object[]{"frameRadio", p.frameRadio() ? 1 : 0});\n',
    '            c.addRow(new Object[]{"frameRadio", p.frameRadio() ? 1 : 0});\n'
    '            c.addRow(new Object[]{"radioVolume", p.radioVolume()});\n',
    "Expose radio volume in TV settings",
)

receiver = LAUNCHER / "ConfigReceiver.java"
once(
    receiver,
    '        if (intent.hasExtra("frameRadio")) p.setFrameRadio(intent.getBooleanExtra("frameRadio", true));\n',
    '        if (intent.hasExtra("frameRadio")) p.setFrameRadio(intent.getBooleanExtra("frameRadio", true));\n'
    '        if (intent.hasExtra("radioVolume")) {\n'
    '            p.setRadioVolume(intent.getIntExtra("radioVolume", 100));\n'
    '            FrameRadio.applyActiveVolume(p.radioVolume());\n'
    '        }\n',
    "Apply phone radio-volume changes on TV",
)

radio = LAUNCHER / "FrameRadio.java"
once(
    radio,
    "    private long generation;\n",
    "    private long generation;\n"
    "    private static volatile FrameRadio active;\n",
    "Track active radio for live volume updates",
)
once(
    radio,
    "        this.label = label;\n",
    "        this.label = label;\n"
    "        active = this;\n",
    "Register active photo-frame radio",
)
once(
    radio,
    "    void start() {\n",
    '''    static void applyActiveVolume(int percent) {
        FrameRadio current = active;
        if (current == null) return;
        current.main.post(() -> current.applyVolume(percent));
    }

    private void applyVolume(int percent) {
        MediaPlayer current = player;
        if (current == null) return;
        float value = Math.max(0, Math.min(100, percent)) / 100f;
        try { current.setVolume(value, value); } catch (Exception ignored) {}
    }

    void start() {
''',
    "Add immediate radio volume updates",
)
once(
    radio,
    "                            prepared.setVolume(0.9f, 0.9f);\n",
    "                            float volume = prefs.radioVolume() / 100f;\n"
    "                            prepared.setVolume(volume, volume);\n",
    "Use saved radio volume for each station",
)
once(
    radio,
    "    void destroy() {\n        stop();\n        io.shutdownNow();\n    }\n",
    "    void destroy() {\n"
    "        stop();\n"
    "        if (active == this) active = null;\n"
    "        io.shutdownNow();\n"
    "    }\n",
    "Clear active radio instance on destroy",
)

# Wire the setting through ADB and display it in the phone app.
manager = ROOT / "lib/services/adb_package_manager.dart"
once(
    manager,
    "  Future<void> setFrameRadio(TvDevice device, bool on) => _apply(device, '--ez frameRadio $on');\n",
    "  Future<void> setFrameRadio(TvDevice device, bool on) => _apply(device, '--ez frameRadio $on');\n"
    "  Future<void> setFrameRadioVolume(TvDevice device, int volume) {\n"
    "    const allowed = [0, 25, 50, 75, 100];\n"
    "    if (!allowed.contains(volume)) throw ArgumentError.value(volume, 'volume', 'Expected 0, 25, 50, 75 or 100');\n"
    "    return _apply(device, '--ei radioVolume $volume');\n"
    "  }\n",
    "Add phone ADB radio-volume command",
)

screen = ROOT / "lib/screens/launcher_edit_screen.dart"
once(screen, "import 'photo_frame_edit_screen.dart';\n", "import 'photo_frame_edit_screen.dart';\nimport 'frame_radio_stations_screen.dart';\n", "Import station manager screen")
radio_method = r'''  /// Internet radio in the TV photo frame; the launcher owns playback and station state.
  List<Widget> _radioBlock(LauncherState st, bool busy) {
    final enabled = st.settings['frameRadio'] != '0';
    final storedVolume = int.tryParse(st.settings['radioVolume'] ?? '100') ?? 100;
    final volume = const [0, 25, 50, 75, 100].contains(storedVolume) ? storedVolume : 100;
    return [
      Text(tr('Интернет-радио в заставке'),
          style: TextStyle(color: AppColors.fg, fontSize: 15, fontWeight: FontWeight.w600)),
      const Gap(4),
      if (st.version < AdbPackageManager.frameRadioLauncherVersion)
        Text(tr('Обновите лаунчер на телевизоре до версии 2.90, чтобы включить интернет-радио.'),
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
        const Gap(8),
        Text(tr('Громкость радио в слайдшоу'),
            style: TextStyle(color: AppColors.fg, fontSize: 14, fontWeight: FontWeight.w600)),
        const Gap(6),
        SizedBox(
          width: double.infinity,
          child: SegmentedButton<int>(
            showSelectedIcon: false,
            segments: [
              for (final v in const [0, 25, 50, 75, 100])
                ButtonSegment(value: v, label: Text('$v%')),
            ],
            selected: {volume},
            onSelectionChanged: busy ? null : (values) {
              if (values.isEmpty) return;
              _run(tr('Сохранено'), () async {
                await ref.read(adbServiceProvider).setFrameRadioVolume(widget.tv, values.first);
                await _load();
              });
            },
          ),
        ),
        const Gap(8),
        if (st.version < AdbPackageManager.radioStationsLauncherVersion)
          Text(tr('Обновите лаунчер на телевизоре до версии 2.91, чтобы управлять списком станций.'),
              style: TextStyle(color: AppColors.warn, fontSize: 12, height: 1.4))
        else
          OutlinedButton.icon(
            icon: const Icon(Icons.radio_outlined, size: 18),
            label: Text(tr('Радиостанции')),
            onPressed: busy ? null : _openRadioStations,
          ),
      ],
    ];
  }'''
open_method = r'''  Future<void> _openRadioStations() async {
    await Navigator.of(context).push<void>(
      MaterialPageRoute(builder: (_) => FrameRadioStationsScreen(tv: widget.tv)),
    );
    if (mounted) await _load();
  }

'''
replace_method(
    screen,
    "  List<Widget> _radioBlock(LauncherState st, bool busy) {\n",
    "  Future<void> _addMusic() async {\n",
    radio_method,
    "Replace radio settings block with volume selector",
)
once(screen, "  Future<void> _addMusic() async {\n", open_method + "  Future<void> _addMusic() async {\n", "Add station manager navigation")

# Demo TV mirrors the real provider so integration tests cover read/write round trips.
demo = ROOT / "lib/services/demo_tv.dart"
once(
    demo,
    "'frameRadio': s.look['frameRadio'] ?? '1', ...s.look};",
    "'frameRadio': s.look['frameRadio'] ?? '1', 'radioVolume': s.look['radioVolume'] ?? '100', ...s.look};",
    "Expose default radio volume in demo TV state",
)
once(
    demo,
    "frameRadio|liveWallOn|",
    "frameRadio|radioVolume|liveWallOn|",
    "Parse radio volume in demo ADB broadcasts",
)

test = ROOT / "test/launcher_look_test.dart"
once(
    test,
    "    await api.setFrameRadio(tv, true);\n"
    "    expect((await api.launcherState(tv)).settings['frameRadio'], '1');\n",
    "    await api.setFrameRadio(tv, true);\n"
    "    expect((await api.launcherState(tv)).settings['frameRadio'], '1');\n"
    "    expect((await api.launcherState(tv)).settings['radioVolume'], '100');\n"
    "    await api.setFrameRadioVolume(tv, 75);\n"
    "    expect((await api.launcherState(tv)).settings['radioVolume'], '75');\n"
    "    await api.setFrameRadioVolume(tv, 0);\n"
    "    expect((await api.launcherState(tv)).settings['radioVolume'], '0');\n",
    "Test radio volume ADB round-trip",
)

# The TV-side change must be installed as an update over launcher 2.89.
manifest = ROOT / "launcher/AndroidManifest.xml"
once(manifest, 'android:versionCode="289"', 'android:versionCode="290"', "Bump TV launcher versionCode to 2.90")
once(manifest, 'android:versionName="2.89"', 'android:versionName="2.90"', "Bump TV launcher versionName to 2.90")
once(
    manager,
    "  static const bundledLauncherVersion = 289;\n",
    "  static const bundledLauncherVersion = 290;\n  static const frameRadioLauncherVersion = 290;\n",
    "Require TV launcher 2.90 for radio volume",
)

# Add a source-of-truth translation key. Other locales use the normal English fallback.
keys_path = ROOT / "tools/l10n/keys.json"
keys = json.loads(keys_path.read_text(encoding="utf-8"))
langs = json.loads((ROOT / "tools/l10n/langs.json").read_text(encoding="utf-8"))
source_text = "Громкость радио в слайдшоу"
if source_text not in keys:
    expected = len(keys)
    for lang in langs:
        path = ROOT / f"tools/l10n/tr_{lang}.json"
        values = json.loads(path.read_text(encoding="utf-8"))
        if len(values) != expected:
            raise SystemExit(f"{path.name}: expected {expected} translations, found {len(values)}")
        values.append("Radio volume during slideshow" if lang == "en" else "")
        path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    keys.append(source_text)
    keys_path.write_text(json.dumps(keys, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# Rebuild generated phone and launcher translations after the source table is extended.
import subprocess
subprocess.run([sys.executable, str(ROOT / "tools/l10n/gen.py")], cwd=ROOT, check=True)

# Fail the build rather than ship a UI that cannot change the active stream volume.
checks = {
    "TV preference": 'int radioVolume()' in prefs.read_text(encoding="utf-8"),
    "TV state row": '{"radioVolume", p.radioVolume()}' in state.read_text(encoding="utf-8"),
    "broadcast applies immediately": 'FrameRadio.applyActiveVolume(p.radioVolume())' in receiver.read_text(encoding="utf-8"),
    "radio reads persisted level": 'prepared.setVolume(volume, volume)' in radio.read_text(encoding="utf-8"),
    "phone ADB method": 'setFrameRadioVolume(TvDevice device, int volume)' in manager.read_text(encoding="utf-8"),
    "phone volume selector": "SegmentedButton<int>" in screen.read_text(encoding="utf-8")
        and "Громкость радио в слайдшоу" in screen.read_text(encoding="utf-8"),
    "demo TV round trip": "radioVolume" in demo.read_text(encoding="utf-8"),
    "TV launcher 2.90": 'android:versionName="2.90"' in manifest.read_text(encoding="utf-8")
        and 'android:versionCode="290"' in manifest.read_text(encoding="utf-8"),
    "phone requires radio launcher 290": "frameRadioLauncherVersion = 290" in manager.read_text(encoding="utf-8"),
}
failed = [name for name, ok in checks.items() if not ok]
if failed:
    raise SystemExit("TV radio-volume patch validation failed: " + ", ".join(failed))

print("TV radio volume: 0/25/50/75/100%, persisted and applied immediately.")
print("Phone UI, ADB command, TV settings provider, active MediaPlayer and demo test are wired.")
print("TV launcher version bumped to 2.90.")
