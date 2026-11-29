#!/usr/bin/env python3
"""Add local, rate-limited Android TV app snapshots to Recent Apps Glass 0.2.5."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
activity = root / "src/ru/pro100tehnika/recentapps/MainActivity.java"
service = root / "src/ru/pro100tehnika/recentapps/RecentAppsKeyService.java"
metadata = root / "res/xml/accessibility_service.xml"
build_sh = root / "build.sh"
build_ps1 = root / "build.ps1"
readme = root / "README.md"
checker = root / "scripts/check_project.py"

for p in (activity, service, metadata, build_sh, build_ps1, readme):
    if not p.is_file():
        raise SystemExit(f"Missing required project file: {p}")

# Add a local-only thumbnail store. It never uploads captures and caps retention
# to the currently used app set / 12 most recently written images.
store = r'''package ru.pro100tehnika.recentapps;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

import java.io.File;
import java.io.FileOutputStream;
import java.util.Arrays;
import java.util.Collection;
import java.util.HashSet;
import java.util.Set;

final class AppSnapshotStore {
    private static final String DIRECTORY = "app_snapshots";
    private static final int MAX_FILES = 12;

    private AppSnapshotStore() { }

    private static File directory(Context context) {
        File dir = new File(context.getFilesDir(), DIRECTORY);
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    private static String fileName(String packageName) {
        return packageName.replaceAll("[^A-Za-z0-9._-]", "_") + ".jpg";
    }

    static Bitmap load(Context context, String packageName) {
        try {
            File file = new File(directory(context), fileName(packageName));
            if (!file.isFile() || file.length() <= 0) return null;
            return BitmapFactory.decodeFile(file.getAbsolutePath());
        } catch (Exception ignored) {
            return null;
        }
    }

    static void save(Context context, String packageName, Bitmap bitmap) {
        if (bitmap == null || packageName == null || packageName.isEmpty()) return;
        File dir = directory(context);
        File target = new File(dir, fileName(packageName));
        File temp = new File(dir, fileName(packageName) + ".tmp");
        try (FileOutputStream output = new FileOutputStream(temp, false)) {
            if (!bitmap.compress(Bitmap.CompressFormat.JPEG, 66, output)) {
                temp.delete();
                return;
            }
            output.flush();
        } catch (Exception error) {
            temp.delete();
            return;
        }

        if (target.exists() && !target.delete()) {
            temp.delete();
            return;
        }
        if (!temp.renameTo(target)) {
            temp.delete();
            return;
        }
        prune(context, MAX_FILES);
    }

    static void retainOnly(Context context, Collection<String> packageNames) {
        Set<String> keep = new HashSet<>(packageNames);
        File[] files = directory(context).listFiles();
        if (files == null) return;
        for (File file : files) {
            if (!file.getName().endsWith(".jpg")) continue;
            String base = file.getName().substring(0, file.getName().length() - 4);
            if (!keep.contains(base)) file.delete();
        }
        prune(context, MAX_FILES);
    }

    static void delete(Context context, String packageName) {
        if (packageName == null) return;
        new File(directory(context), fileName(packageName)).delete();
    }

    static void clearAll(Context context) {
        File[] files = directory(context).listFiles();
        if (files == null) return;
        for (File file : files) {
            if (file.isFile()) file.delete();
        }
    }

    private static void prune(Context context, int maxFiles) {
        File[] files = directory(context).listFiles((dir, name) -> name.endsWith(".jpg"));
        if (files == null || files.length <= maxFiles) return;
        Arrays.sort(files, (left, right) -> Long.compare(right.lastModified(), left.lastModified()));
        for (int i = maxFiles; i < files.length; i++) files[i].delete();
    }
}
'''
store_path = root / "src/ru/pro100tehnika/recentapps/AppSnapshotStore.java"
store_path.write_text(store, encoding="utf-8")

# Enable the public AccessibilityService screenshot capability (API 30+).
meta = metadata.read_text(encoding="utf-8")
if 'android:canTakeScreenshot="true"' not in meta:
    marker = '    android:canRetrieveWindowContent="false"'
    if marker not in meta:
        raise SystemExit("Accessibility metadata has changed; cannot safely add canTakeScreenshot")
    meta = meta.replace(marker, marker + '\n    android:canTakeScreenshot="true"', 1)
metadata.write_text(meta, encoding="utf-8")

# Extend the already-enabled remote-key service. It records a low-resolution,
# local thumbnail every 2.5 seconds while a non-system app is foregrounded.
svc = service.read_text(encoding="utf-8")
imports_marker = "import android.accessibilityservice.AccessibilityService;\n"
imports_add = """import android.accessibilityservice.AccessibilityService;
import android.graphics.Bitmap;
import android.hardware.HardwareBuffer;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.Display;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
"""
if imports_marker not in svc:
    raise SystemExit("Could not locate AccessibilityService import")
svc = svc.replace(imports_marker, imports_add, 1)

field_marker = "    private long lastToggleAt;\n"
fields = """    private long lastToggleAt;
    private static final long SNAPSHOT_INTERVAL_MS = 2500L;
    private static final long FIRST_SNAPSHOT_DELAY_MS = 800L;
    private final Handler snapshotHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService snapshotWriter = Executors.newSingleThreadExecutor();
    private String activePackage;
    private boolean screenshotInFlight;

    private final Runnable snapshotLoop = new Runnable() {
        @Override public void run() {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R
                    || !getSharedPreferences("recent_apps_glass", MODE_PRIVATE)
                            .getBoolean("screenshots_enabled", true)
                    || activePackage == null || activePackage.equals(getPackageName())) {
                return;
            }
            if (screenshotInFlight) {
                snapshotHandler.postDelayed(this, 1000L);
                return;
            }

            final String packageName = activePackage;
            screenshotInFlight = true;
            try {
                takeScreenshot(Display.DEFAULT_DISPLAY, getMainExecutor(),
                        new TakeScreenshotCallback() {
                    @Override public void onSuccess(ScreenshotResult result) {
                        try {
                            HardwareBuffer hardwareBuffer = result.getHardwareBuffer();
                            Bitmap hardwareBitmap = null;
                            Bitmap softwareBitmap = null;
                            try {
                                hardwareBitmap = Bitmap.wrapHardwareBuffer(
                                        hardwareBuffer, result.getColorSpace());
                                if (hardwareBitmap != null) {
                                    softwareBitmap = hardwareBitmap.copy(Bitmap.Config.ARGB_8888, false);
                                }
                            } finally {
                                if (hardwareBitmap != null) hardwareBitmap.recycle();
                                if (hardwareBuffer != null) hardwareBuffer.close();
                            }

                            if (softwareBitmap != null) {
                                final Bitmap source = softwareBitmap;
                                final Bitmap thumbnail = Bitmap.createScaledBitmap(source, 480, 270, true);
                                if (thumbnail != source) source.recycle();

                                if (packageName.equals(activePackage)) {
                                    snapshotWriter.execute(() -> {
                                        try {
                                            AppSnapshotStore.save(RecentAppsKeyService.this,
                                                    packageName, thumbnail);
                                        } finally {
                                            thumbnail.recycle();
                                        }
                                    });
                                } else {
                                    thumbnail.recycle();
                                }
                            }
                        } catch (Exception ignored) {
                        } finally {
                            finishSnapshotAttempt(packageName);
                        }
                    }

                    @Override public void onFailure(int errorCode) {
                        // Secure/DRM windows may reject screenshots. Keep the last
                        // successful frame or the app's normal banner in that case.
                        finishSnapshotAttempt(packageName);
                    }
                });
            } catch (Exception ignored) {
                finishSnapshotAttempt(packageName);
            }
        }
    };

    private void finishSnapshotAttempt(String capturedPackage) {
        screenshotInFlight = false;
        if (capturedPackage != null && capturedPackage.equals(activePackage)
                && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R
                && getSharedPreferences("recent_apps_glass", MODE_PRIVATE)
                        .getBoolean("screenshots_enabled", true)) {
            snapshotHandler.postDelayed(snapshotLoop, SNAPSHOT_INTERVAL_MS);
        }
    }

    private boolean isTransientSystemWindow(String packageName) {
        return packageName == null
                || packageName.equals("android")
                || packageName.startsWith("com.android.systemui")
                || packageName.equals("com.android.permissioncontroller")
                || packageName.equals("com.google.android.permissioncontroller")
                || packageName.equals("com.android.packageinstaller")
                || packageName.equals("com.google.android.packageinstaller");
    }
