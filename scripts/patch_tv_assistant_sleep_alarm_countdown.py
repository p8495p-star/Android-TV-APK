#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()

def once(path: Path, old: str, new: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    if new in source:
        return
    if source.count(old) != 1:
        raise SystemExit(f"{label}: expected exactly one anchor in {path}, got {source.count(old)}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")

def remove_line_once(path: Path, line: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    rows = source.splitlines(keepends=True)
    matches = [i for i, row in enumerate(rows) if row.strip() == line]
    if not matches:
        return
    if len(matches) != 1:
        raise SystemExit(f"{label}: expected one matching line in {path}, got {len(matches)}")
    del rows[matches[0]]
    path.write_text("".join(rows), encoding="utf-8")

def region(path: Path, start: str, end: str, replacement: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    if replacement.strip() in source:
        return
    if source.count(start) != 1 or source.count(end) != 1:
        raise SystemExit(f"{label}: expected unique source region in {path}")
    a = source.index(start)
    b = source.index(end, a + len(start))
    if b <= a:
        raise SystemExit(f"{label}: invalid source region in {path}")
    path.write_text(source[:a] + replacement.rstrip() + "\n\n" + source[b:], encoding="utf-8")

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
manager = ROOT / "lib/services/adb_package_manager.dart"
screen = ROOT / "lib/screens/remote_screen.dart"
manifest = ROOT / "launcher/AndroidManifest.xml"
service = launcher / "HomeKeyService.java"
state = launcher / "StateProvider.java"
boot = launcher / "BootReceiver.java"

once(service,
'''    static volatile HomeKeyService running;''',
'''    static volatile HomeKeyService running;

    /** Turns the TV screen off from the TV-side sleep timer. */
    static boolean sleepNow() {
        HomeKeyService service = running;
        if (service == null || android.os.Build.VERSION.SDK_INT < 28) {
            log("sleep timer: AccessibilityService is not available for screen-off");
            return false;
        }
        try {
            boolean ok = service.performGlobalAction(
                    android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_LOCK_SCREEN);
            log("sleep timer: GLOBAL_ACTION_LOCK_SCREEN " + (ok ? "accepted" : "not available"));
            return ok;
        } catch (Throwable t) {
            log("sleep timer: screen-off action failed: " + t);
            return false;
        }
    }''',
"Add TV-side screen-off action")

once(service,
'''        running = this;
        // 2.39: the kids' time (KidsTime) counted and watched from here''',
'''        running = this;
        SleepTimerReceiver.restore(this);
        // 2.39: the kids' time (KidsTime) counted and watched from here''',
"Recover timer when AccessibilityService reconnects")

once(service,
'''            @Override public void onReceive(Context c, Intent i) {
                refreshStockHomes();
                arm(60_000);''',
'''            @Override public void onReceive(Context c, Intent i) {
                refreshStockHomes();
                SleepTimerReceiver.restore(HomeKeyService.this);
                arm(60_000);''',
"Recover timer when TV screen turns on")

receiver = launcher / "SleepTimerReceiver.java"
receiver.write_text('''package com.p8495pstar.tvassistant.launcher;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

/** A TV-owned exact sleep alarm; it is independent of the phone and launcher Activity. */
public final class SleepTimerReceiver extends BroadcastReceiver {
    private static final String FIRE_ACTION = "com.p8495pstar.tvassistant.launcher.FIRE_SLEEP_TIMER";
    private static final String PREFS = "sleep_timer";
    private static final String DEADLINE = "deadline";

    static long deadline(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getLong(DEADLINE, 0L);
    }

    private static PendingIntent fireIntent(Context context) {
        Intent intent = new Intent(context, SleepTimerReceiver.class).setAction(FIRE_ACTION);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
        return PendingIntent.getBroadcast(context, 0, intent, flags);
    }

    static void schedule(Context context, long at) {
        Context app = context.getApplicationContext();
        app.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putLong(DEADLINE, at).apply();
        AlarmManager alarms = (AlarmManager) app.getSystemService(Context.ALARM_SERVICE);
        if (alarms == null) throw new IllegalStateException("AlarmManager is unavailable");
        PendingIntent pending = fireIntent(app);
        alarms.cancel(pending);
        if (at <= 0L) return;

        if (Build.VERSION.SDK_INT >= 23) {
            try {
                alarms.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pending);
            } catch (SecurityException e) {
                // Older / restricted OEM builds may disallow exact alarms. The inexact wakeup
                // fallback still fires while the TV is idle; the UI countdown uses the deadline.
                alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pending);
                HomeKeyService.log("sleep timer: exact alarm permission unavailable; using wakeup fallback");
            }
        } else if (Build.VERSION.SDK_INT >= 19) {
            alarms.setExact(AlarmManager.RTC_WAKEUP, at, pending);
        } else {
            alarms.set(AlarmManager.RTC_WAKEUP, at, pending);
        }
    }

    /** Re-arm a pending timer or expire it after the AccessibilityService reconnects. */
    static void restore(Context context) {
        long at = deadline(context);
        if (at <= 0L) return;
        if (at <= System.currentTimeMillis() + 1000L) {
            if (HomeKeyService.running == null) {
                HomeKeyService.log("sleep timer: expired while service offline; waiting for service reconnect");
                return;
            }
            HomeKeyService.log("sleep timer: recovering an expired timer after service reconnect");
            expire(context, "service reconnect");
            return;
        }
        try {
            schedule(context, at);
        } catch (Throwable t) {
            HomeKeyService.log("sleep timer: could not restore alarm: " + t);
        }
    }

    /** Idempotent expiry path shared by AlarmManager and the ADB shell fallback. */
    static void expire(Context context, String reason) {
        long at = deadline(context);
        if (at <= 0L || at > System.currentTimeMillis() + 1000L) return;
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().remove(DEADLINE).apply();
        Prefs prefs = new Prefs(context);
        if (prefs.hasSleepPin()) {
            prefs.setSleepLockActive(true);
            HomeKeyService service = HomeKeyService.running;
            if (service != null) service.updateKeyFilter();
        } else {
            HomeKeyService.log("sleep timer: no PIN is configured; screen will sleep without PIN lock");
        }
        boolean screenOff = HomeKeyService.sleepNow();
        if (!screenOff && prefs.hasSleepPin()) {
            SleepLockActivity.show(context, reason);
        }
        HomeKeyService.log("sleep timer: expired (" + reason + "); screen-off action "
                + (screenOff ? "accepted" : "not available"));
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || intent.getAction() == null) return;
        if (!FIRE_ACTION.equals(intent.getAction())) return;
        long at = deadline(context);
        if (at <= 0L) return;
        long left = at - System.currentTimeMillis();
        if (left > 1000L) {
            try {
                schedule(context, at);
                HomeKeyService.log("sleep timer: alarm arrived early; re-armed");
            } catch (Throwable t) {
                HomeKeyService.log("sleep timer: could not re-arm alarm: " + t);
            }
            return;
        }

        expire(context, "AlarmManager");
    }
}
''', encoding="utf-8")


control = launcher / "SleepTimerControlReceiver.java"
control.write_text('''package com.p8495pstar.tvassistant.launcher;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Privileged ADB entry point; actual AlarmManager delivery uses the private receiver. */
public final class SleepTimerControlReceiver extends BroadcastReceiver {
    private static final String SET_ACTION = "com.p8495pstar.tvassistant.launcher.SET_SLEEP_TIMER";
    private static final String EXPIRE_ACTION = "com.p8495pstar.tvassistant.launcher.EXPIRE_SLEEP_TIMER";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null) return;
        if (EXPIRE_ACTION.equals(intent.getAction())) {
            SleepTimerReceiver.expire(context, "ADB shell fallback");
            setResultCode(1);
            return;
        }
        if (!SET_ACTION.equals(intent.getAction())) return;
        long at = intent.getLongExtra("at", 0L);
        if (at > 0L && at <= System.currentTimeMillis()) {
            setResultCode(2);
            return;
        }
        try {
            SleepTimerReceiver.schedule(context, at);
            HomeKeyService.log(at > 0L
                    ? "sleep timer: alarm scheduled for " + at
                    : "sleep timer: cancelled");
            setResultCode(1);
        } catch (Throwable t) {
            HomeKeyService.log("sleep timer: could not schedule alarm: " + t);
            setResultCode(2);
        }
    }
}
''', encoding="utf-8")

once(manifest,
'''        <receiver
            android:name=".ConfigReceiver"''',
'''        <receiver
            android:name=".SleepTimerReceiver"
            android:exported="false" />

        <receiver
            android:name=".SleepTimerControlReceiver"
            android:exported="true"
            android:permission="android.permission.DUMP" />

        <receiver
            android:name=".ConfigReceiver"''',
"Register TV-side sleep alarm receiver")

once(state,
'''            c.addRow(new Object[]{"sleepLocked", p.sleepLockActive() ? 1 : 0});''',
'''            c.addRow(new Object[]{"sleepLocked", p.sleepLockActive() ? 1 : 0});
            c.addRow(new Object[]{"sleepTimerAt", SleepTimerReceiver.deadline(getContext())});''',
"Expose the saved timer deadline to the phone")

once(boot,
'''        final Context app = c.getApplicationContext();''',
'''        final Context app = c.getApplicationContext();
        SleepTimerReceiver.restore(app);''',
"Restore TV timer after reboot")

remove_line_once(manager,
"static const _sleepPid = '/data/local/tmp/tvcleanzer_sleep';",
"Remove obsolete detached shell timer PID")

region(manager,
'''  Future<bool?> sleepLockActive(TvDevice device) async {''',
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

  /// The deadline is stored on the TV, so the phone can restore its countdown after reopening.
  Future<int?> sleepTimerAt(TvDevice device) async {
    final adb = AdbClient.open(host: device.ipAddress, port: device.port);
    try {
      await adb.connect();
      final out = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
      final match = RegExp(r'key=sleepTimerAt, value=(\\d+)').firstMatch(out);
      final at = match == null ? null : int.tryParse(match.group(1)!);
      if (at == null || at <= 0) return null;
      final tvNow = int.tryParse((await adb.shell('date +%s')).trim());
      if (tvNow == null || tvNow <= 0) return at;
      // Convert the TV's remaining duration to the phone's clock domain.
      return DateTime.now().millisecondsSinceEpoch + at - tvNow * 1000;
    } catch (_) {
      return null;
    } finally {
      adb.close();
    }
  }

  /// The TV's AlarmManager owns the deadline; it survives disconnecting or minimizing the phone app.
  Future<void> sleepTimer(TvDevice device, int minutes, {String? pin}) async {
    const allowed = [1, 5, 10, 15, 20, 25, 30, 40, 50, 60];
    if (minutes < 0 || (minutes > 0 && !allowed.contains(minutes))) {
      throw AdbException('Недопустимое время таймера.');
    }
    if (minutes > 0 && pin != null && !RegExp(r'^[0-9]{4}$').hasMatch(pin)) {
      throw AdbException('Введите ровно 4 цифры PIN-кода.');
    }

    final adb = AdbClient.open(host: device.ipAddress, port: device.port);
    try {
      await adb.connect();
      final installed = await _launcherVer(adb);
      if (installed < bundledLauncherVersion) {
        final apk = await bundledLauncherApk();
        if (apk == null) {
          throw AdbException('В приложении нет встроенного лаунчера 2.97. Обновите TV Assistant.');
        }
        final result = await _installOne(adb, apk, const Duration(seconds: 90), flags: '-r');
        if (!result.contains('Success')) {
          throw AdbException(_installError(result, launcher: true));
        }
        // Updating the launcher restarts its process. BootReceiver restores its Accessibility
        // service; wait for it before accepting a timer that must lock the TV on wake.
        var ready = false;
        for (var attempt = 0; attempt < 20; attempt++) {
          final current = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
          if (RegExp(r'key=sleepServiceRunning, value=1').hasMatch(current)) {
            ready = true;
            break;
          }
          await Future<void>.delayed(const Duration(seconds: 1));
        }
        if (!ready) {
          throw AdbException('Лаунчер обновлён до 2.97, но служба «Кнопка Домой» ещё не запущена. Проверьте специальные возможности ТВ.');
        }
      }

      const pidFile = '/data/local/tmp/tvassistant_sleep_timer.pid';
      final stopFallback = 'if [ -f ' + pidFile + ' ]; then p=' + r'$(cat ' + pidFile + ')'
          + '; kill -TERM -' + r'$p' + ' 2>/dev/null || kill -TERM ' + r'$p'
          + ' 2>/dev/null; fi; rm -f ' + pidFile;
      if (minutes == 0) {
        await adb.shell(stopFallback);
        final cancel = await adb.shell('am broadcast -n ' + launcherPkg
            + '/.SleepTimerControlReceiver -a ' + launcherPkg + '.SET_SLEEP_TIMER --el at 0 2>&1');
        final cancelled = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
        if (!cancelled.contains('key=sleepTimerAt, value=0')) {
          throw AdbException('Телевизор не подтвердил отмену таймера: ' + cancel.trim());
        }
        return;
      }
      await adb.shell(stopFallback);

      var state = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
      if (!RegExp(r'key=sleepServiceRunning, value=1').hasMatch(state)) {
        throw AdbException('Для PIN-блокировки запустите службу «Кнопка Домой» в специальных возможностях ТВ.');
      }
      if (!RegExp(r'key=sleepFilterCapable, value=1').hasMatch(state)) {
        throw AdbException('Этот телевизор не разрешает лаунчеру перехватывать кнопки пульта.');
      }
      final enabled = await adb.shell('settings get secure enabled_accessibility_services');
      if (!enabled.split(':').any(_isHomeKeyService)) {
        throw AdbException('Включите службу «Кнопка Домой» в настройках специальных возможностей телевизора.');
      }

      if (pin != null) {
        final applied = await adb.shell('am broadcast -n ' + launcherPkg + '/.ConfigReceiver -a '
            + launcherPkg + '.APPLY --es sleepPin ' + _sq(pin) + ' 2>&1');
        state = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
        if (!RegExp(r'key=sleepPinSet, value=1').hasMatch(state)) {
          throw AdbException('Не удалось сохранить PIN-код на телевизоре: ' + applied.trim());
        }
      }
      if (!RegExp(r'key=sleepPinSet, value=1').hasMatch(state)) {
        throw AdbException('Сначала задайте 4-значный код в Пульте → Таймер выключения.');
      }

      final tvNow = int.tryParse((await adb.shell('date +%s')).trim());
      if (tvNow == null || tvNow <= 0) {
        throw AdbException('Не удалось получить системное время телевизора.');
      }
      final at = tvNow * 1000 + minutes * 60 * 1000;
      final scheduled = await adb.shell('am broadcast -n ' + launcherPkg
          + '/.SleepTimerControlReceiver -a ' + launcherPkg + '.SET_SLEEP_TIMER --el at '
          + at.toString() + ' 2>&1');
      final confirmed = await adb.shell('content query --uri content://' + launcherPkg + '.state/settings 2>/dev/null');
      if (!confirmed.contains('key=sleepTimerAt, value=' + at.toString())) {
        throw AdbException('Таймер не сохранился на телевизоре. Повторите установку.');
      }

      // Redundant TV-side shell timer survives a launcher process stop / AccessibilityService crash.
      final job = 'echo ' + r'$$' + ' > ' + pidFile + '; sleep ' + (minutes * 60).toString()
          + '; if [ "\\$(cat ' + pidFile + ' 2>/dev/null)" = ' + r'$$' + ' ]; then '
          + 'am broadcast -n ' + launcherPkg + '/.SleepTimerControlReceiver -a '
          + launcherPkg + '.EXPIRE_SLEEP_TIMER >/dev/null 2>&1; sleep 1; input keyevent 223; rm -f ' + pidFile + '; fi';
      await adb.shell('if command -v setsid >/dev/null 2>&1; then setsid sh -c ' + _sq(job)
          + ' >/dev/null 2>&1 < /dev/null & else nohup sh -c ' + _sq(job)
          + ' >/dev/null 2>&1 < /dev/null & fi');
      // Keep AlarmManager as the primary wakeup. The shell job is a fallback for Xiaomi firmware
      // that force-stops the launcher package while the countdown is running.
    } finally {
      adb.close();
    }
  }

''',
 "Replace detached shell timer with TV AlarmManager timer")

once(manager,
'''static bool _isHomeKeyService(String s) => s == _homeKeyService || s == '$launcherPkg/.HomeKeyService';''',
'''static bool _isHomeKeyService(String s) {
    final value = s.trim();
    if (value == _homeKeyService || value == '$launcherPkg/.HomeKeyService') return true;
    final parts = value.split('/');
    if (parts.length != 2 || parts.first != launcherPkg) return false;
    final cls = parts.last;
    return cls == 'HomeKeyService' || cls == '.HomeKeyService'
        || cls == '$launcherPkg.HomeKeyService'
        || cls.endsWith('.HomeKeyService');
  }''',
"Normalize Android OEM accessibility component names")

once(manager,
'''      final enabled = await adb.shell('settings get secure enabled_accessibility_services');
      if (!enabled.split(':').any(_isHomeKeyService)) {
        throw AdbException('Включите службу «Кнопка Домой» в настройках специальных возможностей телевизора.');
      }''',
'''      final enabled = (await adb.shell('settings get secure enabled_accessibility_services')).trim();
      final listed = enabled.split(':').map((s) => s.trim()).any(_isHomeKeyService);
      // The StateProvider already confirmed sleepServiceRunning=1 above. A live, bound
      // AccessibilityService is authoritative; some Android TV OEMs serialize its component
      // differently in enabled_accessibility_services. Record the mismatch instead of blocking
      // the timer with a misleading "enable service" message.
      if (!listed) {
        AppLog.error('sleep timer service state',
            'HomeKeyService reports running, but enabled_accessibility_services did not match: ' + enabled);
      }''',
"Trust a live AccessibilityService instead of exact setting-string match")

once(manager,
'''      final out = await sh('logcat -d -s TV AssistantHome:I 2>/dev/null | grep -v "^-" | tail -12');''',
'''      final timerDiag = (await sh(
          'echo ADB endpoint ' + device.ipAddress + ':5555; '
          'echo accessibility_enabled; settings get secure accessibility_enabled; '
          'echo enabled_accessibility_services; settings get secure enabled_accessibility_services; '
          'echo launcher_sleep_state; content query --uri content://$launcherPkg.state/settings 2>/dev/null | grep -E "sleepServiceRunning|sleepFilterCapable|sleepPinSet|sleepLocked|sleepTimerAt"; '
          'echo accessibility_bound; dumpsys accessibility 2>/dev/null | grep -iE "bound services|$launcherPkg|HomeKeyService|crashed" | head -8; '
          'echo activity_service; dumpsys activity services $launcherPkg/.HomeKeyService 2>/dev/null | grep -iE "ServiceRecord|app=ProcessRecord|isBinderAlive|startRequested" | head -8; '
          'echo package_components; dumpsys package $launcherPkg 2>/dev/null | grep -iE "HomeKeyService|SleepTimerReceiver|SleepTimerControlReceiver|stopped=" | head -14; '
          'echo alarm_entries; dumpsys alarm 2>/dev/null | grep -i "$launcherPkg" | tail -6; '
          'echo fallback_pid; cat /data/local/tmp/tvassistant_sleep_timer.pid 2>/dev/null; '
          'echo tv_epoch; date +%s',
          15)).trim();
      final out = await sh('logcat -d -s TV AssistantHome:I 2>/dev/null | grep -v "^-" | tail -12');''',
"Add direct TV-side sleep timer diagnostic commands")

once(manager,
'''      return '--- launcher: no answer from the TV ($m) ---\\n';''',
'''      return '--- launcher: no answer from TV at ' + device.ipAddress + ':5555 (' + m + ') ---\\\\n';''',
"Include ADB endpoint in connection failures")

once(manager,
'''          .toList();
      // a firmware that switches the service straight back off (T95 / be311 box): did it crash,''',
'''          .toList();
      lines.add('--- sleep timer diagnostics ---');
      if (timerDiag.isEmpty) {
          lines.add('no diagnostic output');
      } else {
          lines.addAll(timerDiag.split('\\n').map((line) => 'timer: $line'));
      }
      // a firmware that switches the service straight back off (T95 / be311 box): did it crash,''',
"Append the raw sleep timer diagnostic commands to the existing report lines")

once(screen,
'''class _RemoteScreenState extends ConsumerState<RemoteScreen> {''',
'''class _RemoteScreenState extends ConsumerState<RemoteScreen> with WidgetsBindingObserver {''',
"Observe app resume to restore the countdown")
once(screen,
'''  Timer? _sleepPoll;
  String? _busy;''',
'''  Timer? _sleepPoll;
  Timer? _sleepTicker;
  String? _sleepTv;
  bool _sleepFetchBusy = false;
  String? _busy;''',
"Add restored timer state")
once(screen,
'''    super.initState();
    final remote = ref.read(remoteProvider.notifier);
    _notices = remote.notices.listen(_snack);
    _commandReplies = remote.commandReplies.listen(_showCommandReply);''',
'''    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _sleepTicker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (!mounted || _sleepAt == null) return;
      if (!DateTime.now().isBefore(_sleepAt!)) {
        final tv = ref.read(currentTvProvider);
        if (tv != null) _refreshSleepTimer(tv);
      } else {
        setState(() {});
      }
    });
    final remote = ref.read(remoteProvider.notifier);
    _notices = remote.notices.listen(_snack);
    _commandReplies = remote.commandReplies.listen(_showCommandReply);''',
"Start live countdown ticker")
once(screen,
'''  @override
  void dispose() {
    RemoteLayout.current.removeListener(_onLayout);
    _sleepPoll?.cancel();
    _closeMouse();''',
'''  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      final tv = ref.read(currentTvProvider);
      if (tv != null) _refreshSleepTimer(tv);
    }
  }

  Future<void> _refreshSleepTimer(TvDevice tv) async {
    if (_sleepFetchBusy) return;
    _sleepFetchBusy = true;
    try {
      final at = await ref.read(adbServiceProvider).sleepTimerAt(tv);
      if (!mounted || ref.read(currentTvProvider)?.id != tv.id) return;
      setState(() {
        _sleepTv = tv.id;
        _sleepAt = at == null ? null : DateTime.fromMillisecondsSinceEpoch(at);
        _sleepMin = at == null ? 0 : ((_sleepAt!.difference(DateTime.now()).inSeconds + 59) ~/ 60).clamp(0, 60).toInt();
      });
    } catch (e) {
      AppLog.error('sleep timer status', e);
    } finally {
      _sleepFetchBusy = false;
    }
  }

  String _sleepRemaining() {
    final at = _sleepAt;
    if (at == null) return '';
    final seconds = at.difference(DateTime.now()).inSeconds.clamp(0, 359999);
    final h = seconds ~/ 3600;
    final m = (seconds % 3600) ~/ 60;
    final s = seconds % 60;
    String two(int value) => value.toString().padLeft(2, '0');
    return h > 0 ? two(h) + ':' + two(m) + ':' + two(s) : two(m) + ':' + two(s);
  }

  Widget _sleepCountdown() => Container(
        width: double.infinity,
        margin: const EdgeInsets.only(bottom: 12),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
        decoration: BoxDecoration(
          color: AppColors.bgCard,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.cardBd),
        ),
        child: Row(children: [
          Icon(Icons.bedtime_rounded, color: AppColors.accent, size: 19),
          const Gap(9),
          Expanded(child: Text(tr('До выключения: {0}', [_sleepRemaining()]),
              style: TextStyle(color: AppColors.fg, fontWeight: FontWeight.w600))),
          TextButton(onPressed: () {
            final tv = ref.read(currentTvProvider);
            if (tv != null) _sleep(tv);
          }, child: Text(tr('Изменить'))),
        ]),
      );

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _sleepTicker?.cancel();
    RemoteLayout.current.removeListener(_onLayout);
    _sleepPoll?.cancel();
    _closeMouse();''',
"Restore countdown on resume and render visible status")
once(screen,
'''    final tv = ref.watch(currentTvProvider);
    final rs = ref.watch(remoteProvider);''',
'''    final tv = ref.watch(currentTvProvider);
    if (tv != null && _sleepTv != tv.id && !_sleepFetchBusy) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _refreshSleepTimer(tv);
      });
    }
    final rs = ref.watch(remoteProvider);''',
"Load timer deadline when TV selection changes")
once(screen,
'''            child: Column(children: [
              // 1.3.305: the TV's card is a block too; hidden, it still comes back to say what is wrong''',
'''            child: Column(children: [
              if (_sleepAt != null) _sleepCountdown(),
              // 1.3.305: the TV's card is a block too; hidden, it still comes back to say what is wrong''',
"Show a persistent visible countdown")
once(screen,
'''            label: _sleepAt == null ? tr('Таймер сна') : tr('{0} мин', ['$_sleepMin']),''',
'''            label: _sleepAt == null ? tr('Таймер сна') : _sleepRemaining(),''',
"Show seconds on the timer button")
once(screen,
'''      await ref.read(adbServiceProvider).sleepTimer(tv, pick!, pin: pick == 0 ? null : pinValue);
      _showCommandReply(const RemoteCommandReply(true, true));
      setState(() {
        _sleepMin = pick!;
        _sleepAt = pick == 0 ? null : DateTime.now().add(Duration(minutes: pick!));
      });''',
'''      final adb = ref.read(adbServiceProvider);
      await adb.sleepTimer(tv, pick!, pin: pick == 0 ? null : pinValue);
      final at = await adb.sleepTimerAt(tv);
      _showCommandReply(const RemoteCommandReply(true, true));
      setState(() {
        _sleepTv = tv.id;
        _sleepMin = pick!;
        _sleepAt = pick == 0 ? null : (at == null
            ? DateTime.now().add(Duration(minutes: pick!))
            : DateTime.fromMillisecondsSinceEpoch(at));
      });
      _snack(pick == 0
          ? tr('Таймер сна отменён.')
          : tr('До выключения: {0}', [_sleepRemaining()]));''',
"Use TV-saved deadline after scheduling")

add_strings([
    ("До выключения: {0}", "Time until TV turns off: {0}"),
    ("Изменить", "Change"),
])

once(manifest, 'android:versionCode="294"', 'android:versionCode="297"', "TV launcher versionCode")
once(manifest, 'android:versionName="2.94"', 'android:versionName="2.97"', "TV launcher versionName")
once(manager, "  static const bundledLauncherVersion = 294;\n",
     "  static const bundledLauncherVersion = 297;\n", "Phone bundled launcher version")

checks = {
    "TV AlarmManager receiver": receiver.is_file() and "setExactAndAllowWhileIdle" in receiver.read_text(encoding="utf-8"),
    "TV alarm receiver manifest": '.SleepTimerReceiver' in manifest.read_text(encoding="utf-8"),
    "internal AlarmManager receiver is not exported": 'android:name=".SleepTimerReceiver"\n            android:exported="false"' in manifest.read_text(encoding="utf-8"),
    "control receiver source is generated": control.is_file() and "SET_SLEEP_TIMER" in control.read_text(encoding="utf-8"),
    "ADB control receiver requires DUMP": 'android:name=".SleepTimerControlReceiver"\n            android:exported="true"\n            android:permission="android.permission.DUMP"' in manifest.read_text(encoding="utf-8"),
    "ADB timer commands use the protected control receiver": "/.SleepTimerControlReceiver -a " in manager.read_text(encoding="utf-8")
        and "/.SleepTimerReceiver -a " not in manager.read_text(encoding="utf-8"),
    "TV-side screen-off action": "GLOBAL_ACTION_LOCK_SCREEN" in service.read_text(encoding="utf-8"),
    "restored alarm after reboot": "SleepTimerReceiver.restore(app)" in boot.read_text(encoding="utf-8"),
    "TV deadline exposed": "sleepTimerAt" in state.read_text(encoding="utf-8"),
    "TV-owned timer replaced detached shell timer": "Future<void> sleepTimer(TvDevice device, int minutes, {String? pin})" in manager.read_text(encoding="utf-8")
        and ".SET_SLEEP_TIMER" in manager.read_text(encoding="utf-8"),
    "TV deadline query": "Future<int?> sleepTimerAt" in manager.read_text(encoding="utf-8"),
    "OEM accessibility component normalization": "final value = s.trim();" in manager.read_text(encoding="utf-8"),
    "timer checks live service, not only raw setting": "HomeKeyService reports running" in manager.read_text(encoding="utf-8"),
    "deep sleep timer diagnostics": "sleepFilterCapable" in manager.read_text(encoding="utf-8")
        and "dumpsys alarm" in manager.read_text(encoding="utf-8"),
    "automatic launcher update": "_installOne(adb, apk" in manager.read_text(encoding="utf-8"),
    "countdown ticker": "_sleepTicker = Timer.periodic" in screen.read_text(encoding="utf-8"),
    "refresh on resume": "didChangeAppLifecycleState" in screen.read_text(encoding="utf-8"),
    "visible countdown": "_sleepCountdown()" in screen.read_text(encoding="utf-8"),
    "timer deadline restored from TV": "sleepTimerAt(tv)" in screen.read_text(encoding="utf-8"),
    "launcher version 2.97": 'android:versionCode="297"' in manifest.read_text(encoding="utf-8")
        and "bundledLauncherVersion = 297" in manager.read_text(encoding="utf-8"),
}
failed = [name for name, ok in checks.items() if not ok]
if failed:
    raise SystemExit("TV sleep timer patch failed checks: " + ", ".join(failed))
print("TV sleep timer fixed: private AlarmManager receiver, protected ADB control receiver, automatic launcher 2.97 update, restored countdown and screen-off.")
