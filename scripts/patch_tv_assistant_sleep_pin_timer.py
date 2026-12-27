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
        if ("com.tvcleanzer.launcher.PASTE".equals(intent.getAction())) {''',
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
        if ("com.tvcleanzer.launcher.PASTE".equals(intent.getAction())) {''',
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
