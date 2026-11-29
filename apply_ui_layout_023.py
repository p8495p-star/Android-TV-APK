#!/usr/bin/env python3
"""Apply the compact, frameless Recent Apps Glass 0.2.3 layout."""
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

s = activity.read_text(encoding="utf-8")
start = s.index("    private void showRecents() {")
end = s.index("    private void showSettings() {", start)
new_method = """    private void showRecents() {
        settingsVisible = false;
        root = baseRoot();
        List<AppEntry> entries = loadRecentApps();
        currentEntries = entries;

        // Compact header; all dimensions in the recent-apps deck are reduced by ~50%.
        TextView title = text("Недавние приложения", 12, 0xF2FFFFFF, true);
        FrameLayout.LayoutParams titleLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.START);
        titleLp.leftMargin = dp(27);
        titleLp.topMargin = dp(14);
        root.addView(title, titleLp);
        addRamPill();

        int cardW = Math.max(dp(130), Math.round(getScreenWidth() * 0.21f));
        int cardH = Math.round(cardW * 9f / 16f);
        int cardTotalH = cardH + dp(31);
        int actionW = dp(75);

        // No outer deck frame: only individual app/action cards keep their glass outline.
        HorizontalScrollView scroll = new HorizontalScrollView(this);
        scroll.setHorizontalScrollBarEnabled(false);
        scroll.setOverScrollMode(View.OVER_SCROLL_NEVER);
        scroll.setClipChildren(false);
        scroll.setClipToPadding(false);
        scroll.setFillViewport(false);
        scroll.setBackgroundColor(Color.TRANSPARENT);
        scroll.setPadding(dp(8), dp(8), dp(8), dp(8));
        FrameLayout.LayoutParams scrollLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, cardTotalH + dp(16), Gravity.CENTER);
        scrollLp.leftMargin = dp(8);
        scrollLp.rightMargin = dp(8);
        root.addView(scroll, scrollLp);

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setClipChildren(false);
        row.setClipToPadding(false);
        scroll.addView(row, new HorizontalScrollView.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // Utility cards use the exact same outer height as each app card.
        View clearAllCard = buildClearAllCard(actionW, cardTotalH);
        LinearLayout.LayoutParams clearLp = new LinearLayout.LayoutParams(actionW, cardTotalH);
        clearLp.setMarginEnd(dp(9));
        row.addView(clearAllCard, clearLp);

        View firstAppCard = null;
        for (AppEntry entry : entries) {
            View card = buildCard(entry, cardW, cardH);
            if (firstAppCard == null) firstAppCard = card;
            LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(cardW, cardTotalH);
            cp.setMarginEnd(dp(9));
            row.addView(card, cp);
        }

        if (entries.isEmpty()) {
            TextView empty = text("Нет недавно открытых приложений", 9, 0xCCFFFFFF, true);
            empty.setGravity(Gravity.CENTER);
            empty.setMaxWidth(cardW);
            LinearLayout.LayoutParams emptyLp = new LinearLayout.LayoutParams(cardW, cardTotalH);
            emptyLp.setMarginEnd(dp(9));
            row.addView(empty, emptyLp);
        }

        View settingsCard = buildActionCard("Настройки", "⚙", actionW, cardTotalH,
                () -> showSettings());
        row.addView(settingsCard, new LinearLayout.LayoutParams(actionW, cardTotalH));

        TextView hint = text("OK — открыть     •     ↑ / ↓ — закрыть карточку     •     ← / → — выбор     •     ⚙ — настройки",
                8, 0xBFFFFFFF, false);
        hint.setGravity(Gravity.CENTER);
        hint.setPadding(dp(8), dp(5), dp(8), dp(5));
        hint.setBackground(glassBackground(0x30FFFFFF, dp(9)));
        FrameLayout.LayoutParams hintLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        hintLp.bottomMargin = dp(12);
        hintLp.leftMargin = dp(14);
        hintLp.rightMargin = dp(14);
        root.addView(hint, hintLp);

        setContentView(root);
        final View initialFocusCard = firstAppCard;
        root.post(() -> {
            if (initialFocusCard != null) initialFocusCard.requestFocus();
            else clearAllCard.requestFocus();
        });
    }

"""
s = s[:start] + new_method + s[end:]