"""
if field_marker not in svc:
    raise SystemExit("Could not locate key-service state field")
svc = svc.replace(field_marker, fields, 1)

old_events = "    @Override public void onAccessibilityEvent(AccessibilityEvent event) { }\n    @Override public void onInterrupt() { }\n"
new_events = """    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        if (event == null || event.getEventType() != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
            return;
        }
        CharSequence packageValue = event.getPackageName();
        String packageName = packageValue == null ? null : packageValue.toString();

        snapshotHandler.removeCallbacks(snapshotLoop);
        if (packageName == null || packageName.equals(getPackageName())
                || isTransientSystemWindow(packageName)) {
            activePackage = null;
            return;
        }

        activePackage = packageName;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R
                && getSharedPreferences("recent_apps_glass", MODE_PRIVATE)
                        .getBoolean("screenshots_enabled", true)) {
            snapshotHandler.postDelayed(snapshotLoop, FIRST_SNAPSHOT_DELAY_MS);
        }
    }

    @Override
    public void onInterrupt() {
        activePackage = null;
        snapshotHandler.removeCallbacks(snapshotLoop);
    }
"""
if old_events not in svc:
    raise SystemExit("Could not locate empty accessibility-event handler")
svc = svc.replace(old_events, new_events, 1)

old_destroy = """    @Override
    public void onDestroy() {
        getSharedPreferences("recent_apps_glass", MODE_PRIVATE).edit()
                .putBoolean("key_service_connected", false).apply();
        super.onDestroy();
    }"""
new_destroy = """    @Override
    public void onDestroy() {
        activePackage = null;
        snapshotHandler.removeCallbacks(snapshotLoop);
        snapshotWriter.shutdown();
        getSharedPreferences("recent_apps_glass", MODE_PRIVATE).edit()
                .putBoolean("key_service_connected", false).apply();
        super.onDestroy();
    }"""
if old_destroy not in svc:
    raise SystemExit("Could not locate the existing service onDestroy() method")
svc = svc.replace(old_destroy, new_destroy, 1)

service.write_text(svc, encoding="utf-8")

# MainActivity: render last captured screen instead of the large logo/banner;
# preserve the small app icon in the card header as an identifier.
main = activity.read_text(encoding="utf-8")
old_art = "        art.setImageBitmap(createArtwork(entry, 720, 405));"
new_art = """        Bitmap lastScreen = AppSnapshotStore.load(this, entry.packageName);
        art.setImageBitmap(lastScreen != null ? lastScreen : createArtwork(entry, 720, 405));"""
if main.count(old_art) != 1:
    raise SystemExit("Could not safely replace the app artwork image source")
main = main.replace(old_art, new_art, 1)

old_clear = '        return buildActionCard("Очистить\\nсписок", "×", width, height, () -> clearAll());'
new_clear = '        return buildActionCard("Очистить\\nсписок", "×", width, height, () -> { AppSnapshotStore.clearAll(this); clearAll(); });'
if old_clear not in main:
    raise SystemExit("Could not locate Clear All card action")
main = main.replace(old_clear, new_clear, 1)

delete_marker = '        getSharedPreferences(PREFS, MODE_PRIVATE).edit()\n                .putLong("dismissed_" + entry.packageName, System.currentTimeMillis()).apply();'
if delete_marker not in main:
    raise SystemExit("Could not locate per-card dismissal logic")
main = main.replace(delete_marker, delete_marker + '\n        AppSnapshotStore.delete(this, entry.packageName);', 1)

# Prune saved thumbnails to exactly the apps that remain in the recent list.
current_marker = '        currentEntries = entries;'
prune = """        currentEntries = entries;
        List<String> snapshotPackages = new ArrayList<>();
        for (AppEntry entry : entries) snapshotPackages.add(entry.packageName);
        AppSnapshotStore.retainOnly(this, snapshotPackages);"""
if current_marker not in main:
    raise SystemExit("Could not locate recent-app list initialization")
main = main.replace(current_marker, prune, 1)

# Settings button and status. Captures are local to the TV; no network permission
# or MediaProjection consent dialog is added.
field_marker = "    private TextView updateButton;\n"
if field_marker not in main:
    raise SystemExit("Could not locate settings view fields")
main = main.replace(field_marker, field_marker + "    private TextView snapshotButton;\n", 1)

action_marker = """        captureButton = actionButton("Назначить кнопку пульта");
        addSettingsAction(actions, captureButton, () -> beginKeyCapture());

        updateButton = actionButton("Обновить приложение с GitHub");"""
action_new = """        captureButton = actionButton("Назначить кнопку пульта");
        addSettingsAction(actions, captureButton, () -> beginKeyCapture());

        snapshotButton = actionButton("Снимки экранов: включены");
        addSettingsAction(actions, snapshotButton, () -> toggleScreenshots());

        updateButton = actionButton("Обновить приложение с GitHub");"""
if action_marker not in main:
    raise SystemExit("Could not locate settings button insertion point")
main = main.replace(action_marker, action_new, 1)

summary_needle = r'                    + "\n" + keyFilterStatus'
summary_insert = r'                    + "\nСнимки экранов: " + (Build.VERSION.SDK_INT < 30 ? "нужен Android 11+" : (accessibility ? (getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean("screenshots_enabled", true) ? "включены, хранятся только на ТВ" : "выключены") : "нужна служба специальных возможностей"))'
if summary_needle not in main:
    raise SystemExit("Could not locate settings key-conflict summary line")
main = main.replace(summary_needle, summary_needle + "\n" + summary_insert, 1)

refresh_marker = """        if (captureButton != null) {
            captureButton.setText(capturePending ? "Нажмите любую кнопку на пульте…" : "Назначить кнопку пульта  •  " + keyName);
        }
    }"""
refresh_new = """        if (captureButton != null) {
            captureButton.setText(capturePending ? "Нажмите любую кнопку на пульте…" : "Назначить кнопку пульта  •  " + keyName);
        }
        if (snapshotButton != null) {
            boolean supported = Build.VERSION.SDK_INT >= 30 && accessibility;
            boolean enabled = getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean("screenshots_enabled", true);
            snapshotButton.setText(Build.VERSION.SDK_INT < 30
                    ? "Снимки экранов недоступны — нужен Android 11+"
                    : "Снимки экранов: " + (enabled ? "включены" : "выключены"));
            snapshotButton.setEnabled(supported);
            snapshotButton.setAlpha(supported ? 1f : 0.55f);
        }
    }

    private void toggleScreenshots() {
        if (Build.VERSION.SDK_INT < 30 || !isKeyServiceEnabled()) {
            Toast.makeText(this, "Для снимков нужен Android 11+ и включённая служба специальных возможностей",
                    Toast.LENGTH_LONG).show();
            return;
        }
        android.content.SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        boolean enabled = prefs.getBoolean("screenshots_enabled", true);
        prefs.edit().putBoolean("screenshots_enabled", !enabled).apply();
        if (enabled) AppSnapshotStore.clearAll(this);
        refreshSettingsUi();
    }"""
if refresh_marker not in main:
    raise SystemExit("Could not locate settings UI refresh block")
main = main.replace(refresh_marker, refresh_new, 1)

activity.write_text(main, encoding="utf-8")

# Version metadata and README.
sh = build_sh.read_text(encoding="utf-8")
if 'VERSION_CODE:-204' not in sh or 'VERSION_NAME:-0.2.4' not in sh:
    raise SystemExit("Unexpected build.sh version before 0.2.5 bump")
sh = sh.replace('VERSION_CODE:-204', 'VERSION_CODE:-205', 1)
sh = sh.replace('VERSION_NAME:-0.2.4', 'VERSION_NAME:-0.2.5', 1)
build_sh.write_text(sh, encoding="utf-8")

ps = build_ps1.read_text(encoding="utf-8")
if 'else { "204" }' not in ps or 'else { "0.2.4" }' not in ps:
    raise SystemExit("Unexpected build.ps1 version before 0.2.5 bump")
ps = ps.replace('else { "204" }', 'else { "205" }', 1)
ps = ps.replace('else { "0.2.4" }', 'else { "0.2.5" }', 1)
build_ps1.write_text(ps, encoding="utf-8")

c = checker.read_text(encoding="utf-8")
old_version_check = '''if "VERSION_NAME:-0.2.4" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.4")'''
new_version_check = '''if "VERSION_NAME:-0.2.5" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.5")'''
if old_version_check not in c:
    raise SystemExit("Could not locate existing 0.2.4 project version invariant")
c = c.replace(old_version_check, new_version_check, 1)
checker.write_text(c, encoding="utf-8")

r = readme.read_text(encoding="utf-8")
r = r.replace("# Recent Apps Glass 0.2.4", "# Recent Apps Glass 0.2.5", 1)
r = r.replace("## Что нового в 0.2.4", """## Что нового в 0.2.5

