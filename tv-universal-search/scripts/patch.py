#!/usr/bin/env python3
"""Apply the Russian TV media-app discovery patch to the pinned tvOS Launcher source.

The patch is intentionally fail-closed: it aborts when upstream moves the expected
code, rather than silently producing a partially patched APK.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: patch.py <tvOS-Launcher-checkout>")

root = Path(sys.argv[1])
target = root / "src/com/techgenius/tvoslauncher/Search.java"
if not target.is_file():
    raise SystemExit(f"Search.java not found: {target}")

source = target.read_text(encoding="utf-8")

def replace_once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one {label} anchor, found {count}")
    source = source.replace(old, new, 1)

# Explicit package IDs already confirmed for the Android TV editions of these apps.
known_anchor = '''        {"com.android.vending", "Google Play", "market://search?q="}
    };'''
known_replacement = '''        {"com.android.vending", "Google Play", "market://search?q="},
        {"ru.kinopoisk.tv", "Кинопоиск", ""},
        {"tv.okko.androidtv", "Okko", ""}
    };'''
replace_once(known_anchor, known_replacement, "known-app list")

# Some TV apps deliberately do not export SearchManager providers or ACTION_SEARCH.
# Discover only the media apps requested for this build by their installed launcher label.
helper_anchor = '''    /** Returns ALL installed apps that expose search (known apps, SearchManager providers, ACTION_SEARCH activities). */
    static List<AppSearchEntry> discoverAllSearchableApps(Context c) {'''
helper_replacement = '''    /**
     * Returns true only for the media apps requested for the Russian TV build.
     * These apps may expose no query API; in that case they are shown as app shortcuts.
     */
    private static boolean isPriorityMediaSearchApp(String label) {
        String n = norm(label == null ? "" : label);
        return n.contains("кинопоиск")
                || n.contains("okko")
                || n.contains("lampa")
                || n.contains("лампа")
                || n.equals("lift")
                || n.startsWith("lift")
                || n.contains("seena")
                || n.contains("freezona")
                || n.contains("vkvideo")
                || (n.contains("vk") && n.contains("видео"))
                || n.contains("вквидео")
                || n.contains("youtube")
                || n.contains("ютуб");
    }

    /** Returns ALL installed apps that expose search (known apps, SearchManager providers, ACTION_SEARCH activities), plus requested media-app shortcuts. */
    static List<AppSearchEntry> discoverAllSearchableApps(Context c) {'''
replace_once(helper_anchor, helper_replacement, "media-app label helper")

# The insertion point is the unique end of discoverAllSearchableApps(), before the enabled-only view.
scan_anchor = '''        return out;
    }

    /** Returns only enabled searchable apps (respecting user toggles & smart default exclusions). */'''
scan_replacement = '''        // Include requested TV media apps even when they do not publish a public search API.
        // openAppSearch() first attempts ACTION_SEARCH and only then falls back to launching the app.
        try {
            String[] launcherCategories = {
                Intent.CATEGORY_LEANBACK_LAUNCHER,
                Intent.CATEGORY_LAUNCHER
            };
            for (String category : launcherCategories) {
                Intent launcherQuery = new Intent(Intent.ACTION_MAIN).addCategory(category);
                List<ResolveInfo> launcherApps = pm.queryIntentActivities(launcherQuery, 0);
                if (launcherApps == null) continue;
                for (ResolveInfo ri : launcherApps) {
                    if (ri == null || ri.activityInfo == null) continue;
                    String pkg = ri.activityInfo.packageName;
                    if (pkg == null || pkg.isEmpty() || seenPkgs.contains(pkg)
                            || pkg.equals(myPkg)) continue;
                    CharSequence appLabel = ri.loadLabel(pm);
                    String label = (appLabel != null && appLabel.length() > 0)
                            ? appLabel.toString() : resolveAppLabel(pm, pkg, pkg);
                    if (!isPriorityMediaSearchApp(label)) continue;

                    seenPkgs.add(pkg);
                    AppSearchEntry e = new AppSearchEntry();
                    e.pkg = pkg;
                    e.label = label;
                    e.deepLinkPrefix = "";
                    e.hasApi = false; // Shortcut only unless the app exposes a provider above.
                    e.enabled = isSearchAppEnabled(c, pkg);
                    out.add(e);
                }
            }
        } catch (Throwable ignored) { }

        return out;
    }

    /** Returns only enabled searchable apps (respecting user toggles & smart default exclusions). */'''
replace_once(scan_anchor, scan_replacement, "app discovery end")

target.write_text(source, encoding="utf-8")
print("Patched Search.java: Kinopoisk, Okko and dynamic Russian TV media-app shortcuts.")
