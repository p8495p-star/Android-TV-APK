#!/usr/bin/env python3
"""Validate the pre-patched Recent Apps Glass 0.2.2 source archive."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
activity = root / "src/ru/pro100tehnika/recentapps/MainActivity.java"
checker = root / "scripts/check_project.py"
build_sh = root / "build.sh"
build_ps1 = root / "build.ps1"

for path in (activity, checker, build_sh, build_ps1):
    if not path.is_file():
        raise SystemExit(f"Required project file is missing: {path}")

src = activity.read_text(encoding="utf-8")
load_start = src.find("private List<AppEntry> loadRecentApps()")
load_end = src.find("private ResolveInfo resolveLaunchable", load_start)
if load_start < 0 or load_end < 0:
    raise SystemExit("Could not locate loadRecentApps() for verification")
loader = src[load_start:load_end]

checks = {
    "UsageStats recent-activity window": "RECENT_ACTIVITY_WINDOW_MS" in src,
    "Android 10+ last-visible timestamp": "getLastTimeVisible()" in loader,
    "last-used timestamp fallback": "getLastTimeUsed()" in loader,
    "24-hour cutoff applied": "lastActivity < recentCutoff" in loader,
    "not hard-filtered by inaccessible process enumeration": "getRunningAppProcesses" not in loader and "getRunningPackages()" not in loader,
    "correct empty-state message": "Нет недавно открытых приложений" in src,
    "arbitrary remote-key capture retained": "storeCapturedRemoteKey" in src,
    "Up/Down card dismissal retained": "KEYCODE_DPAD_UP" in src and "KEYCODE_DPAD_DOWN" in src,
    "GitHub updater retained": "releases/latest" in src and "Контрольная сумма APK не совпала" in src,
}
for name, passed in checks.items():
    print(("PASS" if passed else "FAIL") + " - " + name)
if not all(checks.values()):
    raise SystemExit("Recent Apps Glass 0.2.2 source validation failed")

for path in (build_sh, build_ps1):
    text = path.read_text(encoding="utf-8")
    if "0.2.2" not in text or "202" not in text:
        raise SystemExit(f"Build metadata is not version 0.2.2 in {path.name}")

print("Verified complete Recent Apps Glass 0.2.2 source; no duplicate patching required.")
