#!/usr/bin/env python3
from __future__ import annotations
import json, subprocess, sys
from pathlib import Path
ROOT = Path(sys.argv[1]).resolve()

def once(path, old, new, label):
    s = path.read_text(encoding="utf-8")
    if new in s and old not in s: return
    if s.count(old) != 1: raise SystemExit(f"{label}: expected one anchor in {path}, got {s.count(old)}")
    path.write_text(s.replace(old, new, 1), encoding="utf-8")

def region(path, start, end, new, label):
    s = path.read_text(encoding="utf-8")
    if new.strip() in s: return
    if s.count(start) != 1 or s.count(end) != 1: raise SystemExit(f"{label}: source anchors changed in {path}")
    a = s.index(start); b = s.index(end, a + len(start))
    if b <= a: raise SystemExit(f"{label}: invalid source range")
    path.write_text(s[:a] + new.rstrip() + "\n\n" + s[b:], encoding="utf-8")

def add_strings(items):
    kp = ROOT / "tools/l10n/keys.json"
    keys = json.loads(kp.read_text(encoding="utf-8"))
    langs = json.loads((ROOT / "tools/l10n/langs.json").read_text(encoding="utf-8"))
    for source, english in items:
        if source in keys: continue
        expected = len(keys)
        for lang in langs:
            p = ROOT / f"tools/l10n/tr_{lang}.json"
            values = json.loads(p.read_text(encoding="utf-8"))
            if len(values) != expected: raise SystemExit(f"{p.name}: expected {expected} rows, got {len(values)}")
            values.append(english if lang == "en" else "")
            p.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        keys.append(source)
    kp.write_text(json.dumps(keys, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "tools/l10n/gen.py")], cwd=ROOT, check=True)

# TV launcher returns a request-id-correlated response after its action completes.
launcher = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher"
java = launcher / "LanRemote.java"
once(java, "import java.util.Map;\n",
     "import java.util.Map;\nimport java.util.concurrent.CountDownLatch;\nimport java.util.concurrent.TimeUnit;\n",
     "TV acknowledgement imports")

# Xiaomi MiTV-MOOQ0 Android TV 10: the stock SystemUI power dialog can be unavailable.
# Open the exported Android TV Settings About page, which exposes Restart / Power off, instead.
home_service = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher/HomeKeyService.java"
once(home_service,
"""    static volatile HomeKeyService running;
""",
"""    static volatile HomeKeyService running;

    /** Opens the Xiaomi power-off screen when its Android TV power dialog is unavailable. */
    static boolean openPowerMenu(Context context) {
        boolean xiaomiMooq = "Xiaomi".equalsIgnoreCase(android.os.Build.MANUFACTURER)
                && "MiTV-MOOQ0".equalsIgnoreCase(android.os.Build.MODEL);
        if (xiaomiMooq) {
            try {
                Intent about = new Intent()
                        .setClassName("com.android.tv.settings", "com.android.tv.settings.about.AboutActivity")
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(about);
                log("power: opened Android TV Settings About page on Xiaomi MiTV-MOOQ0");
                return true;
            } catch (Throwable t) {
                log("power: About page unavailable on Xiaomi MiTV-MOOQ0, falling back to system power dialog: " + t);
            }
        }
        HomeKeyService service = running;
        if (service == null) return false;
        try {
            boolean ok = service.performGlobalAction(AccessibilityService.GLOBAL_ACTION_POWER_DIALOG);
            log("power: global power dialog " + (ok ? "requested" : "not available"));
            return ok;
        } catch (Throwable t) {
            log("power: global power dialog failed: " + t);
            return false;
        }
    }
""", "Add Xiaomi MiTV-MOOQ0 power menu fallback")

home_activity = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher/HomeActivity.java"
once(home_activity,
"""        HomeKeyService s = HomeKeyService.running;
        boolean ok = false;
        try {
            if (s != null) ok = s.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_POWER_DIALOG);
        } catch (Throwable t) {
            HomeKeyService.log("power: " + t);
        }
""",
"""        boolean ok = false;
        try {
            ok = HomeKeyService.openPowerMenu(this);
        } catch (Throwable t) {
            HomeKeyService.log("power: " + t);
        }
""", "Use shared Xiaomi-compatible power menu from TV home")

once(java,
"""        if (s == null) return false;
        switch (k) {
            case "back": return global(s, AccessibilityService.GLOBAL_ACTION_BACK);
""",
"""        if (s == null && !k.equals("power")) return false;
        switch (k) {
            case "back": return global(s, AccessibilityService.GLOBAL_ACTION_BACK);
""", "Allow Xiaomi power action when accessibility service is not bound")

once(java,
"""            case "power": return global(s, AccessibilityService.GLOBAL_ACTION_POWER_DIALOG);
""",
"""            case "power": return onMain(() -> HomeKeyService.openPowerMenu(ctx));
""", "Route mobile Wi-Fi power command through Xiaomi-compatible power menu")