s = s.replace('TextView pill = text(label, 12, Color.WHITE, true);',
              'TextView pill = text(label, 8, Color.WHITE, true);', 1)
s = s.replace('pill.setPadding(dp(16), dp(10), dp(16), dp(10));',
              'pill.setPadding(dp(8), dp(5), dp(8), dp(5));', 1)
s = s.replace('pill.setBackground(glassBackground(0x55FFFFFF, dp(22)));',
              'pill.setBackground(glassBackground(0x55FFFFFF, dp(11)));', 1)
s = s.replace('p.topMargin = dp(22);\n        p.rightMargin = dp(48);',
              'p.topMargin = dp(11);\n        p.rightMargin = dp(24);', 1)

replacements = [
    ('card.setPadding(dp(4), dp(8), dp(4), dp(8));', 'card.setPadding(dp(2), dp(4), dp(2), dp(4));'),
    ('glassBackground(0x35FFFFFF, dp(25))', 'glassBackground(0x35FFFFFF, dp(13))'),
    ('header.setPadding(dp(8), dp(2), dp(8), dp(8));', 'header.setPadding(dp(4), dp(1), dp(4), dp(4));'),
    ('new LinearLayout.LayoutParams(dp(28), dp(28))', 'new LinearLayout.LayoutParams(dp(14), dp(14))'),
    ('text(entry.label, 14, Color.WHITE, true)', 'text(entry.label, 8, Color.WHITE, true)'),
    ('nameLp.leftMargin = dp(10);', 'nameLp.leftMargin = dp(5);'),
    ('text("×  ↑/↓", 12, 0xEFFFFFFF, true)', 'text("×  ↑/↓", 8, 0xEFFFFFFF, true)'),
    ('closeHint.setPadding(dp(8), dp(5), dp(8), dp(5));', 'closeHint.setPadding(dp(4), dp(3), dp(4), dp(3));'),
    ('glassBackground(0x50FFFFFF, dp(12))', 'glassBackground(0x50FFFFFF, dp(6))'),
    ('outline.setRoundRect(0, 0, v.getWidth(), v.getHeight(), dp(20));', 'outline.setRoundRect(0, 0, v.getWidth(), v.getHeight(), dp(10));'),
    ('artFrame.setElevation(dp(9));', 'artFrame.setElevation(dp(4));'),
    ('new LinearLayout.LayoutParams(cardW - dp(24), cardH)', 'new LinearLayout.LayoutParams(cardW - dp(12), cardH)'),
    ('scaleX(focused ? 1.045f : 1f).scaleY(focused ? 1.045f : 1f)', 'scaleX(focused ? 1.022f : 1f).scaleY(focused ? 1.022f : 1f)'),
]
for old, new in replacements:
    if old not in s:
        raise SystemExit(f"Expected UI source fragment not found: {old}")
    s = s.replace(old, new, 1)

replacements = [
    ('card.setPadding(dp(10), dp(16), dp(10), dp(16));', 'card.setPadding(dp(5), dp(8), dp(5), dp(8));'),
    ('glassBackground(0x35FFFFFF, dp(26))', 'glassBackground(0x35FFFFFF, dp(13))'),
    ('text(symbol, 46, Color.WHITE, true)', 'text(symbol, 23, Color.WHITE, true)'),
    ('text(label, 13, Color.WHITE, true)', 'text(label, 8, Color.WHITE, true)'),
    ('scaleX(focused ? 1.06f : 1f).scaleY(focused ? 1.06f : 1f)', 'scaleX(focused ? 1.03f : 1f).scaleY(focused ? 1.03f : 1f)'),
]
for old, new in replacements:
    if old not in s:
        raise SystemExit(f"Expected action-card source fragment not found: {old}")
    s = s.replace(old, new, 1)
activity.write_text(s, encoding="utf-8")

sh = build_sh.read_text(encoding="utf-8")
sh = sh.replace('VERSION_CODE:-202', 'VERSION_CODE:-203')
sh = sh.replace('VERSION_NAME:-0.2.2', 'VERSION_NAME:-0.2.3')
if 'VERSION_NAME:-0.2.3' not in sh:
    raise SystemExit("Could not bump build.sh default version")
