#!/usr/bin/env python3
from __future__ import annotations
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()

def once(path: Path, old: str, new: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    if new in source and old not in source:
        return
    if source.count(old) != 1:
        raise SystemExit(f"{label}: expected one anchor in {path}, got {source.count(old)}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")

def add_strings(items):
    keys_path = ROOT / "tools/l10n/keys.json"
    keys = json.loads(keys_path.read_text(encoding="utf-8"))
    langs = json.loads((ROOT / "tools/l10n/langs.json").read_text(encoding="utf-8"))
    for source, english in items:
        if source in keys:
            continue
        expected = len(keys)
        for lang in langs:
            p = ROOT / f"tools/l10n/tr_{lang}.json"
            values = json.loads(p.read_text(encoding="utf-8"))
            if len(values) != expected:
                raise SystemExit(f"{p.name}: expected {expected} rows, got {len(values)}")
            values.append(english if lang == "en" else "")
            p.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        keys.append(source)
    keys_path.write_text(json.dumps(keys, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    import subprocess
    subprocess.run([sys.executable, str(ROOT / "tools/l10n/gen.py")], cwd=ROOT, check=True)

launcher = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher"
prefs = launcher / "Prefs.java"
config = launcher / "ConfigReceiver.java"
state = launcher / "StateProvider.java"
service = launcher / "HomeKeyService.java"
home = launcher / "HomeActivity.java"
manifest = ROOT / "launcher/AndroidManifest.xml"
manager = ROOT / "lib/services/adb_package_manager.dart"
screen = ROOT / "lib/screens/remote_screen.dart"
voice = ROOT / "lib/services/voice_commands.dart"

once(prefs,
'''W_TEMP = "weatherTemp", W_CODE = "weatherCode", W_TS = "weatherTs", W_ERR = "weatherErr";''',
'''W_TEMP = "weatherTemp", W_CODE = "weatherCode", W_TS = "weatherTs", W_ERR = "weatherErr",
            SLEEP_PIN = "sleepPinHash", SLEEP_LOCK = "sleepLockActive";''',
"Sleep PIN preference keys")
once(prefs,
'''    boolean checkPin(String pin) { return hasPin() && hash(pin).equals(sp.getString(PIN, "")); }

    private static String hash(String pin) {''',
'''    boolean checkPin(String pin) { return hasPin() && hash(pin).equals(sp.getString(PIN, "")); }

    boolean hasSleepPin() { return sp.contains(SLEEP_PIN); }
    void setSleepPin(String pin) {
        if (pin == null || !pin.matches("[0-9]{4}")) return;
        sp.edit().putString(SLEEP_PIN, hash("sleep:" + pin))
                .remove("sleepPinFails").remove("sleepPinBlockUntil").apply();
    }
    boolean sleepLockActive() { return sp.getBoolean(SLEEP_LOCK, false); }
    void setSleepLockActive(boolean active) { sp.edit().putBoolean(SLEEP_LOCK, active).apply(); }
    int sleepPinWaitSeconds() {
        long left = sp.getLong("sleepPinBlockUntil", 0L) - System.currentTimeMillis();
        return left <= 0 ? 0 : (int) Math.ceil(left / 1000.0);
    }
    boolean checkSleepPin(String pin) {
        if (sleepPinWaitSeconds() > 0) return false;
        if (pin != null && pin.matches("[0-9]{4}") && hasSleepPin()
                && hash("sleep:" + pin).equals(sp.getString(SLEEP_PIN, ""))) {
            sp.edit().remove("sleepPinFails").remove("sleepPinBlockUntil").apply();
            return true;
        }
        int failures = sp.getInt("sleepPinFails", 0) + 1;
        if (failures >= 5) {
            sp.edit().putInt("sleepPinFails", 0)
                    .putLong("sleepPinBlockUntil", System.currentTimeMillis() + 30_000L).apply();
        } else {
            sp.edit().putInt("sleepPinFails", failures).apply();
        }
        return false;
    }

    private static String hash(String pin) {''',
"Sleep PIN storage and verification")

once(config,
'''    public void onReceive(Context context, Intent intent) {
        if ("com.p8495pstar.tvassistant.launcher.PASTE".equals(intent.getAction())) {''',
'''    public void onReceive(Context context, Intent intent) {
        if ((context.getPackageName() + ".SLEEP_LOCK").equals(intent.getAction())) {
            Prefs p = new Prefs(context);
            if (!p.hasSleepPin()) {
                HomeKeyService.log("sleep lock: refused — no four-digit PIN is configured");
                setResultCode(2);
                return;
            }
            p.setSleepLockActive(true);
            HomeKeyService s = HomeKeyService.running;
            if (s != null) s.updateKeyFilter();
            HomeKeyService.log("sleep lock: activated after the sleep timer");
            setResultCode(1);
            return;
        }
        if ("com.p8495pstar.tvassistant.launcher.PASTE".equals(intent.getAction())) {''',
"Sleep-lock broadcast handler")
once(config,
'''        String pin = intent.getStringExtra("pin");
        if (Pin.valid(pin)) p.setPin(pin);''',
'''        String pin = intent.getStringExtra("pin");
        if (Pin.valid(pin)) p.setPin(pin);
        if (intent.hasExtra("sleepPin")) {
            String sleepPin = intent.getStringExtra("sleepPin");
            if (sleepPin == null || !sleepPin.matches("[0-9]{4}")) {
                setResultCode(2);
                return;
            }
            p.setSleepPin(sleepPin);
            setResultCode(1);
            HomeKeyService.log("sleep lock: four-digit PIN updated");
        }''',
"Apply four-digit sleep PIN")

once(state,
'''            c.addRow(new Object[]{"pin", p.hasPin() ? 1 : 0});
            c.addRow(new Object[]{"wallpaper", Wallpaper.exists(getContext()) ? 1 : 0});''',
'''            c.addRow(new Object[]{"pin", p.hasPin() ? 1 : 0});
            c.addRow(new Object[]{"sleepLocked", p.sleepLockActive() ? 1 : 0});
            c.addRow(new Object[]{"sleepPinSet", p.hasSleepPin() ? 1 : 0});
            c.addRow(new Object[]{"sleepServiceRunning", HomeKeyService.running != null ? 1 : 0});
            c.addRow(new Object[]{"sleepFilterCapable", HomeKeyService.keyFilterCapable() ? 1 : 0});
            c.addRow(new Object[]{"wallpaper", Wallpaper.exists(getContext()) ? 1 : 0});''',
"Expose sleep-lock state")

once(service,
'''    /** Catch keys only where the phone app found it needed (Prefs.keyFilter): where Home opens
     *  us by itself the filter only costs key repeat. The redirect of a stock screen that pops
     *  up at power-on works without it. */
    void updateKeyFilter() {''',
'''    static boolean keyFilterCapable() {
        HomeKeyService s = running;
        if (s == null) return false;
        try {
            android.accessibilityservice.AccessibilityServiceInfo info = s.getServiceInfo();
            return info != null && (info.getCapabilities() & 8) != 0;
        } catch (Throwable ignored) {
            return false;
        }
    }

    /** Catch keys only where the phone app found it needed (Prefs.keyFilter): where Home opens
     *  us by itself the filter only costs key repeat. The redirect of a stock screen that pops
     *  up at power-on works without it. */
    void updateKeyFilter() {''',
"Check launcher key-filter capability")
once(service,
'''            boolean want = !keyMap.isEmpty() || learn != null || volumeFiltered(this, p) || prayerView != null;''',
'''            boolean want = p.sleepLockActive() || !keyMap.isEmpty() || learn != null
                    || volumeFiltered(this, p) || prayerView != null;''',
"Keep key interception active while sleep-locked")
once(service,
'''        updateKeyFilter();
        updateNight();
        schedulePrayer();
        refreshStockHomes();''',
'''        updateKeyFilter();
        updateNight();
        schedulePrayer();
        if (new Prefs(this).sleepLockActive()) {
            handler.postDelayed(() -> SleepLockActivity.show(this, "service connected"), 500);
        }
        refreshStockHomes();''',
"Restore sleep lock when the service reconnects")
once(service,
'''                Prefs p = new Prefs(HomeKeyService.this);
                final String auto = p.autostart();''',
'''                Prefs p = new Prefs(HomeKeyService.this);
                if (p.sleepLockActive()) {
                    handler.postDelayed(() -> SleepLockActivity.show(HomeKeyService.this, "screen on"), 250);
                    return;
                }
                final String auto = p.autostart();''',
"Show PIN screen before TV autostart")
once(service,
'''    protected boolean onKeyEvent(KeyEvent e) {
        int code = e.getKeyCode();
        // 2.08: Back closes the prayer plate and stops its sound''',
'''    protected boolean onKeyEvent(KeyEvent e) {
        int code = e.getKeyCode();
        if (new Prefs(this).sleepLockActive()) {
            boolean allowed = code == KeyEvent.KEYCODE_POWER || code == KeyEvent.KEYCODE_TV_POWER
                    || code == KeyEvent.KEYCODE_WAKEUP || code == KeyEvent.KEYCODE_SLEEP
                    || code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN
                    || code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT
                    || code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER;
            if (!allowed) return true;
            boolean power = code == KeyEvent.KEYCODE_POWER || code == KeyEvent.KEYCODE_TV_POWER
                    || code == KeyEvent.KEYCODE_WAKEUP || code == KeyEvent.KEYCODE_SLEEP;
            if (!power && !SleepLockActivity.up) {
                SleepLockActivity.show(this, "allowed key");
                return true;
            }
            return false;
        }
        // 2.08: Back closes the prayer plate and stops its sound''',
"Whitelist only power and PIN-navigation keys")
once(service,
'''        String cls = ecls == null ? "" : ecls.toString();
        // «The owner is still in it»: Google TV draws its panels from the home package, so there''',
'''        String cls = ecls == null ? "" : ecls.toString();
        if (new Prefs(this).sleepLockActive()) {
            android.os.PowerManager pm = (android.os.PowerManager) getSystemService(POWER_SERVICE);
            if ((pm == null || pm.isInteractive()) && !pkg.equals(getPackageName())) {
                SleepLockActivity.show(this, pkg);
                return;
            }
        }
        // «The owner is still in it»: Google TV draws its panels from the home package, so there''',
"Reopen PIN screen over any external app")

once(home,
'''        // 2.39: the kids' time is over / bedtime: the lock screen, not the home
        if (KidsTime.state(this) != KidsTime.FREE && !KidsLockActivity.up) KidsLockActivity.show(this, "home");''',
'''        // The sleep lock takes precedence over kids mode and app autostart.
        boolean sleepLocked = prefs.sleepLockActive();
        if (sleepLocked) SleepLockActivity.show(this, "home");
        // 2.39: the kids' time is over / bedtime: the lock screen, not the home
        else if (KidsTime.state(this) != KidsTime.FREE && !KidsLockActivity.up) KidsLockActivity.show(this, "home");''',
"Prioritise the timer PIN over the kids screen")
once(home,
'''        maybeAutostart();
        main.removeCallbacks(weatherTick);''',
'''        if (!sleepLocked) maybeAutostart();
        main.removeCallbacks(weatherTick);''',
"Skip app autostart while sleep-locked")


def region(path: Path, start: str, end: str, replacement: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    if replacement.strip() in source:
        return
    if source.count(start) != 1 or source.count(end) != 1:
        raise SystemExit(f"{label}: expected unique source region in {path}")
    a = source.index(start)
    b = source.index(end, a + len(start))
    if b <= a:
        raise SystemExit(f"{label}: invalid source range in {path}")
    path.write_text(source[:a] + replacement.rstrip() + "\n\n" + source[b:], encoding="utf-8")

activity = launcher / "SleepLockActivity.java"
activity.write_text((Path(__file__).resolve().parent.parent / "patches/SleepLockActivity.java").read_text(encoding="utf-8"), encoding="utf-8")

once(manifest,
'''        <activity
            android:name=".KidsLockActivity"
            android:theme="@style/HomeTheme"
            android:exported="false"
            android:launchMode="singleTask"
            android:excludeFromRecents="true"
            android:screenOrientation="landscape" />''',
'''        <activity
            android:name=".KidsLockActivity"
            android:theme="@style/HomeTheme"
            android:exported="false"
            android:launchMode="singleTask"
            android:excludeFromRecents="true"
            android:screenOrientation="landscape" />

        <activity
            android:name=".SleepLockActivity"
            android:theme="@style/HomeTheme"
            android:exported="false"
            android:launchMode="singleTask"
            android:excludeFromRecents="true"
            android:screenOrientation="landscape" />''',
"Register sleep PIN activity")
once(manifest,
'''                <action android:name="com.p8495pstar.tvassistant.launcher.PASTE" />''',
'''                <action android:name="com.p8495pstar.tvassistant.launcher.PASTE" />
                <action android:name="com.p8495pstar.tvassistant.launcher.SLEEP_LOCK" />''',
"Register sleep-lock broadcast action")

region(manager,
'''  /// Puts the TV to sleep in [minutes] (a shell timer on the TV itself: works with the phone
  /// away). 0 cancels.
  Future<void> sleepTimer(TvDevice device, int minutes) async {''',
'''  /// Fully uninstall an app the owner installed.''',
'''  Future<bool?> sleepLockActive(TvDevice device) async {
    final adb = AdbClient.open(host: device.ipAddress, port: device.port);
    try {
      await adb.connect();
      final out = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
      final match = RegExp(r'key=sleepLocked, value=([01])').firstMatch(out);
      return match == null ? null : match.group(1) == '1';
    } catch (_) {
      return null;
    } finally {
      adb.close();
    }
  }

  /// The timer and PIN state stay on the TV after the phone disconnects.
  Future<void> sleepTimer(TvDevice device, int minutes, {String? pin}) async {
    const allowed = [1, 5, 10, 15, 20, 25, 30, 40, 50, 60];
    if (minutes < 0 || (minutes > 0 && !allowed.contains(minutes))) {
      throw AdbException('Недопустимое время таймера.');
    }
    if (minutes > 0 && pin != null && !RegExp(r'^[0-9]{4}
      throw AdbException('Введите ровно 4 цифры PIN-кода.');
    }

    final adb = AdbClient.open(host: device.ipAddress, port: device.port);
    try {
      await adb.connect();
      final pidFile = _sleepPid;
      if (minutes == 0) {
        await adb.shell('[ -f ' + pidFile + ' ] && kill \\$(cat ' + pidFile + ') 2>/dev/null; rm -f ' + pidFile);
        return;
      }

      final installed = await _launcherVer(adb);
      if (installed < bundledLauncherVersion) {
        throw AdbException('Для таймера с PIN обновите лаунчер телевизора до версии 2.94.');
      }
      var state = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
      if (!RegExp(r'key=sleepServiceRunning, value=1').hasMatch(state)) {
        throw AdbException('Для PIN-блокировки запустите службу «Кнопка Домой» в лаунчере телевизора.');
      }
      if (!RegExp(r'key=sleepFilterCapable, value=1').hasMatch(state)) {
        throw AdbException('Этот телевизор не разрешает лаунчеру перехватывать кнопки пульта.');
      }
      final enabled = await adb.shell('settings get secure enabled_accessibility_services');
      if (!enabled.split(':').any(_isHomeKeyService)) {
        throw AdbException('Включите службу «Кнопка Домой» в настройках специальных возможностей телевизора.');
      }

      if (pin != null) {
        await adb.shell('am broadcast -n ' + launcherPkg + '/.ConfigReceiver -a ' + launcherPkg
            + '.APPLY --es sleepPin ' + _sq(pin));
        state = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
      }
      if (!RegExp(r'key=sleepPinSet, value=1').hasMatch(state)) {
        throw AdbException('Сначала задайте 4-значный код в Пульте → Таймер выключения.');
      }

      await adb.shell('[ -f ' + pidFile + ' ] && kill \\$(cat ' + pidFile + ') 2>/dev/null; rm -f ' + pidFile);
      final seconds = minutes * 60;
      final job = 'echo \\$\\$ > ' + pidFile + '; sleep ' + seconds.toString()
          + '; rm -f ' + pidFile + '; am broadcast -n ' + launcherPkg
          + '/.ConfigReceiver -a ' + launcherPkg + '.SLEEP_LOCK >/dev/null 2>&1; sleep 1; input keyevent 223';
      await adb.shell('if command -v setsid >/dev/null 2>&1; then setsid sh -c ' + _sq(job)
          + ' >/dev/null 2>&1 < /dev/null & else nohup sh -c ' + _sq(job)
          + ' >/dev/null 2>&1 < /dev/null & fi');
    } finally {
      adb.close();
    }
  }

''',
"Replace sleep timer with TV-side PIN lock")

once(voice,
'''      if (m != null && m > 0 && m <= 600) return c(VoiceKind.sleep, n: m);''',
'''      if (m != null && const [1, 5, 10, 15, 20, 25, 30, 40, 50, 60].contains(m)) {
        return c(VoiceKind.sleep, n: m);
      }''',
"Restrict voice timer to supported durations")

once(screen,
'''  int _sleepMin = 0;
  DateTime? _sleepAt;
  String? _busy; // what is being sent to the TV right now''',
'''  int _sleepMin = 0;
  DateTime? _sleepAt;
  bool _sleepLocked = false;
  bool _sleepStatusLoaded = false;
  bool _sleepPollBusy = false;
  String? _sleepStatusTv;
  Timer? _sleepPoll;
  String? _busy; // what is being sent to the TV right now''',
"Phone-side sleep-lock state")
once(screen,
'''    RemoteLayout.ensureLoaded();
    Mirror.sync();''',
'''    RemoteLayout.ensureLoaded();
    _sleepPoll = Timer.periodic(const Duration(seconds: 4), (_) {
      final tv = ref.read(currentTvProvider);
      if (tv != null) _refreshSleepLock(tv);
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final tv = ref.read(currentTvProvider);
      if (tv != null) _refreshSleepLock(tv);
    });
    Mirror.sync();''',
"Poll sleep-lock state while the remote is open")
once(screen,
'''    RemoteLayout.current.removeListener(_onLayout);
    _closeMouse();''',
'''    RemoteLayout.current.removeListener(_onLayout);
    _sleepPoll?.cancel();
    _closeMouse();''',
"Stop lock polling when leaving the remote")
once(screen,
'''  void _key(TvDevice tv, int code) =>
      ref.read(remoteProvider.notifier).key(tv.id, code);''',
'''  bool _lockedFor(TvDevice tv) => _sleepStatusTv == tv.id && _sleepLocked;

  Future<void> _refreshSleepLock(TvDevice tv) async {
    if (_sleepPollBusy) return;
    if (_sleepStatusTv != tv.id) {
      _sleepStatusTv = tv.id;
      _sleepLocked = false;
      _sleepStatusLoaded = false;
    }
    _sleepPollBusy = true;
    try {
      final locked = await ref.read(adbServiceProvider).sleepLockActive(tv);
      if (!mounted || ref.read(currentTvProvider)?.id != tv.id) return;
      if (locked != null) {
        if (!_sleepStatusLoaded || locked != _sleepLocked) {
          setState(() {
            _sleepLocked = locked;
            _sleepStatusLoaded = true;
          });
        }
      } else if (!_sleepStatusLoaded) {
        setState(() => _sleepStatusLoaded = true);
      }
    } catch (_) {
      if (mounted && !_sleepStatusLoaded) setState(() => _sleepStatusLoaded = true);
    } finally {
      _sleepPollBusy = false;
    }
  }

  void _key(TvDevice tv, int code) {
    if (_lockedFor(tv) && code != Keys.up && code != Keys.down && code != Keys.left
        && code != Keys.right && code != Keys.ok) return;
    ref.read(remoteProvider.notifier).key(tv.id, code);
  }''',
"Restrict mobile remote key commands during PIN lock")
once(screen,
'''  KeyEventResult _onKey(TvDevice tv, KeyEvent e) {
    if (e is! KeyDownEvent && e is! KeyRepeatEvent) {''',
'''  KeyEventResult _onKey(TvDevice tv, KeyEvent e) {
    if (_lockedFor(tv)) return KeyEventResult.handled;
    if (e is! KeyDownEvent && e is! KeyRepeatEvent) {''',
"Block phone hardware shortcuts while locked")

region(screen,
'''  Future<void> _sleep(TvDevice tv) async {''',
'''  /// 1.3.248: «Голос» — voice commands (phase 1).''',
'''  Future<void> _sleep(TvDevice tv) async {
    const options = [1, 5, 10, 15, 20, 25, 30, 40, 50, 60];
    final pin = TextEditingController();
    String? pinError;
    int? pick;
    String pinValue = '';
    try {
      pick = await showModalBottomSheet<int>(
        isScrollControlled: true,
        context: context,
        backgroundColor: AppColors.bgCard,
        builder: (ctx) => StatefulBuilder(
          builder: (ctx, setSheetState) => SheetScroll(child: SafeArea(
            child: Padding(
              padding: EdgeInsets.only(bottom: MediaQuery.of(ctx).viewInsets.bottom),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                Padding(
                  padding: const EdgeInsets.all(16),
                  child: Text(tr('Таймер выключения'),
                      style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: AppColors.fg)),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(18, 0, 18, 12),
                  child: TextField(
                    controller: pin,
                    keyboardType: TextInputType.number,
                    obscureText: true,
                    maxLength: 4,
                    decoration: InputDecoration(
                      labelText: tr('Код разблокировки (4 цифры)'),
                      hintText: tr('Введите 4 цифры'),
                      errorText: pinError,
                      counterText: '',
                    ),
                    onChanged: (_) {
                      if (pinError != null) setSheetState(() => pinError = null);
                    },
                  ),
                ),
                for (final m in options)
                  ListTile(
                    leading: Icon(Icons.bedtime_rounded, color: AppColors.accent),
                    title: Text(tr('Выключить через {0} мин', ['$m']), style: TextStyle(color: AppColors.fg)),
                    onTap: () {
                      if (!RegExp(r'^[0-9]{4}$').hasMatch(pin.text)) {
                        setSheetState(() => pinError = tr('Введите ровно 4 цифры'));
                        return;
                      }
                      Navigator.pop(ctx, m);
                    },
                  ),
                if (_sleepAt != null)
                  ListTile(
                    leading: Icon(Icons.close_rounded, color: AppColors.warn),
                    title: Text(tr('Отменить таймер'), style: TextStyle(color: AppColors.fg)),
                    onTap: () => Navigator.pop(ctx, 0),
                  ),
                const Gap(8),
              ]),
            ),
          )),
        ),
      );
      pinValue = pin.text;
    } finally {
      pin.dispose();
    }
    if (pick == null) return;
    await _run(tr('Ставим таймер…'), () async {
      await ref.read(adbServiceProvider).sleepTimer(tv, pick!, pin: pick == 0 ? null : pinValue);
      _showCommandReply(const RemoteCommandReply(true, true));
      setState(() {
        _sleepMin = pick!;
        _sleepAt = pick == 0 ? null : DateTime.now().add(Duration(minutes: pick!));
      });
      _snack(pick == 0 ? tr('Таймер сна отменён.') : tr('Телевизор выключится через {0} мин.', ['$pick']));
    });
  }

''',
"Sleep timer choices and PIN field")

once(screen,
'''    final body = tv == null
        ? _noTv()
        : SingleChildScrollView(''',
'''    final body = tv == null
        ? _noTv()
        : (!_sleepStatusLoaded || _sleepStatusTv != tv.id)
            ? _sleepStatusLoading()
            : _lockedFor(tv)
                ? _sleepLockedBody(tv)
                : SingleChildScrollView(''',
"Show restricted remote during sleep PIN lock")
once(screen,
'''          actions: [
        const HelpButton(),
        IconButton(tooltip: tr('Настроить пульт'), onPressed: _openLayout, icon: const Icon(Icons.tune_rounded)),
        if (tv != null)
          IconButton(tooltip: tr('Голос'), onPressed: _openVoice, icon: const Icon(Icons.mic_rounded)),
      ]),''',
'''          actions: tv != null && _lockedFor(tv)
              ? const []
              : [
                  const HelpButton(),
                  IconButton(tooltip: tr('Настроить пульт'), onPressed: _openLayout, icon: const Icon(Icons.tune_rounded)),
                  if (tv != null)
                    IconButton(tooltip: tr('Голос'), onPressed: _openVoice, icon: const Icon(Icons.mic_rounded)),
                ]),''',
"Hide phone-only tools while locked")
once(screen,
'''  /// A word of the mode switch on one line, smaller when it does not fit. With the bundled font''',
'''  Widget _sleepStatusLoading() => Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          const CircularProgressIndicator(),
          const Gap(12),
          Text(tr('Проверяем блокировку телевизора…'), style: TextStyle(color: AppColors.fgMid)),
        ]),
      );

  Widget _sleepLockedBody(TvDevice tv) => SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 24, 20, 30),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Icon(Icons.lock_rounded, size: 42, color: AppColors.accent),
          const Gap(10),
          Text(tr('Телевизор заблокирован'),
              style: AppFonts.syne(fontSize: 20, fontWeight: FontWeight.w800, color: AppColors.fg)),
          const Gap(6),
          Text(tr('Введите 4-значный код на экране телевизора'),
              textAlign: TextAlign.center, style: TextStyle(color: AppColors.fgMid)),
          const Gap(22),
          _RoundButton(
            icon: Icons.power_settings_new_rounded,
            label: tr('Питание'),
            color: AppColors.danger,
            onTap: () => _power(tv),
          ),
          const Gap(22),
          _DPad(onKey: (code) => _key(tv, code)),
        ]),
      );

  /// A word of the mode switch on one line, smaller when it does not fit. With the bundled font''',
"Add lock-only mobile remote view")
add_strings([
    ("Телевизор заблокирован", "TV locked"),
    ("Введите 4-значный код, чтобы продолжить", "Enter the 4-digit code to continue"),
    ("Введите 4-значный код на экране телевизора", "Enter the 4-digit code on the TV screen"),
    ("Выберите цифры стрелками и нажимайте OK", "Use the arrows to select digits and press OK"),
    ("Введите ровно 4 цифры", "Enter exactly 4 digits"),
    ("Нажмите «Ввод» для подтверждения", "Press Enter to confirm"),
    ("Неверный код", "Incorrect code"),
    ("Слишком много попыток. Подождите 30 секунд", "Too many attempts. Wait 30 seconds"),
    ("Удалить", "Delete"),
    ("Ввод", "Enter"),
    ("Код разблокировки (4 цифры)", "Unlock code (4 digits)"),
    ("Введите 4 цифры", "Enter 4 digits"),
    ("Таймер выключения", "Sleep timer"),
    ("Проверяем блокировку телевизора…", "Checking TV lock status…"),
])

once(manifest, 'android:versionCode="293"', 'android:versionCode="294"', "TV launcher versionCode")
once(manifest, 'android:versionName="2.93"', 'android:versionName="2.94"', "TV launcher versionName")
once(manager, "  static const bundledLauncherVersion = 293;\n",
     "  static const bundledLauncherVersion = 294;\n", "Phone bundled launcher version")

checks = {
    "separate hashed sleep PIN": 'hash("sleep:" + pin)' in prefs.read_text(encoding="utf-8"),
    "persistent TV lock": "sleepLockActive()" in prefs.read_text(encoding="utf-8"),
    "timer-expiry broadcast": ".SLEEP_LOCK" in config.read_text(encoding="utf-8") and "SLEEP_LOCK" in manifest.read_text(encoding="utf-8"),
    "four-digit TV keypad": activity.is_file() and "KEYCODE_DPAD_CENTER" in activity.read_text(encoding="utf-8"),
    "strict TV key whitelist": "KEYCODE_TV_POWER" in service.read_text(encoding="utf-8") and "SleepLockActivity.up" in service.read_text(encoding="utf-8"),
    "phone status polling": "sleepLockActive(TvDevice device)" in manager.read_text(encoding="utf-8"),
    "requested timer options": all(str(m) in screen.read_text(encoding="utf-8") for m in [1,5,10,15,20,25,30,40,50,60]),
    "PIN required before scheduling": "sleepTimer(tv, pick!, pin:" in screen.read_text(encoding="utf-8"),
    "voice timer duration choices": "const [1, 5, 10, 15, 20, 25, 30, 40, 50, 60]" in voice.read_text(encoding="utf-8"),
    "launcher version 2.94": 'android:versionCode="294"' in manifest.read_text(encoding="utf-8") and "bundledLauncherVersion = 294" in manager.read_text(encoding="utf-8"),
}
failed = [name for name, ok in checks.items() if not ok]
if failed:
    raise SystemExit("Sleep timer PIN patch failed checks: " + ", ".join(failed))
print("Sleep timer PIN lock patched: TV-side timer, hashed four-digit PIN, restricted TV/phone remote and keypad.")
).hasMatch(pin)) {
      throw AdbException('Введите ровно 4 цифры PIN-кода.');
    }

    final adb = AdbClient.open(host: device.ipAddress, port: device.port);
    try {
      await adb.connect();
      final pidFile = _sleepPid;
      if (minutes == 0) {
        await adb.shell('[ -f ' + pidFile + ' ] && kill \\$(cat ' + pidFile + ') 2>/dev/null; rm -f ' + pidFile);
        return;
      }

      final installed = await _launcherVer(adb);
      if (installed < bundledLauncherVersion) {
        throw AdbException('Для таймера с PIN обновите лаунчер телевизора до версии 2.94.');
      }
      final state = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
      if (!RegExp(r'key=sleepServiceRunning, value=1').hasMatch(state)) {
        throw AdbException('Для PIN-блокировки запустите службу «Кнопка Домой» в лаунчере телевизора.');
      }
      if (!RegExp(r'key=sleepFilterCapable, value=1').hasMatch(state)) {
        throw AdbException('Этот телевизор не разрешает лаунчеру перехватывать кнопки пульта.');
      }
      final enabled = await adb.shell('settings get secure enabled_accessibility_services');
      if (!enabled.split(':').any(_isHomeKeyService)) {
        throw AdbException('Включите службу «Кнопка Домой» в настройках специальных возможностей телевизора.');
      }

      await adb.shell('am broadcast -n ' + launcherPkg + '/.ConfigReceiver -a ' + launcherPkg
          + '.APPLY --es sleepPin ' + _sq(pin!));
      final saved = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
      if (!RegExp(r'key=sleepPinSet, value=1').hasMatch(saved)) {
        throw AdbException('Телевизор не подтвердил сохранение PIN-кода. Таймер не запущен.');
      }

      await adb.shell('[ -f ' + pidFile + ' ] && kill \\$(cat ' + pidFile + ') 2>/dev/null; rm -f ' + pidFile);
      final seconds = minutes * 60;
      final job = 'echo \\$\\$ > ' + pidFile + '; sleep ' + seconds.toString()
          + '; rm -f ' + pidFile + '; am broadcast -n ' + launcherPkg
          + '/.ConfigReceiver -a ' + launcherPkg + '.SLEEP_LOCK >/dev/null 2>&1; sleep 1; input keyevent 223';
      await adb.shell('if command -v setsid >/dev/null 2>&1; then setsid sh -c ' + _sq(job)
          + ' >/dev/null 2>&1 < /dev/null & else nohup sh -c ' + _sq(job)
          + ' >/dev/null 2>&1 < /dev/null & fi');
    } finally {
      adb.close();
    }
  }

''',
"Replace sleep timer with TV-side PIN lock")

once(screen,
'''  int _sleepMin = 0;
  DateTime? _sleepAt;
  String? _busy; // what is being sent to the TV right now''',
'''  int _sleepMin = 0;
  DateTime? _sleepAt;
  bool _sleepLocked = false;
  bool _sleepStatusLoaded = false;
  bool _sleepPollBusy = false;
  String? _sleepStatusTv;
  Timer? _sleepPoll;
  String? _busy; // what is being sent to the TV right now''',
"Phone-side sleep-lock state")
once(screen,
'''    RemoteLayout.ensureLoaded();
    Mirror.sync();''',
'''    RemoteLayout.ensureLoaded();
    _sleepPoll = Timer.periodic(const Duration(seconds: 4), (_) {
      final tv = ref.read(currentTvProvider);
      if (tv != null) _refreshSleepLock(tv);
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final tv = ref.read(currentTvProvider);
      if (tv != null) _refreshSleepLock(tv);
    });
    Mirror.sync();''',
"Poll sleep-lock state while the remote is open")
once(screen,
'''    RemoteLayout.current.removeListener(_onLayout);
    _closeMouse();''',
'''    RemoteLayout.current.removeListener(_onLayout);
    _sleepPoll?.cancel();
    _closeMouse();''',
"Stop lock polling when leaving the remote")
once(screen,
'''  void _key(TvDevice tv, int code) =>
      ref.read(remoteProvider.notifier).key(tv.id, code);''',
'''  bool _lockedFor(TvDevice tv) => _sleepStatusTv == tv.id && _sleepLocked;

  Future<void> _refreshSleepLock(TvDevice tv) async {
    if (_sleepPollBusy) return;
    if (_sleepStatusTv != tv.id) {
      _sleepStatusTv = tv.id;
      _sleepLocked = false;
      _sleepStatusLoaded = false;
    }
    _sleepPollBusy = true;
    try {
      final locked = await ref.read(adbServiceProvider).sleepLockActive(tv);
      if (!mounted || ref.read(currentTvProvider)?.id != tv.id) return;
      if (locked != null) {
        if (!_sleepStatusLoaded || locked != _sleepLocked) {
          setState(() {
            _sleepLocked = locked;
            _sleepStatusLoaded = true;
          });
        }
      } else if (!_sleepStatusLoaded) {
        setState(() => _sleepStatusLoaded = true);
      }
    } catch (_) {
      if (mounted && !_sleepStatusLoaded) setState(() => _sleepStatusLoaded = true);
    } finally {
      _sleepPollBusy = false;
    }
  }

  void _key(TvDevice tv, int code) {
    if (_lockedFor(tv) && code != Keys.up && code != Keys.down && code != Keys.left
        && code != Keys.right && code != Keys.ok) return;
    ref.read(remoteProvider.notifier).key(tv.id, code);
  }''',
"Restrict mobile remote key commands during PIN lock")
once(screen,
'''  KeyEventResult _onKey(TvDevice tv, KeyEvent e) {
    if (e is! KeyDownEvent && e is! KeyRepeatEvent) {''',
'''  KeyEventResult _onKey(TvDevice tv, KeyEvent e) {
    if (_lockedFor(tv)) return KeyEventResult.handled;
    if (e is! KeyDownEvent && e is! KeyRepeatEvent) {''',
"Block phone hardware shortcuts while locked")