command_impl = """        private void command(String c) throws IOException {
            if (c.startsWith("q ")) {
                int split = c.indexOf(' ', 2);
                if (split < 0) { out.line("ack 0 no"); return; }
                String requestId = c.substring(2, split);
                if (!requestId.matches("[0-9]{1,10}")) { out.line("ack 0 no"); return; }
                boolean ok = execute(c.substring(split + 1));
                out.line("ack " + requestId + (ok ? " ok" : " no"));
                return;
            }
            execute(c);
        }

        private boolean execute(String c) throws IOException {
            if (c.isEmpty()) return false;
            int sp = c.indexOf(' ');
            String op = sp < 0 ? c : c.substring(0, sp), arg = sp < 0 ? "" : c.substring(sp + 1);
            switch (op) {
                case "p": out.line("pong"); return true;
                case "?": state(); return true;
                case "k": {
                    boolean ok = press(arg);
                    if (!ok) out.line("no k " + arg);
                    else if (arg.startsWith("vol") || arg.equals("mute")) state();
                    return ok;
                }
                case "t": {
                    boolean ok = text(LanProto.dec(arg), false);
                    out.line(ok ? "t ok" : "no t");
                    return ok;
                }
                case "tx": {
                    boolean ok = text(LanProto.dec(arg), true);
                    out.line(ok ? "t ok" : "no t");
                    return ok;
                }
                case "a": {
                    boolean ok = app(arg);
                    out.line(ok ? "a ok" : "no a " + arg);
                    return ok;
                }
                case "u": {
                    boolean ok = link(LanProto.dec(arg));
                    out.line(ok ? "u ok" : "no u");
                    return ok;
                }
                case "v": {
                    boolean ok = volume(arg);
                    if (ok) state(); else out.line("no v");
                    return ok;
                }
                case "m": case "c": case "l": case "s": case "e": {
                    Mouse m = mouse();
                    if (m == null) out.line("no mouse"); else m.feed(c, out);
                    return m != null;
                }
                default: out.line("no " + op); return false;
            }
        }

"""
region(java, "        private void command(String c) throws IOException {\n",
       "        private void state() throws IOException {\n",
       command_impl, "TV request dispatch and acknowledgement")

once(java,
"""            case "home":
                return onMain(() -> {
                    Intent i = new Intent(ctx, HomeActivity.class)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
                    ctx.startActivity(i);
                });
            case "settings":
                return onMain(() -> ctx.startActivity(new Intent(android.provider.Settings.ACTION_SETTINGS)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)));
""",
"""            case "home":
                return onMain(() -> {
                    Intent i = new Intent(ctx, HomeActivity.class)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
                    ctx.startActivity(i);
                    return true;
                });
            case "settings":
                return onMain(() -> {
                    ctx.startActivity(new Intent(android.provider.Settings.ACTION_SETTINGS)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                    return true;
                });
""", "TV home/settings action result")

once(java,
"""    private boolean onMain(Runnable r) {
        main.post(() -> {
            try { r.run(); } catch (Throwable t) { HomeKeyService.log("lan: " + t); }
        });
        return true;
    }
""",
"""    private boolean onMain(java.util.concurrent.Callable<Boolean> action) {
        final boolean[] result = {false};
        final CountDownLatch latch = new CountDownLatch(1);
        boolean posted = main.post(() -> {
            try { result[0] = action.call(); }
            catch (Throwable t) { HomeKeyService.log("lan: " + t); }
            finally { latch.countDown(); }
        });
        if (!posted) return false;
        try { return latch.await(2, TimeUnit.SECONDS) && result[0]; }
        catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        }
    }
""", "TV main thread synchronous result")

once(java,
"""        return onMain(() -> {
            AccessibilityNodeInfo root = s.getRootInActiveWindow();
            if (root == null) return;
            AccessibilityNodeInfo f = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if (dir == 0) {
                AccessibilityNodeInfo n = f;
                while (n != null && !n.isClickable()) n = n.getParent();
                if (n != null) n.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                return;
            }
            AccessibilityNodeInfo next = f != null ? f.focusSearch(dir) : firstFocusable(root, 0);
            if (next != null) next.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
        });
""",
"""        return onMain(() -> {
            AccessibilityNodeInfo root = s.getRootInActiveWindow();
            if (root == null) return false;
            AccessibilityNodeInfo f = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if (dir == 0) {
                AccessibilityNodeInfo n = f;
                while (n != null && !n.isClickable()) n = n.getParent();
                return n != null && n.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            }
            AccessibilityNodeInfo next = f != null ? f.focusSearch(dir) : firstFocusable(root, 0);
            return next != null && next.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
        });
""", "TV D-pad action result")

