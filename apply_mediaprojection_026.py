#!/usr/bin/env python3
"""Add Android 10 MediaProjection snapshots to Recent Apps Glass 0.2.6."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
activity = root / "src/ru/pro100tehnika/recentapps/MainActivity.java"
key_service = root / "src/ru/pro100tehnika/recentapps/RecentAppsKeyService.java"
build_sh = root / "build.sh"
build_ps1 = root / "build.ps1"
readme = root / "README.md"
checker = root / "scripts/check_project.py"

for path in (activity, key_service, build_sh, build_ps1, readme, checker):
    if not path.is_file():
        raise SystemExit(f"Missing required project file: {path}")

# Find the app's single source manifest without assuming Gradle's directory layout.
manifests = [p for p in root.rglob("AndroidManifest.xml")
             if "build" not in p.parts and ".git" not in p.parts]
if len(manifests) != 1:
    raise SystemExit(f"Expected one source AndroidManifest.xml, found {len(manifests)}")
manifest = manifests[0]
m = manifest.read_text(encoding="utf-8")
if 'android.permission.FOREGROUND_SERVICE' not in m:
    marker = "<application"
    if marker not in m:
        raise SystemExit("Could not locate application tag in manifest")
    m = m.replace(marker,
        '    <uses-permission android:name="android.permission.FOREGROUND_SERVICE" />\n\n    ' + marker, 1)
if 'android:name=".AppMediaProjectionService"' not in m:
    close_app = "</application>"
    if close_app not in m:
        raise SystemExit("Could not locate application closing tag")
    service_decl = """        <service
            android:name=".AppMediaProjectionService"
            android:exported="false"
            android:foregroundServiceType="mediaProjection" />
    """
    m = m.replace(close_app, service_decl + "\n    " + close_app, 1)
manifest.write_text(m, encoding="utf-8")

# Track the actual foreground package for the MediaProjection worker.
svc = key_service.read_text(encoding="utf-8")
if 'putString("active_package"' not in svc:
    old = """            activePackage = null;
            return;
        }

        activePackage = packageName;"""
    new = """            activePackage = null;
            getSharedPreferences("recent_apps_glass", MODE_PRIVATE).edit()
                    .remove("active_package").apply();
            return;
        }

        activePackage = packageName;
        getSharedPreferences("recent_apps_glass", MODE_PRIVATE).edit()
                .putString("active_package", packageName).apply();"""
    if old not in svc:
        raise SystemExit("Could not locate active package tracking in AccessibilityService")
    svc = svc.replace(old, new, 1)
    old_interrupt = """        activePackage = null;
        snapshotHandler.removeCallbacks(snapshotLoop);"""
    new_interrupt = """        activePackage = null;
        getSharedPreferences("recent_apps_glass", MODE_PRIVATE).edit()
                .remove("active_package").apply();
        snapshotHandler.removeCallbacks(snapshotLoop);"""
    if old_interrupt not in svc:
        raise SystemExit("Could not locate onInterrupt cleanup")
    svc = svc.replace(old_interrupt, new_interrupt, 1)
    old_destroy = """        activePackage = null;
        snapshotHandler.removeCallbacks(snapshotLoop);"""
    # onDestroy has the same cleanup prefix; add pref cleanup there if not already present.
    destroy_start = svc.find("public void onDestroy()")
    if destroy_start < 0:
        raise SystemExit("Could not locate AccessibilityService onDestroy")
    destroy_end = svc.find("    }", destroy_start)
    block = svc[destroy_start:destroy_end]
    if 'remove("active_package")' not in block:
        svc = svc[:destroy_start] + svc[destroy_start:].replace(
            old_destroy, new_interrupt, 1)
    key_service.write_text(svc, encoding="utf-8")

# Add the Android 5.0+ MediaProjection worker. The notification is required by
# Android 10's foreground-service rules; captures remain local to app-private storage.
capture_service = r'''package ru.pro100tehnika.recentapps;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.SystemClock;
import android.util.DisplayMetrics;
import android.view.WindowManager;

import java.nio.ByteBuffer;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class AppMediaProjectionService extends Service {
    static final String EXTRA_RESULT_CODE = "projection_result_code";
    static final String EXTRA_RESULT_DATA = "projection_result_data";
    private static final String ACTION_STOP = "ru.pro100tehnika.recentapps.STOP_CAPTURE";
    private static final String CHANNEL_ID = "recent_apps_screen_capture";
    private static final int NOTIFICATION_ID = 9026;
    private static final long CAPTURE_INTERVAL_MS = 2500L;

    private HandlerThread captureThread;
    private Handler captureHandler;
    private ImageReader imageReader;
    private VirtualDisplay virtualDisplay;
    private MediaProjection projection;
    private ExecutorService writer;
    private long lastSavedAt;

    @Override
    public void onCreate() {
        super.onCreate();
        captureThread = new HandlerThread("RecentAppsCapture");
        captureThread.start();
        captureHandler = new Handler(captureThread.getLooper());
        writer = Executors.newSingleThreadExecutor();
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }

        startCaptureForeground();
        if (projection != null) return START_STICKY;

        if (intent == null || !intent.hasExtra(EXTRA_RESULT_DATA)) {
            stopSelf();
            return START_NOT_STICKY;
        }

        try {
            int resultCode = intent.getIntExtra(EXTRA_RESULT_CODE, 0);
            Intent resultData = intent.getParcelableExtra(EXTRA_RESULT_DATA);
            if (resultData == null) {
                stopSelf();
                return START_NOT_STICKY;
            }
            MediaProjectionManager manager =
                    (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
            projection = manager.getMediaProjection(resultCode, resultData);
            if (projection == null) {
                stopSelf();
                return START_NOT_STICKY;
            }
            projection.registerCallback(new MediaProjection.Callback() {
                @Override public void onStop() {
                    stopSelf();
                }
            }, captureHandler);
            startVirtualDisplay();
            return START_STICKY;
        } catch (Exception error) {
            stopSelf();
            return START_NOT_STICKY;
        }
    }

    private void startCaptureForeground() {
        Notification.Builder builder = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);
        Notification notification = builder
                .setSmallIcon(android.R.drawable.ic_menu_camera)
                .setContentTitle("Recent Apps Glass")
                .setContentText("Захват кадров для карточек недавних приложений")
                .setOngoing(true)
                .build();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIFICATION_ID, notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID, "Снимки экрана Recent Apps Glass",
                NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("Показывает, когда включён захват кадров приложений");
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (manager != null) manager.createNotificationChannel(channel);
    }

    private void startVirtualDisplay() {
        DisplayMetrics metrics = new DisplayMetrics();
        WindowManager windowManager = (WindowManager) getSystemService(WINDOW_SERVICE);
        if (windowManager == null) throw new IllegalStateException("No WindowManager");
        windowManager.getDefaultDisplay().getRealMetrics(metrics);
        int width = metrics.widthPixels;
        int height = metrics.heightPixels;
        if (width <= 0 || height <= 0) throw new IllegalStateException("Invalid display size");

        imageReader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 3);
        imageReader.setOnImageAvailableListener(this::onImageAvailable, captureHandler);
        virtualDisplay = projection.createVirtualDisplay(
                "RecentAppsGlassCapture",
                width,
                height,
                metrics.densityDpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                imageReader.getSurface(),
                null,
                captureHandler);
        if (virtualDisplay == null) throw new IllegalStateException("VirtualDisplay unavailable");
    }

    private void onImageAvailable(ImageReader reader) {
        Image image = null;
        Bitmap padded = null;
        Bitmap cropped = null;
        Bitmap thumbnail = null;
        try {
            image = reader.acquireLatestImage();
            if (image == null) return;

            long now = SystemClock.elapsedRealtime();
            if (now - lastSavedAt < CAPTURE_INTERVAL_MS) return;

            String packageName = getSharedPreferences("recent_apps_glass", MODE_PRIVATE)
                    .getString("active_package", null);
            if (packageName == null || packageName.isEmpty()
                    || packageName.equals(getPackageName())
                    || packageName.equals("android")
                    || packageName.startsWith("com.android.systemui")
                    || packageName.startsWith("com.android.permissioncontroller")) {
                return;
            }

            Image.Plane[] planes = image.getPlanes();
            if (planes == null || planes.length == 0) return;
            Image.Plane plane = planes[0];
            ByteBuffer buffer = plane.getBuffer();
            int width = image.getWidth();
            int height = image.getHeight();
            int pixelStride = plane.getPixelStride();
            int rowStride = plane.getRowStride();
            int rowPadding = rowStride - pixelStride * width;
            int paddedWidth = width + rowPadding / pixelStride;

            padded = Bitmap.createBitmap(paddedWidth, height, Bitmap.Config.ARGB_8888);
            buffer.rewind();
            padded.copyPixelsFromBuffer(buffer);
            cropped = Bitmap.createBitmap(padded, 0, 0, width, height);
            int targetWidth = Math.min(480, width);
            int targetHeight = Math.max(1, Math.round(targetWidth * (height / (float) width)));
            thumbnail = Bitmap.createScaledBitmap(cropped, targetWidth, targetHeight, true);
            lastSavedAt = now;

            final String targetPackage = packageName;
            final Bitmap saveBitmap = thumbnail;
            thumbnail = null;
            writer.execute(() -> {
                try {
                    String currentPackage = getSharedPreferences(
                            "recent_apps_glass", MODE_PRIVATE)
                            .getString("active_package", null);
                    if (targetPackage.equals(currentPackage)) {
                        AppSnapshotStore.save(getApplicationContext(), targetPackage, saveBitmap);
                    }
                } finally {
                    saveBitmap.recycle();
                }
            });
        } catch (Exception ignored) {
            // Secure/DRM windows and vendor capture restrictions may reject frames.
        } finally {
            if (thumbnail != null) thumbnail.recycle();
            if (cropped != null && cropped != padded) cropped.recycle();
            if (padded != null) padded.recycle();
            if (image != null) image.close();
        }
    }

    @Override
    public void onDestroy() {
        if (imageReader != null) {
            imageReader.setOnImageAvailableListener(null, null);
            imageReader.close();
            imageReader = null;
        }
        if (virtualDisplay != null) {
            virtualDisplay.release();
            virtualDisplay = null;
        }
        if (projection != null) {
            projection.stop();
            projection = null;
        }
        if (writer != null) writer.shutdown();
        if (captureThread != null) captureThread.quitSafely();
        stopForeground(true);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
'''
(root / "src/ru/pro100tehnika/recentapps/AppMediaProjectionService.java").write_text(
    capture_service, encoding="utf-8")

# Wire the existing settings toggle to MediaProjection consent on Android 5-10.
main = activity.read_text(encoding="utf-8")
if "import android.media.projection.MediaProjectionManager;" not in main:
    import_match = re.search(r"(?m)^import [^;]+;\n", main)
    if not import_match:
        raise SystemExit("Could not locate MainActivity import block")
    main = main[:import_match.end()] + \
        "import android.media.projection.MediaProjectionManager;\n" + main[import_match.end():]

main = main.replace(
    'getBoolean("screenshots_enabled", true)',
    'getBoolean("screenshots_enabled", Build.VERSION.SDK_INT >= 30)')

# Update the settings summary introduced in 0.2.5.
summary_lines = main.splitlines()
summary_indexes = [i for i, line in enumerate(summary_lines) if '+ "\\nСнимки экранов: "' in line]
if len(summary_indexes) != 1:
    raise SystemExit(f"Expected one screenshot settings summary line, found {len(summary_indexes)}")
summary_lines[summary_indexes[0]] = r'                    + "\nСнимки экранов: " + (Build.VERSION.SDK_INT < 21 ? "нужен Android 5.0+" : (accessibility ? (getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean("screenshots_enabled", Build.VERSION.SDK_INT >= 30) ? "включены, хранятся только на ТВ" : "выключены") : "нужна служба специальных возможностей"))'
main = "\n".join(summary_lines) + ("\n" if main.endswith("\n") else "")

main = main.replace(
    'boolean supported = Build.VERSION.SDK_INT >= 30 && accessibility;',
    'boolean supported = Build.VERSION.SDK_INT >= 21 && accessibility;')
old_button = '''            snapshotButton.setText(Build.VERSION.SDK_INT < 30
                    ? "Снимки экранов недоступны — нужен Android 11+"
                    : "Снимки экранов: " + (enabled ? "включены" : "выключены"));'''
new_button = '''            snapshotButton.setText(Build.VERSION.SDK_INT < 21
                    ? "Снимки недоступны — нужен Android 5.0+"
                    : "Снимки экранов: " + (enabled ? "выключить" : "включить")
                            + (Build.VERSION.SDK_INT < 30 ? " (Android 10)" : ""));'''
if old_button not in main:
    raise SystemExit("Could not locate Android 11-only settings button text")
main = main.replace(old_button, new_button, 1)

start = main.find("    private void toggleScreenshots() {")
if start < 0:
    raise SystemExit("Could not locate toggleScreenshots method")
brace = main.find("{", start)
depth = 0
end = None
for i in range(brace, len(main)):
    if main[i] == "{":
        depth += 1
    elif main[i] == "}":
        depth -= 1
        if depth == 0:
            end = i + 1
            break
if end is None:
    raise SystemExit("Could not parse toggleScreenshots method")
new_toggle = '''    private static final int REQUEST_MEDIA_PROJECTION = 526;

    private void toggleScreenshots() {
        if (Build.VERSION.SDK_INT < 21 || !isKeyServiceEnabled()) {
            Toast.makeText(this, "Для снимков нужны Android 5.0+ и включённая служба специальных возможностей",
                    Toast.LENGTH_LONG).show();
            return;
        }
        android.content.SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        boolean enabled = prefs.getBoolean("screenshots_enabled", Build.VERSION.SDK_INT >= 30);
        if (enabled) {
            prefs.edit().putBoolean("screenshots_enabled", false).apply();
            stopService(new Intent(this, AppMediaProjectionService.class));
            AppSnapshotStore.clearAll(this);
            refreshSettingsUi();
            return;
        }

        if (Build.VERSION.SDK_INT >= 30) {
            prefs.edit().putBoolean("screenshots_enabled", true).apply();
            refreshSettingsUi();
            Toast.makeText(this, "Снимки экранов включены", Toast.LENGTH_SHORT).show();
            return;
        }

        MediaProjectionManager manager =
                (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        if (manager == null) {
            Toast.makeText(this, "Служба захвата экрана недоступна на этом ТВ",
                    Toast.LENGTH_LONG).show();
            return;
        }
        startActivityForResult(manager.createScreenCaptureIntent(), REQUEST_MEDIA_PROJECTION);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQUEST_MEDIA_PROJECTION) return;

        if (resultCode == RESULT_OK && data != null) {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .putBoolean("screenshots_enabled", true).apply();
            Intent capture = new Intent(this, AppMediaProjectionService.class)
                    .putExtra(AppMediaProjectionService.EXTRA_RESULT_CODE, resultCode)
                    .putExtra(AppMediaProjectionService.EXTRA_RESULT_DATA, data);
            if (Build.VERSION.SDK_INT >= 26) {
                startForegroundService(capture);
            } else {
                startService(capture);
            }
            Toast.makeText(this, "Захват экрана включён", Toast.LENGTH_SHORT).show();
        } else {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .putBoolean("screenshots_enabled", false).apply();
            Toast.makeText(this, "Разрешение на захват экрана не предоставлено",
                    Toast.LENGTH_LONG).show();
        }
        refreshSettingsUi();
    }'''
main = main[:start] + new_toggle + main[end:]
activity.write_text(main, encoding="utf-8")

# Bump app version and CI invariant.
sh = build_sh.read_text(encoding="utf-8")
if 'VERSION_CODE:-205' not in sh or 'VERSION_NAME:-0.2.5' not in sh:
    raise SystemExit("Unexpected build.sh version before 0.2.6 bump")
sh = sh.replace('VERSION_CODE:-205', 'VERSION_CODE:-206', 1)
sh = sh.replace('VERSION_NAME:-0.2.5', 'VERSION_NAME:-0.2.6', 1)
build_sh.write_text(sh, encoding="utf-8")

ps = build_ps1.read_text(encoding="utf-8")
if 'else { "205" }' not in ps or 'else { "0.2.5" }' not in ps:
    raise SystemExit("Unexpected build.ps1 version before 0.2.6 bump")
ps = ps.replace('else { "205" }', 'else { "206" }', 1)
ps = ps.replace('else { "0.2.5" }', 'else { "0.2.6" }', 1)
build_ps1.write_text(ps, encoding="utf-8")

c = checker.read_text(encoding="utf-8")
old_check = '''if "VERSION_NAME:-0.2.5" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.5")'''
new_check = '''if "VERSION_NAME:-0.2.6" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.6")'''
if old_check not in c:
    raise SystemExit("Could not locate 0.2.5 version invariant")
c = c.replace(old_check, new_check, 1)
checker.write_text(c, encoding="utf-8")

r = readme.read_text(encoding="utf-8")
r = r.replace("# Recent Apps Glass 0.2.5", "# Recent Apps Glass 0.2.6", 1)
r = r.replace("## Что нового в 0.2.5", """## Что нового в 0.2.6

