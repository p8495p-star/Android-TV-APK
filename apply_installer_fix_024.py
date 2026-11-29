#!/usr/bin/env python3
"""Fix PackageInstaller stream lifetime and bump Recent Apps Glass to 0.2.4."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
activity = root / "src/ru/pro100tehnika/recentapps/MainActivity.java"
checker = root / "scripts/check_project.py"
build_sh = root / "build.sh"
build_ps1 = root / "build.ps1"
readme = root / "README.md"

for p in (activity, checker, build_sh, build_ps1, readme):
    if not p.is_file():
        raise SystemExit(f"Missing required project file: {p}")

source = activity.read_text(encoding="utf-8")
start_marker = "            try (PackageInstaller.Session session = installer.openSession(sessionId);"
end_marker = "        } catch (Exception e) {"
start = source.find(start_marker)
if start < 0 or source.find(start_marker, start + 1) >= 0:
    raise SystemExit("Expected exactly one PackageInstaller session block")
end = source.find(end_marker, start)
if end < 0:
    raise SystemExit("Could not find end of installUpdate try block")
old_block = source[start:end]
if "session.commit(callback.getIntentSender());" not in old_block:
    raise SystemExit("PackageInstaller commit call not found in expected block")
if "session.fsync(output);" not in old_block:
    raise SystemExit("PackageInstaller fsync call not found in expected block")

new_block = """            try (PackageInstaller.Session session = installer.openSession(sessionId)) {
                // PackageInstaller rejects commit while any session write stream is still open.
                try (InputStream input = new FileInputStream(apk);
                     OutputStream output = session.openWrite("base.apk", 0, apk.length())) {
                    byte[] buffer = new byte[16384];
                    int read;
                    while ((read = input.read(buffer)) != -1) output.write(buffer, 0, read);
                    session.fsync(output);
                }

                Intent status = new Intent(this, UpdateInstallReceiver.class)
                        .setAction(UpdateInstallReceiver.ACTION_INSTALL_STATUS);
                int flags = PendingIntent.FLAG_UPDATE_CURRENT;
                if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
                PendingIntent callback = PendingIntent.getBroadcast(this, sessionId, status, flags);
                // Both APK input and session output streams are closed before commit.
                session.commit(callback.getIntentSender());
            }
"""
source = source[:start] + new_block + source[end:]
activity.write_text(source, encoding="utf-8")

sh = build_sh.read_text(encoding="utf-8")
sh = sh.replace('VERSION_CODE:-203', 'VERSION_CODE:-204')
sh = sh.replace('VERSION_NAME:-0.2.3', 'VERSION_NAME:-0.2.4')
if 'VERSION_NAME:-0.2.4' not in sh:
    raise SystemExit("Could not bump build.sh default version")
build_sh.write_text(sh, encoding="utf-8")

ps = build_ps1.read_text(encoding="utf-8")
ps = ps.replace('else { "203" }', 'else { "204" }')
ps = ps.replace('else { "0.2.3" }', 'else { "0.2.4" }')
build_ps1.write_text(ps, encoding="utf-8")

c = checker.read_text(encoding="utf-8")
old_check = '''if "VERSION_NAME:-0.2.3" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.3")'''
new_check = '''if "VERSION_NAME:-0.2.4" not in (root / "build.sh").read_text(encoding="utf-8"):
    errors.append("Default app version must be 0.2.4")'''
if old_check not in c:
    raise SystemExit("Could not locate expected project version invariant")
c = c.replace(old_check, new_check, 1)
checker.write_text(c, encoding="utf-8")

r = readme.read_text(encoding="utf-8")
r = r.replace("# Recent Apps Glass 0.2.3", "# Recent Apps Glass 0.2.4", 1)
r = r.replace("## Что нового в 0.2.3", """## Что нового в 0.2.4

- Исправлена установка обновления: все файловые потоки закрываются до вызова PackageInstaller.Session.commit().
- Устранена ошибка PackageInstaller «Files still open» при установке обновления из приложения.

## Что нового в 0.2.3""", 1)
readme.write_text(r, encoding="utf-8")

(root / "CHANGES.md").write_text("""# Recent Apps Glass 0.2.4 changes

- Fixed in-app update installation: APK input and PackageInstaller output streams are closed before Session.commit().
- Kept the compact, frameless 0.2.3 TV layout and all existing remote-key behavior.
""", encoding="utf-8")
(root / "BUILD_STATUS.md").write_text("""# Build status — Recent Apps Glass 0.2.4

- Based on the verified compact frameless 0.2.3 UI.
- PackageInstaller stream lifetime fixed: both APK input and session output are closed before commit.
- Static validation, Android compilation, stable signing and apksigner verification are required in CI.
- Physical Android TV installation/update testing remains pending.
""", encoding="utf-8")
print("Applied PackageInstaller stream-lifetime fix and version 0.2.4")