once(java,
"""    private void volume(String a) {
        try {
            AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
            int max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
            int v = Math.max(0, Math.min(max, Integer.parseInt(a.trim())));
            am.setStreamVolume(AudioManager.STREAM_MUSIC, v, AudioManager.FLAG_SHOW_UI);
        } catch (Throwable t) {
            HomeKeyService.log("lan: volume " + t);
        }
    }
""",
"""    private boolean volume(String a) {
        try {
            AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
            int max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
            int v = Math.max(0, Math.min(max, Integer.parseInt(a.trim())));
            am.setStreamVolume(AudioManager.STREAM_MUSIC, v, AudioManager.FLAG_SHOW_UI);
            return true;
        } catch (Throwable t) {
            HomeKeyService.log("lan: volume " + t);
            return false;
        }
    }
""", "TV volume result")

once(java, "        return onMain(() -> ctx.startActivity(go));\n",
"""        return onMain(() -> {
            ctx.startActivity(go);
            return true;
        });
""", "TV app launch result")
once(java,
"        return onMain(() -> ctx.startActivity(new Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)));\n",
"""        return onMain(() -> {
            ctx.startActivity(new Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            return true;
        });
""", "TV URL launch result")

# Phone LAN client: match ack by id; detect old launchers and fall back without duplicate actions.
lan = ROOT / "lib/services/lan_remote.dart"
once(lan, "  Timer? _ping;\n",
"""  Timer? _ping;
  int _requestId = 0;
  bool? _requestProtocolSupported;
  final Map<int, Completer<bool?>> _requests = {};
  bool get requestProtocolSupported => _requestProtocolSupported != false;
""", "LAN request tracking state")
once(lan,
"""  void _handle(String l) {
    if (l.startsWith('st ')) {
""",
"""  void _handle(String l) {
    if (l.startsWith('ack ')) {
      final p = l.split(' ');
      if (p.length >= 3) {
        final id = int.tryParse(p[1]);
        final pending = id == null ? null : _requests[id];
        if (pending != null && !pending.isCompleted) {
          _requestProtocolSupported = true;
          pending.complete(p[2] == 'ok');
        }
      }
      return;
    }
    if (l == 'no q') {
      _requestProtocolSupported = false;
      if (_requests.isNotEmpty) {
        final pending = _requests.values.first;
        if (!pending.isCompleted) pending.complete(null);
      }
      return;
    }
    if (l.startsWith('st ')) {
""", "LAN ack parsing")
once(lan,
"""  /// Keys: home back up down left right ok recents notifications power settings playpause play
""",
"""  Future<bool?> request(String command, {Duration timeout = const Duration(seconds: 3)}) async {
    if (_requestProtocolSupported == false) return null;
    final id = ++_requestId;
    final completer = Completer<bool?>();
    _requests[id] = completer;
    try {
      send('q $id $command');
      return await completer.future.timeout(timeout, onTimeout: () => null);
    } finally {
      _requests.remove(id);
    }
  }

  /// Keys: home back up down left right ok recents notifications power settings playpause play
""", "LAN request method")
once(lan,
"""  void close() {
    _closed = true;
    _ping?.cancel();
""",
"""  void close() {
    _closed = true;
    _ping?.cancel();
    for (final pending in _requests.values) {
      if (!pending.isCompleted) pending.complete(false);
    }
    _requests.clear();
""", "LAN pending request cleanup")

# Common no-ADB facade. Google TV Remote has no response per individual key; report unknown honestly.
noadb = ROOT / "lib/services/no_adb.dart"
once(noadb,
"""  void key(int code) {
    if (atv != null) {
""",
"""  Future<bool?> keyWithReply(int code) async {
    if (atv != null) {
      atv!.key(code);
      return null;
    }
    final name = lanKeyNames[code];
    if (name == null) {
      onRefused?.call('k $code');
      return false;
    }
    final result = await lan!.request('k $name');
    if (result == null && !lan!.requestProtocolSupported) {
      lan!.key(name);
      return null;
    }
    return result;
  }

  Future<bool?> textWithReply(String value) async {
    if (atv != null) {
      atv!.text(value);
      return null;
    }
    final result = await lan!.request('t ' + Uri.encodeComponent(value));
    if (result == null && !lan!.requestProtocolSupported) {
      lan!.text(value);
      return null;
    }
    return result;
  }

  Future<bool?> mouseWithReply(String line) async {
    if (atv != null) return null;
    final result = await lan!.request(line);
    if (result == null && !lan!.requestProtocolSupported) {
      lan!.mouse(line);
      return null;
    }
    return result;
  }

  Future<bool?> longKeyWithReply(int code) async {
    if (atv != null) {
      longKey(code);
      return null;
    }
    return keyWithReply(code);
  }

  void key(int code) {
    if (atv != null) {
""", "No-ADB acknowledged command wrappers")

