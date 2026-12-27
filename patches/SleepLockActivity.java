package com.p8495pstar.tvassistant.launcher;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.KeyEvent;
import android.widget.LinearLayout;
import android.widget.TextView;

public final class SleepLockActivity extends Activity {
    static volatile boolean up;
    private static volatile long lastShowAt;
    private final StringBuilder entered = new StringBuilder(4);
    private TextView dots;
    private TextView message;
    private boolean built;

    static void show(Context context, String reason) {
        if (context == null || !new Prefs(context).sleepLockActive() || up) return;
        long now = SystemClock.elapsedRealtime();
        if (now - lastShowAt < 500) return;
        lastShowAt = now;
        try {
            Intent i = new Intent(context, SleepLockActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            context.startActivity(i);
            HomeKeyService.log("sleep lock: PIN screen requested (" + reason + ")");
        } catch (Throwable t) {
            HomeKeyService.log("sleep lock: could not show PIN screen: " + t);
        }
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (!new Prefs(this).sleepLockActive()) {
            finish();
            return;
        }
        build();
    }

    @Override protected void onResume() {
        super.onResume();
        if (!new Prefs(this).sleepLockActive()) {
            finish();
            return;
        }
        up = true;
        if (!built) build();
    }

    @Override protected void onPause() {
        up = false;
        super.onPause();
    }

    @Override protected void onDestroy() {
        up = false;
        super.onDestroy();
    }

    private void build() {
        built = true;
        Skin skin = new Prefs(this).skin();
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setPadding(Ui.dp(this, 24), Ui.dp(this, 12), Ui.dp(this, 24), Ui.dp(this, 12));
        root.setBackgroundColor(0xFF080B13);

        TextView title = Ui.text(this, 31, Color.WHITE, "sans-serif-medium");
        title.setGravity(Gravity.CENTER);
        title.setText(T.t("Телевизор заблокирован"));
        root.addView(title, new LinearLayout.LayoutParams(-1, -2));

        TextView hint = Ui.text(this, 16, 0xBFFFFFFF, "sans-serif");
        hint.setGravity(Gravity.CENTER);
        hint.setText(T.t("Введите 4-значный код, чтобы продолжить"));
        LinearLayout.LayoutParams hp = new LinearLayout.LayoutParams(-1, -2);
        hp.topMargin = Ui.dp(this, 8);
        root.addView(hint, hp);

        dots = Ui.text(this, 30, skin.accent, "sans-serif-medium");
        dots.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams dp = new LinearLayout.LayoutParams(-1, -2);
        dp.topMargin = Ui.dp(this, 12);
        root.addView(dots, dp);
        updateDots();

        message = Ui.text(this, 14, 0xBFFFFFFF, "sans-serif");
        message.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams mp = new LinearLayout.LayoutParams(-1, -2);
        mp.topMargin = Ui.dp(this, 6);
        mp.bottomMargin = Ui.dp(this, 8);
        root.addView(message, mp);
        message.setText(T.t("Выберите цифры стрелками и нажимайте OK"));

        String[][] keys = {
                {"1", "2", "3"},
                {"4", "5", "6"},
                {"7", "8", "9"},
                {T.t("Удалить"), "0", T.t("Ввод")}
        };
        for (String[] rowKeys : keys) {
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER);
            for (String label : rowKeys) {
                final TextView button = keyButton(label, skin);
                LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0, Ui.dp(this, 54), 1f);
                bp.setMargins(Ui.dp(this, 5), Ui.dp(this, 4), Ui.dp(this, 5), Ui.dp(this, 4));
                row.addView(button, bp);
                button.setOnClickListener(v -> press(label));
            }
            LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(Ui.dp(this, 480), -2);
            root.addView(row, rp);
        }
        setContentView(root);
        root.post(() -> {
            if (root.getChildCount() > 4 && root.getChildAt(4) instanceof LinearLayout) {
                LinearLayout firstRow = (LinearLayout) root.getChildAt(4);
                if (firstRow.getChildCount() > 0) firstRow.getChildAt(0).requestFocus();
            }
        });
    }

    private TextView keyButton(String label, Skin skin) {
        TextView b = Ui.text(this, label.length() > 2 ? 15 : 24, Color.WHITE, "sans-serif-medium");
        b.setText(label);
        b.setGravity(Gravity.CENTER);
        b.setFocusable(true);
        b.setClickable(true);
        b.setBackground(Ui.round(0x1FFFFFFF, Ui.dp(this, 12)));
        if (android.os.Build.VERSION.SDK_INT >= 26) b.setDefaultFocusHighlightEnabled(false);
        b.setOnFocusChangeListener((v, focused) -> {
            v.setBackground(Ui.round(focused ? skin.accent : 0x1FFFFFFF, Ui.dp(this, 12)));
            b.setTextColor(focused ? Ui.ink(skin.accent) : Color.WHITE);
            v.animate().scaleX(focused ? 1.04f : 1f).scaleY(focused ? 1.04f : 1f).setDuration(120).start();
        });
        return b;
    }

    private void press(String label) {
        if (T.t("Удалить").equals(label)) {
            if (entered.length() > 0) entered.deleteCharAt(entered.length() - 1);
            updateDots();
            return;
        }
        if (T.t("Ввод").equals(label)) {
            verify();
            return;
        }
        if (label.matches("[0-9]") && entered.length() < 4) {
            entered.append(label);
            updateDots();
            if (entered.length() == 4) message.setText(T.t("Нажмите «Ввод» для подтверждения"));
        }
    }

    private void updateDots() {
        if (dots == null) return;
        StringBuilder value = new StringBuilder();
        for (int i = 0; i < 4; i++) value.append(i < entered.length() ? "●  " : "○  ");
        dots.setText(value.toString());
    }

    private void verify() {
        Prefs p = new Prefs(this);
        if (p.sleepPinWaitSeconds() > 0) {
            message.setText(T.t("Слишком много попыток. Подождите 30 секунд"));
            return;
        }
        if (entered.length() != 4) {
            message.setText(T.t("Введите ровно 4 цифры"));
            return;
        }
        String pin = entered.toString();
        if (!p.checkSleepPin(pin)) {
            entered.setLength(0);
            updateDots();
            message.setText(p.sleepPinWaitSeconds() > 0
                    ? T.t("Слишком много попыток. Подождите 30 секунд")
                    : T.t("Неверный код"));
            HomeKeyService.log("sleep lock: incorrect PIN");
            return;
        }
        p.setSleepLockActive(false);
        HomeKeyService s = HomeKeyService.running;
        if (s != null) s.updateKeyFilter();
        HomeKeyService.log("sleep lock: unlocked with PIN");
        try {
            startActivity(new Intent(this, HomeActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP));
        } catch (Throwable ignored) {}
        finish();
    }

    @Override public void onBackPressed() {
        // The PIN screen cannot be dismissed with Back.
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        int code = event.getKeyCode();
        boolean allowed = code == KeyEvent.KEYCODE_POWER || code == KeyEvent.KEYCODE_TV_POWER
                || code == KeyEvent.KEYCODE_WAKEUP || code == KeyEvent.KEYCODE_SLEEP
                || code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN
                || code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT
                || code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER;
        return allowed ? super.dispatchKeyEvent(event) : true;
    }
}