- Большая карточка приложения показывает последний снимок его экрана вместо логотипа/баннера, если Android разрешил захват.
- Снимки делаются локально примерно раз в 2,5 секунды во время активности приложения; хранятся на устройстве, до 12 миниатюр.
- В настройках добавлен переключатель снимков экрана.
- Для снимков нужен Android 11+ и включённая служба специальных возможностей.
- DRM/защищённые окна могут блокировать снимок; в этом случае остаётся последний удачный кадр или логотип приложения.

## Что нового в 0.2.4""", 1)
readme.write_text(r, encoding="utf-8")

(root / "CHANGES.md").write_text("""# Recent Apps Glass 0.2.5 changes

- App cards prefer a locally cached screenshot of the app's last visible screen instead of the app banner/logo.
- Existing remote-key AccessibilityService captures the current display every 2.5 seconds while an external app is foregrounded on Android 11+.
- Screenshots are downscaled to 480x270 JPEG, stored only in the app's private files directory, and capped at 12 recent packages.
- Added a settings toggle; disabling it stops captures and deletes the stored thumbnails.
- DRM/FLAG_SECURE windows may reject capture; in that case the prior successful image or normal app artwork remains.
- Kept the compact 0.2.3 UI and the 0.2.4 PackageInstaller stream-lifetime fix.
""", encoding="utf-8")