build_sh.write_text(sh, encoding="utf-8")

ps = build_ps1.read_text(encoding="utf-8")
ps = ps.replace('else { "202" }', 'else { "203" }')
ps = ps.replace('else { "0.2.2" }', 'else { "0.2.3" }')
build_ps1.write_text(ps, encoding="utf-8")

c = checker.read_text(encoding="utf-8")
c = c.replace('if "VERSION_NAME:-0.2.2" not in (root / "build.sh").read_text(encoding="utf-8"):\n    errors.append("Default app version must be 0.2.2")',
              'if "VERSION_NAME:-0.2.3" not in (root / "build.sh").read_text(encoding="utf-8"):\n    errors.append("Default app version must be 0.2.3")')
old_utility_check = '''if 'buildClearAllCard(actionW' not in activity_src or 'buildActionCard("Настройки"' not in activity_src:
    errors.append("Utility cards must be narrow, with Clear first and Settings last")'''
new_utility_check = '''if 'buildClearAllCard(actionW, cardTotalH)' not in activity_src or 'buildActionCard("Настройки", "⚙", actionW, cardTotalH' not in activity_src:
    errors.append("Utility cards must share app-card height, with Clear first and Settings last")
if 'int actionW = dp(75);' not in activity_src or 'getScreenWidth() * 0.21f' not in activity_src:
    errors.append("Recent-apps deck must use the half-size compact card scale")
if 'deckBg' in activity_src or 'deck.setBackground' in activity_src:
    errors.append("The large outer deck frame must be removed")
if 'int cardTotalH = cardH + dp(31);' not in activity_src:
    errors.append("App and utility card height must use the compact shared height")'''
if old_utility_check not in c:
    raise SystemExit("Could not locate utility-card static invariant")
c = c.replace(old_utility_check, new_utility_check, 1)
c = c.replace('print(" - Clear tile is first and Settings tile is last")',
              'print(" - Clear and Settings tiles share compact app-card height; outer deck frame removed")\nprint(" - Recent-apps card and utility layout scaled to approximately 50%")', 1)
checker.write_text(c, encoding="utf-8")

r = readme.read_text(encoding="utf-8")
r = r.replace("# Recent Apps Glass 0.2.2", "# Recent Apps Glass 0.2.3", 1)
r = r.replace("## Что нового в 0.2.2", """## Что нового в 0.2.3

- Убрана большая внешняя рамка вокруг всей ленты; стеклянные обводки остаются только у отдельных карточек.
- Карточки приложений, очистки и настроек уменьшены примерно вдвое; служебные плитки сохраняют ту же высоту, что и карточки приложений.
- Уменьшены внутренние отступы, значки, подписи, заголовок, индикатор ОЗУ и нижняя подсказка.

## Что нового в 0.2.2""", 1)
readme.write_text(r, encoding="utf-8")

(root / "CHANGES.md").write_text("""# Recent Apps Glass 0.2.3 changes

- Removed the large outer frame around the entire horizontal recent-apps deck; individual cards retain their glass outlines.
- Reduced app cards and utility tiles to approximately 50% of the previous width and height.
- Clear and Settings utility tiles use the same shared outer height as app cards.
- Reduced header, RAM pill, card chrome, symbols, labels, spacing, and bottom hint to match the compact layout.
- Preserved app ordering, UsageStats discovery, remote-key mapping, D-pad card dismissal, clear-all action, Settings, and GitHub updater.
""", encoding="utf-8")
(root / "BUILD_STATUS.md").write_text("""# Build status — Recent Apps Glass 0.2.3

- UI update based on the released 0.2.2 source.
- Removed the full-width outer deck frame; individual cards retain outlines and focus feedback.
- App cards, Clear tile and Settings tile are approximately 50% size; all three share the same card height.
- Main title, RAM indicator, labels, symbols, spacing and hint have been reduced for the compact TV layout.
- Static validation, Android 34 compilation, signing verification and device testing are required before release.
""", encoding="utf-8")
print("Applied compact frameless Recent Apps Glass 0.2.3 layout")