region(screen,
'''  Future<void> _sleep(TvDevice tv) async {''',
'''  /// 1.3.248: «Голос» — voice commands (phase 1).''',
'''  Future<void> _sleep(TvDevice tv) async {
    const options = [1, 5, 10, 15, 20, 25, 30, 40, 50, 60];
    final pin = TextEditingController();
    String? pinError;
    int? pick;
    String pinValue = '';
    try {
      pick = await showModalBottomSheet<int>(
        isScrollControlled: true,
        context: context,
        backgroundColor: AppColors.bgCard,
        builder: (ctx) => StatefulBuilder(
          builder: (ctx, setSheetState) => SheetScroll(child: SafeArea(
            child: Padding(
              padding: EdgeInsets.only(bottom: MediaQuery.of(ctx).viewInsets.bottom),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                Padding(
                  padding: const EdgeInsets.all(16),
                  child: Text(tr('Таймер выключения'),
                      style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: AppColors.fg)),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(18, 0, 18, 12),
                  child: TextField(
                    controller: pin,
                    keyboardType: TextInputType.number,
                    obscureText: true,
                    maxLength: 4,
                    decoration: InputDecoration(
                      labelText: tr('Код разблокировки (4 цифры)'),
                      hintText: tr('Введите 4 цифры'),
                      errorText: pinError,
                      counterText: '',
                    ),
                    onChanged: (_) {
                      if (pinError != null) setSheetState(() => pinError = null);
                    },
                  ),
                ),
                for (final m in options)
                  ListTile(
                    leading: Icon(Icons.bedtime_rounded, color: AppColors.accent),
                    title: Text(tr('Выключить через {0} мин', ['$m']), style: TextStyle(color: AppColors.fg)),
                    onTap: () {
                      if (!RegExp(r'^[0-9]{4}$').hasMatch(pin.text)) {
                        setSheetState(() => pinError = tr('Введите ровно 4 цифры'));
                        return;
                      }
                      Navigator.pop(ctx, m);
                    },
                  ),
                if (_sleepAt != null)
                  ListTile(
                    leading: Icon(Icons.close_rounded, color: AppColors.warn),
                    title: Text(tr('Отменить таймер'), style: TextStyle(color: AppColors.fg)),
                    onTap: () => Navigator.pop(ctx, 0),
                  ),
                const Gap(8),
              ]),
            ),
          )),
        ),
      );
      pinValue = pin.text;
    } finally {
      pin.dispose();
    }
    if (pick == null) return;
    await _run(tr('Ставим таймер…'), () async {
      await ref.read(adbServiceProvider).sleepTimer(tv, pick!, pin: pick == 0 ? null : pinValue);
      _showCommandReply(const RemoteCommandReply(true, true));
      setState(() {
        _sleepMin = pick!;
        _sleepAt = pick == 0 ? null : DateTime.now().add(Duration(minutes: pick!));
      });
      _snack(pick == 0 ? tr('Таймер сна отменён.') : tr('Телевизор выключится через {0} мин.', ['$pick']));
    });
  }

''',
"Sleep timer choices and PIN field")