(root / "BUILD_STATUS.md").write_text("""# Build status — Recent Apps Glass 0.2.5

- Based on the stable signed 0.2.4 code and compact frameless UI.
- Added AccessibilityService screenshot capability for Android 11+.
- Captures low-resolution local snapshots while another app is foregrounded, every 2.5 seconds.
- No MediaProjection session, no screen-capture notification chip, and no network upload are used.
- Static checks, Android compilation, stable signing, apksigner verification and physical TV verification are required.
""", encoding="utf-8")

# A focused CI test for this addition.
check = r'''#!/usr/bin/env python3
from pathlib import Path

root = Path(__file__).resolve().parents[1]
activity = (root / "src/ru/pro100tehnika/recentapps/MainActivity.java").read_text(encoding="utf-8")
service = (root / "src/ru/pro100tehnika/recentapps/RecentAppsKeyService.java").read_text(encoding="utf-8")
metadata = (root / "res/xml/accessibility_service.xml").read_text(encoding="utf-8")
store = (root / "src/ru/pro100tehnika/recentapps/AppSnapshotStore.java").read_text(encoding="utf-8")
build_sh = (root / "build.sh").read_text(encoding="utf-8")
build_ps1 = (root / "build.ps1").read_text(encoding="utf-8")

checks = {
    "AccessibilityService screenshot capability is declared": 'android:canTakeScreenshot="true"' in metadata,
    "Screenshot capture uses public Android 11 API": "takeScreenshot(Display.DEFAULT_DISPLAY" in service,
    "Capture loop is throttled to 2.5 seconds": "SNAPSHOT_INTERVAL_MS = 2500L" in service,
    "Only external foreground apps are captured": "packageName.equals(getPackageName())" in service,
    "Snapshots are stored in app-private files": 'new File(context.getFilesDir(), DIRECTORY)' in store,
    "Snapshots are reduced to 480x270": "createScaledBitmap(source, 480, 270" in service,
    "Snapshot cache is capped at 12 images": "MAX_FILES = 12" in store and "prune(context, MAX_FILES)" in store,
    "Settings include local snapshot toggle": "toggleScreenshots()" in activity and "screenshots_enabled" in activity,
    "App cards prefer saved screen over logo": "AppSnapshotStore.load(this, entry.packageName)" in activity,
    "Logo/banner fallback remains available": "lastScreen != null ? lastScreen : createArtwork" in activity,
    "Clear-all removes stored snapshots": "AppSnapshotStore.clearAll(this); clearAll()" in activity,
    "Individual card removal deletes its snapshot": "AppSnapshotStore.delete(this, entry.packageName)" in activity,
    "Version code and name are 0.2.5": 'VERSION_CODE:-205' in build_sh and 'VERSION_NAME:-0.2.5' in build_sh and 'else { "205" }' in build_ps1 and 'else { "0.2.5" }' in build_ps1,
    "Screenshot API has Android 11+ guard": "Build.VERSION.SDK_INT < Build.VERSION_CODES.R" in service,
}
for label, ok in checks.items():
    print(("PASS" if ok else "FAIL") + " - " + label)
if not all(checks.values()):
    raise SystemExit("Screenshot feature validation failed")
print("PASS - Recent Apps Glass 0.2.5 screenshot feature invariants")
'''
(root / "scripts/check_snapshot_feature.py").write_text(check, encoding="utf-8")

print("Applied Recent Apps Glass 0.2.5 local app-snapshot feature")