# Main remote controller: one stream carries both confirmations and explicit rejection.
remote = ROOT / "lib/state/remote.dart"
once(remote, "enum PowerResult { sent, wol, unreachable, needsPair }\n\nclass RemoteState {\n",
"""enum PowerResult { sent, wol, unreachable, needsPair }

class RemoteCommandReply {
  final bool acknowledged;
  final bool success;
  const RemoteCommandReply(this.acknowledged, this.success);
}

class RemoteState {
""", "Remote result type")
once(remote,
"""  static const power = 26, input = 178, recents = 187, settings = 176;
""",
"""  static const power = 26, tvPower = 177, input = 178, recents = 187, settings = 176;
""", "TV_POWER key code")
once(remote,
"""  final _notices = StreamController<String>.broadcast();

  /// Things to tell the owner while the remote works without ADB (a key the TV can't do so).
""",
"""  final _notices = StreamController<String>.broadcast();
  final _commandReplies = StreamController<RemoteCommandReply>.broadcast();
  Stream<RemoteCommandReply> get commandReplies => _commandReplies.stream;
  void reportCommandReply(bool? result) => _emitCommandReply(result);

  void _emitCommandReply(bool? result) {
    if (!_commandReplies.isClosed) {
      _commandReplies.add(RemoteCommandReply(result != null, result ?? false));
    }
  }

  Future<void> _sendAltKey(AltLink link, int code) async {
    try { _emitCommandReply(await link.keyWithReply(code)); }
    catch (e) {
      AppLog.error('remote command', 'LAN key $code: $e');
      _emitCommandReply(false);
    }
  }

  Future<void> _sendAltLongKey(AltLink link, int code) async {
    try { _emitCommandReply(await link.longKeyWithReply(code)); }
    catch (e) {
      AppLog.error('remote command', 'LAN long key $code: $e');
      _emitCommandReply(false);
    }
  }

  /// Things to tell the owner while the remote works without ADB (a key the TV can't do so).
""", "Remote result stream")

region(remote,
"  /// Fire-and-forget key press.\n  void key(String ip, int code) {\n",
"  /// Power: the key over ADB; when the TV no longer answers (deep standby), a Wake-on-LAN\n",
"""  void key(String ip, int code) {
    final alt = _altFor(ip);
    if (alt != null) {
      unawaited(_sendAltKey(alt, code));
      return;
    }
    if (code == Keys.home) {
      unawaited(_enqueue(ip, () => 'if settings get secure enabled_accessibility_services 2>/dev/null | grep -q com.tvcleanzer.launcher; '
          'then am start -n com.tvcleanzer.launcher/.HomeActivity >/dev/null 2>&1 || input keyevent 3; '
          'else input keyevent 3; fi').then((_) {
        _emitCommandReply(true);
      }).catchError((_) async {
        if (await _fallback(ip)) {
          final a = _altFor(ip);
          if (a != null) { await _sendAltKey(a, code); return; }
        }
        _emitCommandReply(false);
      }));
      return;
    }
    if (_keys.length >= 20) {
      _emitCommandReply(false);
      return;
    }
    _keys.add(code);
    if (_keysQueued) return;
    _keysQueued = true;
    var sent = const <int>[];
    unawaited(_enqueue(ip, () {
      _keysQueued = false;
      final batch = List<int>.of(_keys);
      _keys.clear();
      sent = batch;
      return batch.isEmpty ? null : 'keyevent ' + batch.join(' ');
    }, input: true).then((_) {
      if (sent.isNotEmpty) _emitCommandReply(true);
    }).catchError((_) async {
      if (await _fallback(ip)) {
        final a = _altFor(ip);
        if (a != null && sent.isNotEmpty) {
          for (final codeSent in sent) { await _sendAltKey(a, codeSent); }
          return;
        }
      }
      _emitCommandReply(false);
    }));
  }

""", "ADB and LAN key response reporting")

region(remote,
"  Future<PowerResult> power(String ip) async {\n",
"  /// The TV's screen brightness 0–255",
"""  Future<PowerResult> power(String ip, {bool tvPower = false}) async {
    final powerKey = tvPower ? Keys.tvPower : Keys.power;
    final a = _altFor(ip);
    if (a != null) {
      // The launcher's AccessibilityService can show a power dialog but cannot inject
      // KEYCODE_TV_POWER. Pair Google's Android TV Remote protocol for HDMI-CEC control.
      if (tvPower && a.kind == AltKind.lan) return PowerResult.needsPair;
      await _sendAltKey(a, powerKey);
      return PowerResult.sent;
    }
    try {
      await _enqueue(ip, () => tvPower ? 'input keyevent 177' : powerCmd);
      _emitCommandReply(true);
      return PowerResult.sent;
    } catch (_) {
      if (await _fallback(ip)) {
        final alt = _altFor(ip);
        if (alt != null) {
          if (tvPower && alt.kind == AltKind.lan) return PowerResult.needsPair;
          await _sendAltKey(alt, powerKey);
          return PowerResult.sent;
        }
      }
      if (tvPower && state.status == RemoteStatus.needsPair) return PowerResult.needsPair;
      final woke = await WakeOnLan.wake(ip);
      _emitCommandReply(woke ? null : false);
      return woke ? PowerResult.wol : PowerResult.unreachable;
    }
  }

""", "Power response reporting")