- Добавлена поддержка снимков экрана на Android 5.0–10 через MediaProjection.
- На Android 10 телевизор один раз запрашивает системное разрешение на захват экрана; во время работы отображается системное уведомление о захвате.
- Снимки остаются локальными, уменьшаются до ширины 480 px и сохраняются для активного приложения.
- Android 11+ продолжает использовать AccessibilityService.takeScreenshot() без MediaProjection.
- DRM/защищённые окна могут блокировать захват.

## Что нового в 0.2.5""", 1)
readme.write_text(r, encoding="utf-8")

(root / "CHANGES.md").write_text("""# Recent Apps Glass 0.2.6

- Added Android 5.0–10 screenshots using MediaProjection.
- Android 10 asks for the system screen-capture consent; a foreground-service notification remains visible while capture is active.
- Captures are downscaled and saved locally in app-private storage, tagged with the foreground package from AccessibilityService.
- Android 11+ retains the existing AccessibilityService.takeScreenshot() implementation.
- Secure/DRM windows may reject capture.
""", encoding="utf-8")

(root / "BUILD_STATUS.md").write_text("""# Build status — Recent Apps Glass 0.2.6

- Based on stable signed 0.2.5.
- Adds Android 10 MediaProjection foreground capture with explicit user consent.
- Android 11+ continues to use AccessibilityService screenshots.
- Requires static checks, Android compilation, stable signing and apksigner verification.
- Physical Android 10 TV verification remains pending.
""", encoding="utf-8")