once(screen,
'''    final body = tv == null
        ? _noTv()
        : SingleChildScrollView(''',
'''    final body = tv == null
        ? _noTv()
        : (!_sleepStatusLoaded || _sleepStatusTv != tv.id)
            ? _sleepStatusLoading()
            : _lockedFor(tv)
                ? _sleepLockedBody(tv)
                : SingleChildScrollView(''',
"Show restricted remote during sleep PIN lock")
once(screen,
'''          actions: [
        const HelpButton(),
        IconButton(tooltip: tr('Настроить пульт'), onPressed: _openLayout, icon: const Icon(Icons.tune_rounded)),
        if (tv != null)
          IconButton(tooltip: tr('Голос'), onPressed: _openVoice, icon: const Icon(Icons.mic_rounded)),
      ]),''',
'''          actions: tv != null && _lockedFor(tv)
              ? const []
              : [
                  const HelpButton(),
                  IconButton(tooltip: tr('Настроить пульт'), onPressed: _openLayout, icon: const Icon(Icons.tune_rounded)),
                  if (tv != null)
                    IconButton(tooltip: tr('Голос'), onPressed: _openVoice, icon: const Icon(Icons.mic_rounded)),
                ]),''',
"Hide phone-only tools while locked")
once(screen,
'''  /// A word of the mode switch on one line, smaller when it does not fit. With the bundled font''',
'''  Widget _sleepStatusLoading() => Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          const CircularProgressIndicator(),
          const Gap(12),
          Text(tr('Проверяем блокировку телевизора…'), style: TextStyle(color: AppColors.fgMid)),
        ]),
      );

  Widget _sleepLockedBody(TvDevice tv) => SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 24, 20, 30),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Icon(Icons.lock_rounded, size: 42, color: AppColors.accent),
          const Gap(10),
          Text(tr('Телевизор заблокирован'),
              style: AppFonts.syne(fontSize: 20, fontWeight: FontWeight.w800, color: AppColors.fg)),
          const Gap(6),
          Text(tr('Введите 4-значный код на экране телевизора'),
              textAlign: TextAlign.center, style: TextStyle(color: AppColors.fgMid)),
          const Gap(22),
          _RoundButton(
            icon: Icons.power_settings_new_rounded,
            label: tr('Питание'),
            color: AppColors.danger,
            onTap: () => _power(tv),
          ),
          const Gap(22),
          _DPad(onKey: (code) => _key(tv, code)),
        ]),
      );

  /// A word of the mode switch on one line, smaller when it does not fit. With the bundled font''',
"Add lock-only mobile remote view")
add_strings([
    ("Телевизор заблокирован", "TV locked"),
    ("Введите 4-значный код, чтобы продолжить", "Enter the 4-digit code to continue"),
    ("Введите 4-значный код на экране телевизора", "Enter the 4-digit code on the TV screen"),
    ("Выберите цифры стрелками и нажимайте OK", "Use the arrows to select digits and press OK"),
    ("Введите ровно 4 цифры", "Enter exactly 4 digits"),
    ("Нажмите «Ввод» для подтверждения", "Press Enter to confirm"),
    ("Неверный код", "Incorrect code"),
    ("Слишком много попыток. Подождите 30 секунд", "Too many attempts. Wait 30 seconds"),
    ("Удалить", "Delete"),
    ("Ввод", "Enter"),
    ("Код разблокировки (4 цифры)", "Unlock code (4 digits)"),
    ("Введите 4 цифры", "Enter 4 digits"),
    ("Таймер выключения", "Sleep timer"),
    ("Проверяем блокировку телевизора…", "Checking TV lock status…"),
])

