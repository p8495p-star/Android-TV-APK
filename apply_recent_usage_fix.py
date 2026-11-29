#!/usr/bin/env python3
"""Apply the Android TV UsageStats recent-app discovery fix and bump to 0.2.2."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
activity = root / "src/ru/pro100tehnika/recentapps/MainActivity.java"
check = root / "scripts/check_project.py"
build_sh = root / "build.sh"
build_ps1 = root / "build.ps1"
readme = root / "README.md"

s = activity.read_text(encoding="utf-8")
s = s.replace("import java.util.HashSet;\\n", "")
s = s.replace("import java.util.Set;\\n", "")

old_constant = "    private static final long LOOKBACK_MS = 7L * 24L * 60L * 60L * 1000L;\\n"
new_constant = old_constant + (
    "    // Keep the switcher focused on apps the user actually saw recently.\\n"
    "    private static final long RECENT_ACTIVITY_WINDOW_MS = 24L * 60L * 60L * 1000L;\\n"
)
if s.count(old_constant) != 1:
    raise SystemExit("Expected the existing UsageStats lookback constant exactly once")
s = s.replace(old_constant, new_constant, 1)

if s.count("Нет приложений с активными процессами") != 1:
    raise SystemExit("Expected old empty-state label exactly once")
s = s.replace("Нет приложений с активными процессами", "Нет недавно открытых приложений", 1)

start = s.index("    private List<AppEntry> loadRecentApps() {")
end = s.index("    private ResolveInfo resolveLaunchable(PackageManager pm, String pkg) {", start)
new_method = """    private List<AppEntry> loadRecentApps() {
        List<AppEntry> result = new ArrayList<>();
        UsageStatsManager usage = (UsageStatsManager) getSystemService(USAGE_STATS_SERVICE);
        if (usage == null) return result;

        long now = System.currentTimeMillis();
        long recentCutoff = now - RECENT_ACTIVITY_WINDOW_MS;
        List<UsageStats> stats;
        try {
            // Android TV may not disclose other packages through
            // ActivityManager.getRunningAppProcesses() to an ordinary application.
            // Do not use that restricted process list as a hard filter. UsageStats
            // provides the last activity-use/visibility timestamps instead.
            stats = usage.queryUsageStats(UsageStatsManager.INTERVAL_DAILY, now - LOOKBACK_MS, now);
        } catch (Exception e) {
            return result;
        }
        if (stats == null || stats.isEmpty()) return result;

        Map<String, Long> latestByPackage = new HashMap<>();
        for (UsageStats item : stats) {
            String pkg = item.getPackageName();
            if (pkg == null || pkg.isEmpty() || pkg.equals(getPackageName())) continue;

            long lastActivity = item.getLastTimeUsed();
            if (Build.VERSION.SDK_INT >= 29) {
                try {
                    lastActivity = Math.max(lastActivity, item.getLastTimeVisible());
                } catch (Exception ignored) { }
            }
            // Keep recent app tasks for 24 hours; exclude stale usage history and
            // ignore invalid future timestamps caused by clock/firmware anomalies.
            if (lastActivity < recentCutoff || lastActivity > now + 120_000L) continue;

            Long previous = latestByPackage.get(pkg);
            if (previous == null || lastActivity > previous) {
                latestByPackage.put(pkg, lastActivity);
            }
        }

        List<Map.Entry<String, Long>> ordered = new ArrayList<>(latestByPackage.entrySet());
        Collections.sort(ordered, (a, b) -> Long.compare(b.getValue(), a.getValue()));
        PackageManager pm = getPackageManager();
        for (Map.Entry<String, Long> row : ordered) {
            String pkg = row.getKey();
            if (result.size() >= MAX_RECENTS) break;
            long dismissedCutoff = getSharedPreferences(PREFS, MODE_PRIVATE)
                    .getLong("dismissed_" + pkg, 0L);
            if (row.getValue() <= dismissedCutoff || isSystemNoise(pkg)) continue;

            ResolveInfo resolved = resolveLaunchable(pm, pkg);
            if (resolved == null || resolved.activityInfo == null) continue;
            ActivityInfo ai = resolved.activityInfo;
            Intent launch = pm.getLeanbackLaunchIntentForPackage(pkg);
            if (launch == null) launch = pm.getLaunchIntentForPackage(pkg);
            if (launch == null) {
                launch = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LEANBACK_LAUNCHER)
                        .setComponent(new ComponentName(pkg, ai.name));
            }
            try {
                String label = String.valueOf(resolved.loadLabel(pm));
                Drawable icon = resolved.loadIcon(pm);
                Drawable banner = ai.loadBanner(pm);
                if (banner == null && ai.applicationInfo != null) banner = ai.applicationInfo.loadBanner(pm);
                result.add(new AppEntry(pkg, label, row.getValue(), launch, icon, banner));
            } catch (Exception ignored) { }
        }
        return result;
    }