region(remote,
"  Future<void> recents(String ip) async {\n",
"  /// A raw ",
"""  Future<void> recents(String ip) async {
    final a = _altFor(ip);
    if (a != null) {
      await _sendAltKey(a, Keys.recents);
      return;
    }
    var opened = false;
    try {
      await _enqueue(ip, () => 'appops set com.tvcleanzer.launcher GET_USAGE_STATS allow >/dev/null 2>&1; '
          'am start -n com.tvcleanzer.launcher/.RecentsActivity 2>&1',
          onOut: (out) => opened = !out.contains('Error') && !out.contains('does not exist'));
      if (opened) _emitCommandReply(true);
      else key(ip, Keys.recents);
    } catch (_) {
      if (await _fallback(ip)) {
        final alt = _altFor(ip);
        if (alt != null) { await _sendAltKey(alt, Keys.recents); return; }
      }
      _emitCommandReply(false);
    }
  }

""", "Recent apps TV acknowledgement")

region(remote,
"  /// A raw ",
"  /// Types text into the focused field on the TV.",
"""  void input(String ip, String args) {
    final notify = !args.startsWith('m ') && !args.startsWith('s ') && args != 'e';
    unawaited(_enqueue(ip, () => args, input: true).then((_) {
      if (notify) _emitCommandReply(true);
    }).catchError((_) {
      if (notify) _emitCommandReply(false);
    }));
  }

  void longKey(String ip, int code) {
    final a = _altFor(ip);
    if (a != null) {
      unawaited(_sendAltLongKey(a, code));
      return;
    }
    unawaited(_enqueue(ip, () => 'keyevent --longpress $code', input: true).then((_) {
      _emitCommandReply(true);
    }).catchError((_) async {
      if (await _fallback(ip)) {
        final alt = _altFor(ip);
        if (alt != null) { await _sendAltLongKey(alt, code); return; }
      }
      _emitCommandReply(false);
    }));
  }

""", "Pointer and long-press acknowledgement")

region(remote,
"  Future<void> text(String ip, String value) async {\n",
"  Future<void> _textAdb(String ip, String value) async {\n",
"""  Future<void> text(String ip, String value) async {
    final a = _altFor(ip);
    if (a != null) {
      try { _emitCommandReply(await a.textWithReply(value)); }
      catch (e) {
        AppLog.error('remote command', 'LAN text: $e');
        _emitCommandReply(false);
      }
      return;
    }
    try {
      await _textAdb(ip, value);
      _emitCommandReply(true);
    } on NeedsLauncher {
      _emitCommandReply(false);
      rethrow;
    } catch (_) {
      if (await _fallback(ip)) {
        final alt = _altFor(ip);
        if (alt != null) {
          try { _emitCommandReply(await alt.textWithReply(value)); return; }
          catch (_) {}
        }
      }
      _emitCommandReply(false);
      rethrow;
    }
  }

""", "Text command acknowledgement")

once(remote,
"""          final out = await _client!.shell('cmd input $cmd 2>&1', timeout: const Duration(seconds: 8));
          final ok = !RegExp(r'unknown|error|exception|not found|can.t find|usage|no shell command', caseSensitive: false)
              .hasMatch(out);
          _cmdInput = ok;
          if (ok) return out;
        }
        return await _client!.shell('input $cmd', timeout: const Duration(seconds: 10));
""",
"""          final out = await _client!.shell(
              'cmd input $cmd 2>&1; echo __TV_REMOTE_ACK__:\\$?',
              timeout: const Duration(seconds: 8));
          final ok = _inputExitCode(out) == 0 &&
              !RegExp(r'unknown|error|exception|not found|can.t find|usage|no shell command', caseSensitive: false)
                  .hasMatch(out);
          _cmdInput = ok;
          if (ok) return out;
        }
        final out = await _client!.shell(
            'input $cmd 2>&1; echo __TV_REMOTE_ACK__:\\$?',
            timeout: const Duration(seconds: 10));
        if (_inputExitCode(out) != 0) {
          throw AdbException('The TV did not execute the input command: $cmd');
        }
        return out;
""", "ADB input completion marker")

