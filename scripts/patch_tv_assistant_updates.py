#!/usr/bin/env python3
"""Route app self-updates to the TV Assistant fork and offer them at app startup."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()


def replace_once(path: Path, pattern: str, replacement: str, label: str, *, flags: int = 0) -> None:
    source = path.read_text(encoding="utf-8")
    updated, count = re.subn(pattern, lambda _m: replacement, source, count=1, flags=flags)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one matching source block in {path}, found {count}")
    path.write_text(updated, encoding="utf-8")


app_update = ROOT / "lib/services/app_update.dart"
source = app_update.read_text(encoding="utf-8")
source, api_count = re.subn(
    r"(?m)^  static const _api =\s*\n\s*'https://api\.github\.com/repos/Meteoric-Potential-Unipessoal-Lda/tvcleanzer/releases/latest';$",
    "  static const _api =\n"
    "      'https://api.github.com/repos/p8495p-star/Android-TV-APK/releases?per_page=100';",
    source,
    count=1,
)
if api_count != 1:
    raise SystemExit("Could not switch AppUpdate API from upstream to the TV Assistant repository.")
source = source.replace(
    "req.headers.set('User-Agent', 'TV Assistant/$appVersion');",
    "req.headers.set('User-Agent', 'TV-Assistant/$appVersion');",
)
if "p8495p-star/Android-TV-APK/releases?per_page=100" not in source:
    raise SystemExit("TV Assistant release API URL is not present after patching.")

pick_method = r"""  /// Pick the highest non-prerelease TV Assistant APK from our fork's release list.
  /// Other projects' releases in the same repository are deliberately ignored.
  static (String, String)? pick(Object? releases, String current) {
    if (releases is! List) return null;
    (String, String)? best;
    for (final release in releases) {
      if (release is! Map || release['draft'] == true || release['prerelease'] == true) continue;
      final tag = (release['tag_name'] ?? '').toString();
      if (!tag.startsWith('tv-assistant-v')) continue;
      final assets = release['assets'];
      if (assets is! List) continue;
      for (final asset in assets) {
        if (asset is! Map) continue;
        final name = (asset['name'] ?? '').toString();
        final match = RegExp(r'^TV-Assistant-(\d+(?:\.\d+)+)\.apk$').firstMatch(name);
        if (match == null) continue;
        final version = match.group(1)!;
        if (tag != 'tv-assistant-v$version' || !newer(version, current)) continue;
        final url = Uri.tryParse((asset['browser_download_url'] ?? '').toString());
        if (url == null ||
            url.scheme != 'https' ||
            url.host != 'github.com' ||
            !url.path.startsWith('/p8495p-star/Android-TV-APK/releases/download/$tag/')) {
          continue;
        }
        if (best == null || newer(version, best.$1)) best = (version, url.toString());
      }
    }
    return best;
  }

"""
source, pick_count = re.subn(
    r"(?s)  /// From a GitHub release \(decoded JSON\):.*?\n  /// \[a\] is a later version than \[b\]",
    lambda _m: pick_method + "  /// [a] is a later version than [b]",
    source,
    count=1,
)
if pick_count != 1:
    raise SystemExit("Could not replace the original-release APK selector.")
app_update.write_text(source, encoding="utf-8")

home = ROOT / "lib/screens/home_screen.dart"
home_source = home.read_text(encoding="utf-8")
if "import 'dart:async';" not in home_source:
    home_source = home_source.replace(
        "import 'dart:io' show Platform;",
        "import 'dart:async';\nimport 'dart:io' show Platform;",
        1,
    )

class_anchor = """class _HomeScreenState extends ConsumerState<HomeScreen> {
  /// A newer APK on GitHub (Telegram builds for Android): (version, url).
  (String, String)? _update;
"""
class_replacement = """class _HomeScreenState extends ConsumerState<HomeScreen> {
  /// One automatic offer per app process; the next app launch checks again.
  static bool _startupUpdatePromptShown = false;

  /// A newer APK from the TV Assistant GitHub repository: (version, url).
  (String, String)? _update;
"""
if home_source.count(class_anchor) != 1:
    raise SystemExit("Could not locate HomeScreen update state.")
home_source = home_source.replace(class_anchor, class_replacement, 1)

init_old = """    AppUpdate.check().then((u) {
      if (u != null && mounted) setState(() => _update = u);
    });
"""
init_new = """    AppUpdate.check().then((u) {
      if (u == null || !mounted) return;
      setState(() => _update = u);
      if (!_startupUpdatePromptShown) {
        _startupUpdatePromptShown = true;
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) unawaited(_offerStartupUpdate(u));
        });
      }
    });