# The 0.2.5 snapshot invariant script also checks the version; advance it for this build.
snapshot_check = root / "scripts/check_snapshot_feature.py"
if not snapshot_check.is_file():
    raise SystemExit("Missing generated snapshot feature checker")
sc = snapshot_check.read_text(encoding="utf-8")
sc = sc.replace('VERSION_CODE:-205', 'VERSION_CODE:-206')
sc = sc.replace('VERSION_NAME:-0.2.5', 'VERSION_NAME:-0.2.6')
sc = sc.replace('else { "205" }', 'else { "206" }')
sc = sc.replace('else { "0.2.5" }', 'else { "0.2.6" }')
sc = sc.replace('Version code and name are 0.2.5', 'Version code and name are 0.2.6')
snapshot_check.write_text(sc, encoding="utf-8")

check_script = r'''#!/usr/bin/env python3
from pathlib import Path

root = Path(__file__).resolve().parents[1]
activity = (root / "src/ru/pro100tehnika/recentapps/MainActivity.java").read_text(encoding="utf-8")
key_service = (root / "src/ru/pro100tehnika/recentapps/RecentAppsKeyService.java").read_text(encoding="utf-8")
capture_service = (root / "src/ru/pro100tehnika/recentapps/AppMediaProjectionService.java").read_text(encoding="utf-8")
manifest_path = next(p for p in root.rglob("AndroidManifest.xml") if "build" not in p.parts)
manifest = manifest_path.read_text(encoding="utf-8")
build_sh = (root / "build.sh").read_text(encoding="utf-8")
build_ps1 = (root / "build.ps1").read_text(encoding="utf-8")

checks = {
    "MediaProjection service declared": 'android:name=".AppMediaProjectionService"' in manifest,
    "Foreground service permission declared": "android.permission.FOREGROUND_SERVICE" in manifest,
    "MediaProjection foreground service type declared": 'android:foregroundServiceType="mediaProjection"' in manifest,
    "Android 10 consent intent requested": "createScreenCaptureIntent()" in activity,
    "Consent result passed to capture service": "EXTRA_RESULT_DATA" in activity and "REQUEST_MEDIA_PROJECTION" in activity,
    "Android 11+ keeps Accessibility screenshot path": "takeScreenshot(Display.DEFAULT_DISPLAY" in key_service,
    "Foreground package shared with capture service": 'putString("active_package", packageName)' in key_service,
    "MediaProjection virtual display mirrors screen": "VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR" in capture_service,
    "Capture loop throttled": "CAPTURE_INTERVAL_MS = 2500L" in capture_service,
    "Capture saved only to local snapshot store": "AppSnapshotStore.save(getApplicationContext()" in capture_service,
    "Foreground notification is ongoing": ".setOngoing(true)" in capture_service,
    "Version code and name are 0.2.6": 'VERSION_CODE:-206' in build_sh and 'VERSION_NAME:-0.2.6' in build_sh and 'else { "206" }' in build_ps1 and 'else { "0.2.6" }' in build_ps1,
}
for label, ok in checks.items():
    print(("PASS" if ok else "FAIL") + " - " + label)
if not all(checks.values()):
    raise SystemExit("MediaProjection feature validation failed")
print("PASS - Recent Apps Glass 0.2.6 MediaProjection feature invariants")
'''
(root / "scripts/check_mediaprojection_feature.py").write_text(check_script, encoding="utf-8")