once(remote,
"  /// Forget the connection (e.g. another TV was selected).\n",
"""  int? _inputExitCode(String output) {
    final match = RegExp(r'__TV_REMOTE_ACK__:(-?\\d+)').firstMatch(output);
    return match == null ? null : int.tryParse(match.group(1)!);
  }

  /// Forget the connection (e.g. another TV was selected).
""", "ADB input exit status parser")

once(remote,
"""  Future<void> setBrightness(String ip, int value) async {
    _brightWant[ip] = value;
    if (!_brightBusy.add(ip)) return;
    try {
      while (_brightWant.containsKey(ip)) {
        await _sendBrightness(ip, _brightWant.remove(ip)!);
      }
    } finally {
      _brightBusy.remove(ip);
    }
  }
""",
"""  Future<void> setBrightness(String ip, int value) async {
    _brightWant[ip] = value;
    if (!_brightBusy.add(ip)) return;
    try {
      while (_brightWant.containsKey(ip)) {
        await _sendBrightness(ip, _brightWant.remove(ip)!);
      }
      _emitCommandReply(true);
    } catch (_) {
      _emitCommandReply(false);
      rethrow;
    } finally {
      _brightBusy.remove(ip);
    }
  }
""", "Brightness command acknowledgement")

once(remote,
"""  void close() {
    _drop();
    _dropAlt();
    _notices.close();
  }
""",
"""  void close() {
    _drop();
    _dropAlt();
    _notices.close();
    _commandReplies.close();
  }
""", "Close response stream")

# Bump the embedded TV launcher so phones install the acknowledgement-capable receiver.
manifest = ROOT / "launcher/AndroidManifest.xml"
once(manifest, 'android:versionCode="291"', 'android:versionCode="293"', "TV launcher versionCode")
once(manifest, 'android:versionName="2.91"', 'android:versionName="2.93"', "TV launcher versionName")
manager = ROOT / "lib/services/adb_package_manager.dart"
once(manager, "  static const bundledLauncherVersion = 291;\n",
     "  static const bundledLauncherVersion = 293;\n", "Phone bundled launcher version")

# Demo TV provides the same explicit shell completion marker as a real Android TV.
demo = ROOT / "lib/services/demo_tv.dart"
once(demo,
"""    if (c.startsWith('cmd input ') || c.startsWith('input ')) DemoTv.inputLog.add(c);

    String meminfo() =>
""",
"""    if (c.startsWith('cmd input ') || c.startsWith('input ')) DemoTv.inputLog.add(c);
    if ((c.startsWith('cmd input ') || c.startsWith('input ')) && c.contains('__TV_REMOTE_ACK__:')) {
      return '__TV_REMOTE_ACK__:0\\\\n';
    }

    String meminfo() =>
""", "Demo TV ADB acknowledgement response")

# Mobile UI gets a short floating message; the previous message is replaced.
screen = ROOT / "lib/screens/remote_screen.dart"
once(screen,
"""  /// Power: over ADB, or Wake-on-LAN when the TV sleeps too deep to answer.
  Future<void> _power(TvDevice tv) async {
    final r = await ref.read(remoteProvider.notifier).power(tv.id);
    switch (r) {
      case PowerResult.sent:
        break;
      case PowerResult.wol:
        _snack(tr('Телевизор не отвечал: отправили ему сигнал включения по сети. Если не включился, в настройках ТВ включите «Включение по сети» (Wake on LAN).'));
      case PowerResult.unreachable:
        _snack(tr('Телевизор не отвечает. Включите его обычным пультом один раз: после этого телефон научится его будить.'));
    }
  }""",
"""  /// Xiaomi MiTV-AYFR0 is an HDMI source (TV Stick): use KEYCODE_TV_POWER / HDMI-CEC.
  Future<void> _power(TvDevice tv) async {
    final remote = ref.read(remoteProvider.notifier);
    final xiaomiStick = tv.brand.toLowerCase() == 'xiaomi' &&
        tv.model.toUpperCase() == 'MITV-AYFR0';
    var r = await remote.power(tv.id, tvPower: xiaomiStick);
    if (r == PowerResult.needsPair && xiaomiStick) {
      setState(() => _pairing = true);
      final error = await remote.pair(
        tv.id,
        AltKind.atv,
        (left) => _askCode(AltKind.atv, left),
      );
      if (!mounted) return;
      setState(() => _pairing = false);
      if (error != null) {
        _snack(error);
        return;
      }
      r = await remote.power(tv.id, tvPower: true);
    }
    switch (r) {
      case PowerResult.sent:
        break;
      case PowerResult.wol:
        _snack(tr('Телевизор не отвечал: отправили ему сигнал включения по сети. Если не включился, в настройках ТВ включите «Включение по сети» (Wake on LAN).'));
      case PowerResult.unreachable:
        _snack(tr('Телевизор не отвечает. Включите его обычным пультом один раз: после этого телефон научится его будить.'));
      case PowerResult.needsPair:
        _snack(tr('Для управления питанием подключитесь через Google Android TV Remote.'));
    }
  }""", "Xiaomi TV Stick HDMI-CEC power command")