"""
s = s[:start] + new_method + s[end:]
activity.write_text(s, encoding="utf-8")

c = check.read_text(encoding="utf-8")
old_version_check = '''if "VERSION_NAME:-0.2.1" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.1")'''
new_version_check = '''if "VERSION_NAME:-0.2.2" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.2")'''
if c.count(old_version_check) != 1:
    raise SystemExit("Expected version invariant in static checker")
c = c.replace(old_version_check, new_version_check, 1)

old_running_check = '''if "getRunningAppProcesses" not in activity_src:
    errors.append("Recent-app list must be filtered by live processes")'''
new_running_check = '''if "RECENT_ACTIVITY_WINDOW_MS" not in activity_src or "getLastTimeVisible()" not in activity_src:
    errors.append("Recent-app list must use recent activity visibility timestamps")
if "manager.getRunningAppProcesses()" in activity_src:
    errors.append("Restricted process enumeration must not hard-filter Android TV recents")'''
if c.count(old_running_check) != 1:
    raise SystemExit("Expected old process-list invariant in static checker")
c = c.replace(old_running_check, new_running_check, 1)

old_cached_check = '''if "process.importance >= 400" not in activity_src:
    errors.append("Cached processes must not be shown as running apps")'''
new_cached_check = '''if "lastActivity < recentCutoff" not in activity_src:
    errors.append("Usage history must be limited to the recent activity window")'''
if c.count(old_cached_check) != 1:
    raise SystemExit("Expected cached-process invariant in static checker")
c = c.replace(old_cached_check, new_cached_check, 1)
c = c.replace(
    'print(" - Recent apps are filtered by live process list")',
    'print(" - Recent apps use last-used/last-visible UsageStats within a 24-hour window")',
    1
)
c = c.replace(
    'print(" - Cached-only processes are excluded")',
    'print(" - Android TV process-list restrictions do not hide all recent apps")',
    1
)
check.write_text(c, encoding="utf-8")

sh = build_sh.read_text(encoding="utf-8")
sh = sh.replace("VERSION_CODE:-201", "VERSION_CODE:-202")
sh = sh.replace("VERSION_NAME:-0.2.1", "VERSION_NAME:-0.2.2")
build_sh.write_text(sh, encoding="utf-8")

ps = build_ps1.read_text(encoding="utf-8")
ps = ps.replace('else { "201" }', 'else { "202" }')
ps = ps.replace('else { "0.2.1" }', 'else { "0.2.2" }')
build_ps1.write_text(ps, encoding="utf-8")

r = readme.read_text(encoding="utf-8")
r = r.replace("# Recent Apps Glass 0.2.1", "# Recent Apps Glass 0.2.2", 1)
r = r.replace(
    "## Что нового в 0.2.1",
    """## Что нового в 0.2.2

- Исправлено пустое окно на Android TV: getRunningAppProcesses() больше не используется как обязательный фильтр чужих приложений.
- Недавние приложения определяются по UsageStatsManager, с учётом getLastTimeVisible() на Android 10+ и getLastTimeUsed().
- История ограничена последними 24 часами, поэтому список не превращается в перечень всех установленных или давно использованных приложений.
- Пустое состояние теперь называется «Нет недавно открытых приложений».

## Изменения 0.2.1""",
    1
)
r = r.replace(
    "- Список пересекает UsageStats с процессами, которые Android сообщает как запущенные. Это исключает старые записи об использовании, если процесса уже нет.",
    "- Список строится по UsageStats: используется время последней активности/видимости приложения в пределах 24 часов. Жёсткого фильтра по getRunningAppProcesses() нет, поскольку Android TV может не отдавать обычному приложению процессы других пакетов."
)
r = r.replace(
    "- Список активных процессов ограничивается тем, что Android предоставляет обычному приложению через ActivityManager.getRunningAppProcesses(). На отдельных прошивках Android TV производитель может скрывать чужие процессы; в таком случае список может оказаться неполным или пустым.",
    "- Android не предоставляет обычному приложению универсальный доступ к полному системному списку задач. Переключатель показывает недавно использованные/видимые приложения по UsageStats за последние 24 часа; это не всегда совпадает со всеми задачами системного Recents."
)
r = r.replace("Recent Apps Glass 0.2.1", "Recent Apps Glass 0.2.2")
readme.write_text(r, encoding="utf-8")

(root / "CHANGES.md").write_text("""# Recent Apps Glass 0.2.2 changes

- Fixed the empty recent-app list on Android TV devices that hide other applications from ActivityManager.getRunningAppProcesses().
- Switched app discovery to UsageStatsManager activity timestamps. Android 10+ uses getLastTimeVisible() together with getLastTimeUsed().
- Limited visible history to apps actually used/visible within the last 24 hours, rather than intersecting with an unreliable process list.
- Changed the empty-state message to describe recent apps, not running processes.
- Kept app ordering, manual card dismissal, key mapping, D-pad controls, and the updater intact.
""", encoding="utf-8")

(root / "BUILD_STATUS.md").write_text("""# Build status — Recent Apps Glass 0.2.2

- Root cause corrected: Android TV may not disclose other applications through ActivityManager.getRunningAppProcesses() to this ordinary app.
- The recent-app list now uses UsageStatsManager timestamps and the Android 10+ getLastTimeVisible() signal; app entries are limited to a 24-hour activity window.
- Static source checks and shell syntax are required before cloud compilation.
- Android 34 compile, DEX conversion and APK signature verification are pending for this version.
- Device testing is required to confirm the TV firmware returns usable UsageStats after Usage Access is enabled.
""", encoding="utf-8")

print("Applied Recent Apps Glass 0.2.2 UsageStats discovery patch")