print("Applied Android 10 MediaProjection support for Recent Apps Glass 0.2.6")

summary_replacement = r'''(Build.VERSION.SDK_INT < 21 ? "нужен Android 5.0+" : (accessibility ? (getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean("screenshots_enabled", Build.VERSION.SDK_INT >= 30) ? "включены, хранятся только на ТВ" : "выключены") : "нужна служба специальных возможностей"))'''
main, summary_count = re.subn(summary_pattern, lambda match: match.group(1) + summary_replacement, main)
if summary_count != 1:
    raise SystemExit(f"Expected one screenshot settings summary line, found {summary_count}")

main = main.replace(
    'boolean supported = Build.VERSION.SDK_INT >= 30 && accessibility;',
    'boolean supported = Build.VERSION.SDK_INT >= 21 && accessibility;')
old_button = '''            snapshotButton.setText(Build.VERSION.SDK_INT < 30
                    ? "Снимки экранов недоступны — нужен Android 11+"
                    : "Снимки экранов: " + (enabled ? "включены" : "выключены"));'''
new_button = '''            snapshotButton.setText(Build.VERSION.SDK_INT < 21
                    ? "Снимки недоступны — нужен Android 5.0+"
                    : "Снимки экранов: " + (enabled ? "выключить" : "включить")
                            + (Build.VERSION.SDK_INT < 30 ? " (Android 10)" : ""));'''