"""
if home_source.count(init_old) != 1:
    raise SystemExit("Could not locate automatic update check in HomeScreen.initState.")
home_source = home_source.replace(init_old, init_new, 1)

offer_method = """  Future<void> _offerStartupUpdate((String, String) update) async {
    if (!mounted) return;
    final download = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(tr('Вышла TV Assistant {0}', [update.$1])),
        content: Text(tr('Телефон скачает новую версию браузером: откройте файл и нажмите «Установить».')),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: Text(tr('Позже')),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            child: Text(tr('Обновить')),
          ),
        ],
      ),
    );
    if (download == true && mounted) await Support.open(update.$2);
  }

"""
build_anchor = """  @override
  Widget build(BuildContext context) {
    final state = ref.watch(discoveryProvider);
"""
if home_source.count(build_anchor) != 1:
    raise SystemExit("Could not locate HomeScreen.build insertion point.")
home_source = home_source.replace(build_anchor, offer_method + build_anchor, 1)
home.write_text(home_source, encoding="utf-8")

test = ROOT / "test/app_update_test.dart"
test_source = test.read_text(encoding="utf-8")
test_method = """  test('only the newest stable TV Assistant APK from our fork is selected', () {
    const url324 =
        'https://github.com/p8495p-star/Android-TV-APK/releases/download/tv-assistant-v1.3.324/TV-Assistant-1.3.324.apk';
    const url325 =
        'https://github.com/p8495p-star/Android-TV-APK/releases/download/tv-assistant-v1.3.325/TV-Assistant-1.3.325.apk';
    final releases = [
      {
        'tag_name': 'v0.2.6',
        'draft': false,
        'prerelease': false,
        'assets': [
          {'name': 'RecentAppsGlass.apk', 'browser_download_url': 'https://github.com/x/y.apk'},
        ],
      },
      {
        'tag_name': 'tv-assistant-v1.3.324',
        'draft': false,
        'prerelease': false,
        'assets': [
          {'name': 'TV-Assistant-1.3.324.apk', 'browser_download_url': url324},
        ],
      },
      {
        'tag_name': 'tv-assistant-v1.3.325',
        'draft': false,
        'prerelease': false,
        'assets': [
          {'name': 'TV-Assistant-1.3.325.apk', 'browser_download_url': url325},
        ],
      },
      {
        'tag_name': 'tv-assistant-v1.3.326',
        'draft': false,
        'prerelease': true,
        'assets': [
          {
            'name': 'TV-Assistant-1.3.326.apk',
            'browser_download_url':
                'https://github.com/p8495p-star/Android-TV-APK/releases/download/tv-assistant-v1.3.326/TV-Assistant-1.3.326.apk',
          },
        ],
      },
      {
        'tag_name': 'tv-assistant-v9.9.9',
        'draft': false,
        'prerelease': false,
        'assets': [
          {'name': 'TV-Assistant-9.9.9.apk', 'browser_download_url': 'https://example.com/app.apk'},
        ],
      },
    ];
    expect(AppUpdate.pick(releases, '1.3.324'), ('1.3.325', url325));
    expect(AppUpdate.pick(releases, '1.3.325'), isNull);
    expect(AppUpdate.pick([], '1.3.324'), isNull);
    expect(AppUpdate.pick(null, '1.3.324'), isNull);
  });
"""
test_source, test_count = re.subn(
    r"(?s)  test\('the release APK is picked, other files are not'.*?\n  \}\);",
    lambda _m: test_method.rstrip(),
    test_source,
    count=1,
)
if test_count != 1:
    raise SystemExit("Could not replace the old upstream-release test with fork-release coverage.")
test.write_text(test_source, encoding="utf-8")

# Fail closed if a future upstream change reintroduces the original auto-update endpoint/name.
final_update = app_update.read_text(encoding="utf-8")
if "Meteoric-Potential-Unipessoal-Lda/tvcleanzer/releases/latest" in final_update:
    raise SystemExit("Original upstream release endpoint is still present.")
if "TV-Assistant-" not in final_update or "p8495p-star/Android-TV-APK" not in final_update:
    raise SystemExit("TV Assistant release selection is incomplete.")
if "_offerStartupUpdate(u)" not in home.read_text(encoding="utf-8"):
    raise SystemExit("Automatic startup update prompt is not wired.")

print("TV Assistant updater now reads stable APK releases from p8495p-star/Android-TV-APK.")
print("A startup dialog offers the new APK; the existing Home screen banner and manual check remain available.")