once(screen, "  StreamSubscription<String>? _notices;\n  bool _pairing = false;\n",
     "  StreamSubscription<String>? _notices;\n  StreamSubscription<RemoteCommandReply>? _commandReplies;\n  bool _pairing = false;\n",
     "Mobile remote response subscription field")
once(screen,
"""    _notices = ref.read(remoteProvider.notifier).notices.listen(_snack);
    RemoteLayout.current.addListener(_onLayout);
""",
"""    final remote = ref.read(remoteProvider.notifier);
    _notices = remote.notices.listen(_snack);
    _commandReplies = remote.commandReplies.listen(_showCommandReply);
    RemoteLayout.current.addListener(_onLayout);
""", "Listen to TV-originated responses")
once(screen,
"""    _notices?.cancel();
    _mirrorEnded?.cancel();
""",
"""    _notices?.cancel();
    _commandReplies?.cancel();
    _mirrorEnded?.cancel();
""", "Cancel response listener")
once(screen,
"  /// The launcher's favourites, for quick launch (only with our launcher on the TV).\n",
"""  void _showCommandReply(RemoteCommandReply reply) {
    if (!mounted) return;
    final messenger = ScaffoldMessenger.maybeOf(context);
    if (messenger == null) return;
    final message = !reply.acknowledged
        ? tr('Команда отправлена — подтверждение ТВ недоступно')
        : reply.success
            ? tr('Телевизор подтвердил выполнение')
            : tr('Телевизор отклонил команду');
    messenger
      ..removeCurrentSnackBar()
      ..showSnackBar(SnackBar(
        content: Row(mainAxisSize: MainAxisSize.min, children: [
          Icon(
            !reply.acknowledged
                ? Icons.send_rounded
                : reply.success
                    ? Icons.check_circle_rounded
                    : Icons.error_outline_rounded,
            size: 18,
            color: AppColors.accent,
          ),
          const Gap(8),
          Flexible(child: Text(message, maxLines: 1, overflow: TextOverflow.ellipsis)),
        ]),
        duration: const Duration(milliseconds: 900),
        behavior: SnackBarBehavior.floating,
        backgroundColor: AppColors.bgCard,
        elevation: 3,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
        margin: const EdgeInsets.fromLTRB(18, 0, 18, 14),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: BorderSide(color: AppColors.cardBd),
        ),
      ));
  }

  /// The launcher's favourites, for quick launch (only with our launcher on the TV).
""", "Compact response toast")

once(screen,
"""    var link = alt != null
        ? _MouseLink.alt(alt)
        : _MouseLink(ref.read(adbServiceProvider).ensureHomeKeyService, (cmd) => remote.input(tv.id, cmd));
""",
"""    var link = alt != null
        ? _MouseLink.alt(alt, onCommandResult: remote.reportCommandReply)
        : _MouseLink(ref.read(adbServiceProvider).ensureHomeKeyService,
            (cmd) => remote.input(tv.id, cmd), onCommandResult: remote.reportCommandReply);
""", "Connect mouse responses to toast")

once(screen,
"""class _MouseLink {
  _MouseLink(this._ensure, this._input) : _lan = null;

  /// 1.3.158: the pointer through the launcher's Wi-Fi remote (no ADB): lines go over [a].
  _MouseLink.alt(AltLink a)
      : _lan = a,
        _ensure = _noEnsure,
        _input = _noInput;
""",
"""class _MouseLink {
  _MouseLink(this._ensure, this._input, {this.onCommandResult}) : _lan = null;

  /// 1.3.158: the pointer through the launcher's Wi-Fi remote (no ADB): lines go over [a].
  _MouseLink.alt(AltLink a, {this.onCommandResult})
      : _lan = a,
        _ensure = _noEnsure,
        _input = _noInput;
""", "Mouse callback constructors")

once(screen, "  final void Function(String) _input;\n  AdbClient? _c;\n",
     "  final void Function(String) _input;\n  final void Function(bool?)? onCommandResult;\n  AdbClient? _c;\n",
     "Mouse response callback field")

once(screen,
"""  void send(String line) {
    final lan = _lan;
    if (lan != null) {
      if (line == 'q') return; // the Wi-Fi remote stays: it carries the keys too
      try {
        lan.mouse(line);
      } catch (_) {}
      return;
    }
    final s = _s;
    if (s == null || s.isClosed) return;
    s.write(utf8.encode('$line\\n')).catchError((_) {});
  }
""",
"""  void send(String line) {
    final lan = _lan;
    if (lan != null) {
      if (line == 'q') return;
      if (line == 'c' || line == 'l') {
        unawaited(lan.mouseWithReply(line).then(onCommandResult ?? (_) {}));
      } else {
        try { lan.mouse(line); } catch (_) {}
      }
      return;
    }
    final s = _s;
    if (s == null || s.isClosed) return;
    final f = s.write(utf8.encode('$line\\n'));
    if (line == 'c' || line == 'l') {
      unawaited(f.then((_) => onCommandResult?.call(true)).catchError((_) {
        onCommandResult?.call(false);
      }));
    } else {
      f.catchError((_) {});
    }
  }
""", "Mouse click and long-press response")