if old_button not in main:
    raise SystemExit("Could not locate Android 11-only settings button text")
main = main.replace(old_button, new_button, 1)

start = main.find("    private void toggleScreenshots() {")
if start < 0:
    raise SystemExit("Could not locate toggleScreenshots method")
brace = main.find("{", start)
depth = 0
end = None
for i in range(brace, len(main)):
    if main[i] == "{":
        depth += 1
    elif main[i] == "}":
        depth -= 1
        if depth == 0:
            end = i + 1
            break
if end is None:
    raise SystemExit("Could not parse toggleScreenshots method")
new_toggle = '''    private static final int REQUEST_MEDIA_PROJECTION = 526;

    private void toggleScreenshots() {
        if (Build.VERSION.SDK_INT < 21 || !isKeyServiceEnabled()) {
            Toast.makeText(this, "Для снимков нужны Android 5.0+ и включённая служба специальных возможностей",
                    Toast.LENGTH_LONG).show();
            return;
        }
        android.content.SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        boolean enabled = prefs.getBoolean("screenshots_enabled", Build.VERSION.SDK_INT >= 30);
        if (enabled) {
            prefs.edit().putBoolean("screenshots_enabled", false).apply();
            stopService(new Intent(this, AppMediaProjectionService.class));
            AppSnapshotStore.clearAll(this);
            refreshSettingsUi();
            return;
        }

        if (Build.VERSION.SDK_INT >= 30) {
            prefs.edit().putBoolean("screenshots_enabled", true).apply();
            refreshSettingsUi();
            Toast.makeText(this, "Снимки экранов включены", Toast.LENGTH_SHORT).show();
            return;
        }

        MediaProjectionManager manager =
                (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        if (manager == null) {
            Toast.makeText(this, "Служба захвата экрана недоступна на этом ТВ",
                    Toast.LENGTH_LONG).show();
            return;
        }
        startActivityForResult(manager.createScreenCaptureIntent(), REQUEST_MEDIA_PROJECTION);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQUEST_MEDIA_PROJECTION) return;

        if (resultCode == RESULT_OK && data != null) {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .putBoolean("screenshots_enabled", true).apply();
            Intent capture = new Intent(this, AppMediaProjectionService.class)
                    .putExtra(AppMediaProjectionService.EXTRA_RESULT_CODE, resultCode)
                    .putExtra(AppMediaProjectionService.EXTRA_RESULT_DATA, data);
            if (Build.VERSION.SDK_INT >= 26) {
                startForegroundService(capture);
            } else {
                startService(capture);
            }
            Toast.makeText(this, "Захват экрана включён", Toast.LENGTH_SHORT).show();
        } else {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .putBoolean("screenshots_enabled", false).apply();
            Toast.makeText(this, "Разрешение на захват экрана не предоставлено",
                    Toast.LENGTH_LONG).show();
        }
        refreshSettingsUi();
    }'''
