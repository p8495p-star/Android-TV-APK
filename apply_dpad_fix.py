#!/usr/bin/env python3
"""Apply the tested D-pad navigation correction to RecentAppsGlass."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
activity = root / "src/ru/pro100tehnika/recentapps/MainActivity.java"
readme = root / "README.md"
check = root / "scripts/check_project.py"
s = activity.read_text(encoding="utf-8")

replacements = [
('''        TextView grant = actionButton("Открыть настройки доступа");
        LinearLayout.LayoutParams grantLp = wrap();''',
'''        TextView grant = actionButton("Открыть настройки доступа");
        grant.setId(View.generateViewId());
        LinearLayout.LayoutParams grantLp = wrap();'''),
('''        TextView accessibility = actionButton("Включить кнопку Prime Video");
        LinearLayout.LayoutParams accessLp = wrap();''',
'''        TextView accessibility = actionButton("Включить кнопку Prime Video");
        accessibility.setId(View.generateViewId());
        grant.setNextFocusDownId(accessibility.getId());
        accessibility.setNextFocusUpId(grant.getId());
        LinearLayout.LayoutParams accessLp = wrap();'''),
('''        root.addView(panel, p);
        setContentView(root);
    }

    private void showRecents() {''',
'''        root.addView(panel, p);
        setContentView(root);
        root.post(() -> grant.requestFocus());
    }

    private void showRecents() {'''),
('''        TextView remoteSetup = text(isKeyServiceEnabled() ? "Кнопка Prime Video: включена" : "Настроить кнопку Prime Video",
                12, isKeyServiceEnabled() ? 0xBFFFFFFF : 0xC7D3FF, true);
        remoteSetup.setFocusable(true);
        remoteSetup.setClickable(true);
        remoteSetup.setPadding(dp(12), dp(8), dp(12), dp(8));
        remoteSetup.setBackground(glassBackground(0x35FFFFFF, dp(16)));''',
'''        TextView remoteSetup = text(isKeyServiceEnabled() ? "Кнопка Prime Video: включена" : "Настроить кнопку Prime Video",
                12, isKeyServiceEnabled() ? 0xBFFFFFFF : 0xC7D3FF, true);
        remoteSetup.setId(View.generateViewId());
        remoteSetup.setFocusable(true);
        remoteSetup.setClickable(true);
        remoteSetup.setPadding(dp(12), dp(8), dp(12), dp(8));
        GradientDrawable remoteBg = glassBackground(0x35FFFFFF, dp(16));
        remoteSetup.setBackground(remoteBg);
        remoteSetup.setOnFocusChangeListener((v, focused) -> {
            remoteBg.setStroke(dp(focused ? 2 : 1), focused ? 0xF2FFFFFF : 0x45FFFFFF);
            remoteBg.setColor(focused ? 0x66FFFFFF : 0x35FFFFFF);
            v.animate().scaleX(focused ? 1.05f : 1f).scaleY(focused ? 1.05f : 1f)
                    .setDuration(150).start();
        });'''),
('''            for (AppEntry entry : entries) {
                View card = buildCard(entry, cardW, cardH);
                LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(
                        cardW, ViewGroup.LayoutParams.WRAP_CONTENT);
                cp.setMarginEnd(-dp(18));
                row.addView(card, cp);
            }
            row.addView(buildClearAllCard(cardW));''',
'''            View firstCard = null;
            for (AppEntry entry : entries) {
                View card = buildCard(entry, cardW, cardH);
                card.setNextFocusUpId(remoteSetup.getId());
                if (firstCard == null) firstCard = card;
                LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(
                        cardW, ViewGroup.LayoutParams.WRAP_CONTENT);
                cp.setMarginEnd(-dp(18));
                row.addView(card, cp);
            }
            if (firstCard != null) remoteSetup.setNextFocusDownId(firstCard.getId());
            View clearAllCard = buildClearAllCard(cardW);
            clearAllCard.setId(View.generateViewId());
            clearAllCard.setNextFocusUpId(remoteSetup.getId());
            row.addView(clearAllCard);'''),
('''        TextView hint = text("OK — открыть     •     удерживать OK или нажать ↑ — убрать карточку     •     Назад — закрыть",
                12, 0xAFFFFFFF, false);
        hint.setGravity(Gravity.CENTER);''',
'''        TextView hint = text("OK — открыть     •     удерживать OK — убрать карточку     •     Назад / OK здесь — закрыть",
                12, 0xAFFFFFFF, false);
        hint.setId(View.generateViewId());
        hint.setFocusable(true);
        hint.setClickable(true);
        hint.setPadding(dp(16), dp(8), dp(16), dp(8));
        GradientDrawable hintBg = glassBackground(0x22FFFFFF, dp(16));
        hint.setBackground(hintBg);
        hint.setOnFocusChangeListener((v, focused) -> {
            hintBg.setStroke(dp(focused ? 2 : 1), focused ? 0xF2FFFFFF : 0x45FFFFFF);
            hintBg.setColor(focused ? 0x55FFFFFF : 0x22FFFFFF);
            v.animate().scaleX(focused ? 1.03f : 1f).scaleY(focused ? 1.03f : 1f)
                    .setDuration(150).start();
        });
        hint.setOnClickListener(v -> finish());'''),
('''        root.addView(hint, hintLp);

        setContentView(root);
        if (!entries.isEmpty()) {
            root.post(() -> {
                View first = findFirstCard(root);
                if (first != null) first.requestFocus();
            });
        }''',
'''        root.addView(hint, hintLp);

        View horizontal = findHorizontalScroller(root);
        if (horizontal instanceof HorizontalScrollView) {
            ViewGroup rowView = (ViewGroup) ((HorizontalScrollView) horizontal).getChildAt(0);
            for (int i = 0; i < rowView.getChildCount(); i++) {
                rowView.getChildAt(i).setNextFocusDownId(hint.getId());
            }
            if (rowView.getChildCount() > 0) {
                hint.setNextFocusUpId(rowView.getChildAt(rowView.getChildCount() - 1).getId());
            }
        } else {
            hint.setNextFocusUpId(remoteSetup.getId());
        }

        setContentView(root);
        if (!entries.isEmpty()) {
            root.post(() -> {
                View first = findFirstCard(root);
                if (first != null) first.requestFocus();
            });
        } else {
            root.post(() -> remoteSetup.requestFocus());
        }'''),
('''    private View findFirstCard(View view) {''',
'''    private View findHorizontalScroller(View view) {
        if (view instanceof HorizontalScrollView) return view;
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                View result = findHorizontalScroller(group.getChildAt(i));
                if (result != null) return result;
            }
        }
        return null;
    }

    private View findFirstCard(View view) {'''),
('''        FrameLayout frame = new FrameLayout(this);
        frame.setFocusable(true);
        frame.setFocusableInTouchMode(true);''',
'''        FrameLayout frame = new FrameLayout(this);
        frame.setFocusable(false);
        frame.setFocusableInTouchMode(false);'''),
('''    private View buildCard(AppEntry entry, int cardW, int cardH) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);''',
'''    private View buildCard(AppEntry entry, int cardW, int cardH) {
        LinearLayout card = new LinearLayout(this);
        card.setId(View.generateViewId());
        card.setOrientation(LinearLayout.VERTICAL);'''),
('''        card.setOnKeyListener((v, keyCode, event) -> {
            if (event.getAction() == KeyEvent.ACTION_DOWN && keyCode == KeyEvent.KEYCODE_DPAD_UP) {
                removeEntry(entry, card);
                return true;
            }
            return false;
        });
        return card;''',
'''        // DPAD_UP navigates; only long-press OK removes a card.
        return card;''')
]

for index, (old, new) in enumerate(replacements, 1):
    count = s.count(old)
    if count != 1:
        raise SystemExit(f"Replacement {index}: expected one match, found {count}")
    s = s.replace(old, new, 1)

# The root focusability workaround makes explicit focus targets reliable.
if "import android.view.KeyEvent;" in s:
    s = s.replace("import android.view.KeyEvent;\n", "", 1)
activity.write_text(s, encoding="utf-8")

r = readme.read_text(encoding="utf-8")
r = r.replace(
    "- Управление пультом: OK — открыть; долгое OK или кнопка ↑ — убрать карточку; ←/→ — перемещение; Back — закрыть переключатель.",
    "- Управление пультом: OK — открыть; долгое OK — убрать карточку; ←/→ — перемещение; ↑ — перейти к настройке кнопки; ↓ — перейти к нижнему действию; Back — закрыть переключатель.")
r = r.replace(
    "- «Очистить список» — убрать все карточки одним действием.",
    "- «Очистить список» — убрать все карточки одним действием. Клавиши ↑/↓ перемещают фокус по вертикальным элементам, не удаляя приложения.")
r = r.replace(
    "2. Первый запуск: открыть «Открыть настройки доступа» и разрешить **доступ к истории использования** для приложения.",
    "2. Первый запуск: фокус должен стоять на «Открыть настройки доступа»; нажать OK и разрешить **доступ к истории использования** для приложения. Между двумя кнопками настройки можно перемещаться ↑/↓.")
readme.write_text(r, encoding="utf-8")

c = check.read_text(encoding="utf-8")
needle = '''if "KeyEvent.KEYCODE_BUTTON_7" not in key_src:
    errors.append("Prime Video trigger KEYCODE_BUTTON_7 was not found")
'''
if "activity_src = activity.read_text" not in c:
    if needle not in c:
        raise SystemExit("Cannot add D-pad regression checks")
    c = c.replace(needle, needle + '''
activity_src = activity.read_text(encoding="utf-8") if activity.exists() else ""
if "root.post(() -> grant.requestFocus())" not in activity_src:
    errors.append("Permission screen must request initial focus")
if "frame.setFocusable(false)" not in activity_src:
    errors.append("Root container must not steal focus")
if "setNextFocusDownId(hint.getId())" not in activity_src:
    errors.append("Explicit downward focus targets are missing")
if "card.setOnKeyListener" in activity_src:
    errors.append("D-pad keys must not be destructive")
''', 1)
    c = c.replace(
        'print(" - Prime Video trigger KEYCODE_BUTTON_7 present")',
        'print(" - Prime Video trigger KEYCODE_BUTTON_7 present")\nprint(" - D-pad focus links are explicit and non-destructive")',
        1)
    check.write_text(c, encoding="utf-8")

print("D-pad focus fix applied")