once(screen,
"""      await ref.read(adbServiceProvider).sleepTimer(tv, pick);
      setState(() {
""",
"""      await ref.read(adbServiceProvider).sleepTimer(tv, pick);
      _showCommandReply(const RemoteCommandReply(true, true));
      setState(() {
""", "Acknowledge successful TV sleep-timer commands");

# Regression test: batched key presses and the following text command each receive a TV result.
test = ROOT / "test/remote_batch_test.dart"
once(test,
"""    final ip = DemoTv.device().id;
    for (var i = 0; i < 5; i++) {
      r.key(ip, Keys.right);
    }
    await r.text(ip, 'ok'); // runs after the keys
    expect(r.state.status, RemoteStatus.ready);
""",
"""    final ip = DemoTv.device().id;
    final replies = <RemoteCommandReply>[];
    final subscription = r.commandReplies.listen(replies.add);
    for (var i = 0; i < 5; i++) {
      r.key(ip, Keys.right);
    }
    await r.text(ip, 'ok'); // runs after the keys
    await Future<void>.delayed(Duration.zero);
    expect(r.state.status, RemoteStatus.ready);
    expect(replies, hasLength(2)); // one acknowledgement for the batched keys, one for text
    expect(replies.every((reply) => reply.acknowledged && reply.success), isTrue);
    await subscription.cancel();
""", "Test TV acknowledgements for batched key and text commands");

add_strings([
    ("Телевизор подтвердил выполнение", "The TV confirmed the command was executed"),
    ("Команда отправлена — подтверждение ТВ недоступно", "Command sent — TV acknowledgement is unavailable"),
    ("Телевизор отклонил команду", "The TV rejected the command"),
    ("Для управления питанием подключитесь через Google Android TV Remote.", "Pair Google Android TV Remote to control TV power."),
])

checks = {
    "TV request envelope": 'if (c.startsWith("q "))' in java.read_text(encoding="utf-8"),
    "TV correlated ack": 'out.line("ack " + requestId' in java.read_text(encoding="utf-8"),
    "TV waits for main-thread result": "latch.await(2, TimeUnit.SECONDS)" in java.read_text(encoding="utf-8"),
    "LAN request client": "Future<bool?> request(String command" in lan.read_text(encoding="utf-8"),
    "LAN ack parser": "l.startsWith('ack ')" in lan.read_text(encoding="utf-8"),
    "ADB shell result": "__TV_REMOTE_ACK__" in remote.read_text(encoding="utf-8"),
    "Mobile response stream": "Stream<RemoteCommandReply> get commandReplies" in remote.read_text(encoding="utf-8"),
    "Compact toast": "Duration(milliseconds: 900)" in screen.read_text(encoding="utf-8"),
    "Mouse click reply": "mouseWithReply(line)" in screen.read_text(encoding="utf-8"),
    "Xiaomi About power path": "com.android.tv.settings.about.AboutActivity" in home_service.read_text(encoding="utf-8"),
    "AYFR0 TV_POWER path": "tv.model.toUpperCase() == 'MITV-AYFR0'" in screen.read_text(encoding="utf-8") and "input keyevent 177" in remote.read_text(encoding="utf-8"),
    "TV_POWER result enum": "enum PowerResult { sent, wol, unreachable, needsPair }" in remote.read_text(encoding="utf-8"),
    "AYFR0 LAN pairing path": "tvPower && a.kind == AltKind.lan" in remote.read_text(encoding="utf-8") and "AltKind.atv" in screen.read_text(encoding="utf-8"),
    "Wi-Fi power uses shared handler": 'case "power": return onMain(() -> HomeKeyService.openPowerMenu(ctx));' in java.read_text(encoding="utf-8"),
    "TV Home power uses shared handler": "ok = HomeKeyService.openPowerMenu(this);" in home_activity.read_text(encoding="utf-8"),
    "Bundled launcher version": 'android:versionCode="293"' in manifest.read_text(encoding="utf-8") and "bundledLauncherVersion = 293" in manager.read_text(encoding="utf-8"),
}
failed = [name for name, ok in checks.items() if not ok]
if failed: raise SystemExit("Remote acknowledgement patch failed checks: " + ", ".join(failed))
print("Remote acknowledgements added: ADB exit status, correlated TV Wi-Fi replies and compact mobile toast.")