main = main[:start] + new_toggle + main[end:]
activity.write_text(main, encoding="utf-8")

# Bump app version and CI invariant.
sh = build_sh.read_text(encoding="utf-8")
if 'VERSION_CODE:-205' not in sh or 'VERSION_NAME:-0.2.5' not in sh:
    raise SystemExit("Unexpected build.sh version before 0.2.6 bump")
sh = sh.replace('VERSION_CODE:-205', 'VERSION_CODE:-206', 1)
sh = sh.replace('VERSION_NAME:-0.2.5', 'VERSION_NAME:-0.2.6', 1)
build_sh.write_text(sh, encoding="utf-8")

ps = build_ps1.read_text(encoding="utf-8")
if 'else { "205" }' not in ps or 'else { "0.2.5" }' not in ps:
    raise SystemExit("Unexpected build.ps1 version before 0.2.6 bump")
ps = ps.replace('else { "205" }', 'else { "206" }', 1)
ps = ps.replace('else { "0.2.5" }', 'else { "0.2.6" }', 1)
build_ps1.write_text(ps, encoding="utf-8")

c = checker.read_text(encoding="utf-8")
old_check = '''if "VERSION_NAME:-0.2.5" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.5")'''
new_check = '''if "VERSION_NAME:-0.2.6" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.6")'''
if old_check not in c:
    raise SystemExit("Could not locate 0.2.5 version invariant")