once(manifest, 'android:versionCode="293"', 'android:versionCode="294"', "TV launcher versionCode")
once(manifest, 'android:versionName="2.93"', 'android:versionName="2.94"', "TV launcher versionName")
once(manager, "  static const bundledLauncherVersion = 293;\n",
     "  static const bundledLauncherVersion = 294;\n", "Phone bundled launcher version")

checks = {
    "separate hashed sleep PIN": 'hash("sleep:" + pin)' in prefs.read_text(encoding="utf-8"),
    "persistent TV lock": "sleepLockActive()" in prefs.read_text(encoding="utf-8"),
    "timer-expiry broadcast": ".SLEEP_LOCK" in config.read_text(encoding="utf-8") and "SLEEP_LOCK" in manifest.read_text(encoding="utf-8"),
    "four-digit TV keypad": activity.is_file() and "KEYCODE_DPAD_CENTER" in activity.read_text(encoding="utf-8"),
    "strict TV key whitelist": "KEYCODE_TV_POWER" in service.read_text(encoding="utf-8") and "SleepLockActivity.up" in service.read_text(encoding="utf-8"),
    "phone status polling": "sleepLockActive(TvDevice device)" in manager.read_text(encoding="utf-8"),
    "requested timer options": all(str(m) in screen.read_text(encoding="utf-8") for m in [1,5,10,15,20,25,30,40,50,60]),
    "PIN required before scheduling": "sleepTimer(tv, pick!, pin:" in screen.read_text(encoding="utf-8"),
    "launcher version 2.94": 'android:versionCode="294"' in manifest.read_text(encoding="utf-8") and "bundledLauncherVersion = 294" in manager.read_text(encoding="utf-8"),
}
failed = [name for name, ok in checks.items() if not ok]
if failed:
    raise SystemExit("Sleep timer PIN patch failed checks: " + ", ".join(failed))
print("Sleep timer PIN lock patched: TV-side timer, hashed four-digit PIN, restricted TV/phone remote and keypad.")