c = c.replace(old_check, new_check, 1)
checker.write_text(c, encoding="utf-8")

r = readme.read_text(encoding="utf-8")
r = r.replace("# Recent Apps Glass 0.2.5", "# Recent Apps Glass 0.2.6", 1)
r = r.replace("## Что нового в 0.2.5", """## Что нового в 0.2.6

- Добавлена поддержка снимков экрана на Android 5.0–10 через MediaProjection.
- На Android 10 телевизор один раз запрашивает системное разрешение на захват экрана; во время работы отображается системное уведомление о захвате.
- Снимки остаются локальными, уменьшаются до ширины 480 px и сохраняются для активного приложения.
- Android 11+ продолжает использовать AccessibilityService.takeScreenshot() без MediaProjection.
- DRM/защищённые окна могут блокировать захват.

## Что нового в 0.2.5""", 1)
readme.write_text(r, encoding="utf-8")

(root / "CHANGES.md").write_text("""# Recent Apps Glass 0.2.6

- Added Android 5.0–10 screenshots using MediaProjection.
- Android 10 asks for the system screen-capture consent; a foreground-service notification remains visible while capture is active.
- Captures are downscaled and saved locally in app-private storage, tagged with the foreground package from AccessibilityService.
- Android 11+ retains the existing AccessibilityService.takeScreenshot() implementation.
- Secure/DRM windows may reject capture.
""", encoding="utf-8")

(root / "BUILD_STATUS.md").write_text("""# Build status — Recent Apps Glass 0.2.6

- Based on stable signed 0.2.5.
- Adds Android 10 MediaProjection foreground capture with explicit user consent.
- Android 11+ continues to use AccessibilityService screenshots.
- Requires static checks, Android compilation, stable signing and apksigner verification.
- Physical Android 10 TV verification remains pending.
""", encoding="utf-8")

# The 0.2.5 snapshot invariant script also checks the version; advance it for this build.
snapshot_check = root / "scripts/check_snapshot_feature.py"
if not snapshot_check.is_file():
    raise SystemExit("Missing generated snapshot feature checker")
sc = snapshot_check.read_text(encoding="utf-8")
sc = sc.replace('VERSION_CODE:-205', 'VERSION_CODE:-206')
sc = sc.replace('VERSION_NAME:-0.2.5', 'VERSION_NAME:-0.2.6')
sc = sc.replace('else { "205" }', 'else { "206" }')
sc = sc.replace('else { "0.2.5" }', 'else { "0.2.6" }')
sc = sc.replace('Version code and name are 0.2.5', 'Version code and name are 0.2.6')
snapshot_check.write_text(sc, encoding="utf-8")

check_script = r'''#!/usr/bin/env python3
from pathlib import Path

root = Path(__file__).resolve().parents[1]
activity = (root / "src/ru/pro100tehnika/recentapps/MainActivity.java").read_text(encoding="utf-8")
key_service = (root / "src/ru/pro100tehnika/recentapps/RecentAppsKeyService.java").read_text(encoding="utf-8")
capture_service = (root / "src/ru/pro100tehnika/recentapps/AppMediaProjectionService.java").read_text(encoding="utf-8")
manifest_path = next(p for p in root.rglob("AndroidManifest.xml") if "build" not in p.parts)
manifest = manifest_path.read_text(encoding="utf-8")
build_sh = (root / "build.sh").read_text(encoding="utf-8")
build_ps1 = (root / "build.ps1").read_text(encoding="utf-8")

checks = {
    "MediaProjection service declared": 'android:name=".AppMediaProjectionService"' in manifest,
    "Foreground service permission declared": "android.permission.FOREGROUND_SERVICE" in manifest,
    "MediaProjection foreground service type declared": 'android:foregroundServiceType="mediaProjection"' in manifest,
    "Android 10 consent intent requested": "createScreenCaptureIntent()" in activity,
    "Consent result passed to capture service": "EXTRA_RESULT_DATA" in activity and "REQUEST_MEDIA_PROJECTION" in activity,
    "Android 11+ keeps Accessibility screenshot path": "takeScreenshot(Display.DEFAULT_DISPLAY" in key_service,
    "Foreground package shared with capture service": 'putString("active_package", packageName)' in key_service,
    "MediaProjection virtual display mirrors screen": "VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR" in capture_service,
    "Capture loop throttled": "CAPTURE_INTERVAL_MS = 2500L" in capture_service,
    "Capture saved only to local snapshot store": "AppSnapshotStore.save(getApplicationContext()" in capture_service,
    "Foreground notification is ongoing": ".setOngoing(true)" in capture_service,
    "Version code and name are 0.2.6": 'VERSION_CODE:-206' in build_sh and 'VERSION_NAME:-0.2.6' in build_sh and 'else { "206" }' in build_ps1 and 'else { "0.2.6" }' in build_ps1,
}
for label, ok in checks.items():
    print(("PASS" if ok else "FAIL") + " - " + label)
if not all(checks.values()):
    raise SystemExit("MediaProjection feature validation failed")
print("PASS - Recent Apps Glass 0.2.6 MediaProjection feature invariants")
'''
(root / "scripts/check_mediaprojection_feature.py").write_text(check_script, encoding="utf-8")

print("Applied Android 10 MediaProjection support for Recent Apps Glass 0.2.6")
