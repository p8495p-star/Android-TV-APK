package ru.p8495.tvsearch;

import android.app.Activity;
import android.app.SearchManager;
import android.app.SearchableInfo;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognizerIntent;
import android.text.InputType;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Standalone Android TV search app. It does not replace the device home screen. */
public final class MainActivity extends Activity {
    private static final int REQUEST_VOICE = 4101;
    private static final int BG = Color.rgb(10, 15, 23);
    private static final int PANEL = Color.rgb(22, 31, 44);
    private static final int PANEL_FOCUS = Color.rgb(46, 67, 91);
    private static final int TEXT = Color.rgb(242, 246, 251);
    private static final int MUTED = Color.rgb(164, 179, 197);
    private static final int ACCENT = Color.rgb(70, 160, 238);

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());
    private LinearLayout results;
    private EditText queryEdit;
    private TextView status;
    private TextView sourceSummary;
    private List<SourceApp> installedSources = new ArrayList<>();
    private String currentQuery = "";

    private static final class SourceApp {
        final String pkg;
        final String label;
        final String key;
        SourceApp(String pkg, String label, String key) {
            this.pkg = pkg;
            this.label = label;
            this.key = key;
        }
    }

    private static final class ProviderResult {
        final String appLabel;
        final String title;
        final String subtitle;
        final String action;
        final Uri data;
        final String extraData;
        final ComponentName searchActivity;
        final String query;
        ProviderResult(String appLabel, String title, String subtitle, String action,
                       Uri data, String extraData, ComponentName searchActivity, String query) {
            this.appLabel = appLabel;
            this.title = title;
            this.subtitle = subtitle;
            this.action = action;
            this.data = data;
            this.extraData = extraData;
            this.searchActivity = searchActivity;
            this.query = query;
        }
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        buildScreen();
        installedSources = findInstalledSources();
        renderSources();
        queryEdit.requestFocus();
    }

    private void buildScreen() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        root.setPadding(dp(42), dp(28), dp(42), dp(24));

        TextView heading = text("ПОИСК ФИЛЬМОВ И СЕРИАЛОВ", 25, TEXT, true);
        root.addView(heading, matchWrap());

        TextView subtitle = text("Один запрос для установленных приложений Android TV", 14, MUTED, false);
        LinearLayout.LayoutParams subLp = matchWrap();
        subLp.topMargin = dp(7);
        root.addView(subtitle, subLp);

        LinearLayout searchRow = new LinearLayout(this);
        searchRow.setGravity(Gravity.CENTER_VERTICAL);
        searchRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams searchLp = matchWrap();
        searchLp.topMargin = dp(22);
        root.addView(searchRow, searchLp);

        queryEdit = new EditText(this);
        queryEdit.setSingleLine(true);
        queryEdit.setTextSize(18);
        queryEdit.setTextColor(TEXT);
        queryEdit.setHintTextColor(MUTED);
        queryEdit.setHint("Название фильма или сериала");
        queryEdit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        queryEdit.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        queryEdit.setPadding(dp(18), 0, dp(18), 0);
        queryEdit.setBackground(shape(PANEL, 12));
        queryEdit.setOnEditorActionListener((view, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEARCH || actionId == EditorInfo.IME_ACTION_DONE
                    || (event != null && event.getKeyCode() == KeyEvent.KEYCODE_ENTER
                    && event.getAction() == KeyEvent.ACTION_DOWN)) {
                search();
                return true;
            }
            return false;
        });
        LinearLayout.LayoutParams editLp = new LinearLayout.LayoutParams(0, dp(54), 1f);
        editLp.rightMargin = dp(10);
        searchRow.addView(queryEdit, editLp);

        Button mic = actionButton("🎙  Голос", this::startVoice);
        LinearLayout.LayoutParams micLp = new LinearLayout.LayoutParams(dp(132), dp(54));
        micLp.rightMargin = dp(10);
        searchRow.addView(mic, micLp);

        Button go = actionButton("НАЙТИ", this::search);
        go.setBackground(shape(ACCENT, 12));
        searchRow.addView(go, new LinearLayout.LayoutParams(dp(128), dp(54)));

        sourceSummary = text("", 13, MUTED, false);
        LinearLayout.LayoutParams summaryLp = matchWrap();
        summaryLp.topMargin = dp(18);
        root.addView(sourceSummary, summaryLp);

        status = text("", 15, TEXT, false);
        LinearLayout.LayoutParams statusLp = matchWrap();
        statusLp.topMargin = dp(12);
        root.addView(status, statusLp);

        ScrollView scroll = new ScrollView(this);
        LinearLayout.LayoutParams scrollLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        scrollLp.topMargin = dp(8);
        root.addView(scroll, scrollLp);

        results = new LinearLayout(this);
        results.setOrientation(LinearLayout.VERTICAL);
        results.setPadding(0, dp(4), 0, dp(12));
        scroll.addView(results, new ScrollView.LayoutParams(
                ScrollView.LayoutParams.MATCH_PARENT, ScrollView.LayoutParams.WRAP_CONTENT));

        setContentView(root);
        setStatus("Готов к поиску. Нажмите на микрофон или введите название.");
    }

    private void renderSources() {
        if (installedSources.isEmpty()) {
            sourceSummary.setText("Не найдены приложения из списка источников.");
            addInfo("Проверьте, что Кинопоиск, Okko, Lift, Seena, FreeZona, VK Видео или YouTube установлены на ТВ.");
        } else {
            List<String> names = new ArrayList<>();
            for (SourceApp app : installedSources) names.add(app.label);
            sourceSummary.setText("Найдено приложений: " + names.size() + "  ·  " + join(names, "  •  "));
            addSectionTitle("УСТАНОВЛЕННЫЕ ИСТОЧНИКИ");
            for (SourceApp app : installedSources) addSourceCard(app, false);
            addInfo("Карточки результатов появятся для приложений, которые открывают каталог через Android Search Provider. Для остальных доступен переход в приложение с запросом.");
        }
    }

    private void search() {
        String q = queryEdit.getText() == null ? "" : queryEdit.getText().toString().trim();
        if (q.length() < 2) {
            setStatus("Введите хотя бы 2 символа или воспользуйтесь голосовым поиском.");
            queryEdit.requestFocus();
            return;
        }
        currentQuery = q;
        results.removeAllViews();
        setStatus("Ищу «" + q + "» в доступных каталогах…");
        final List<SourceApp> apps = new ArrayList<>(installedSources);
        worker.execute(() -> {
            List<ProviderResult> found = queryProviders(q, apps);
            main.post(() -> {
                if (isFinishing() || !q.equals(currentQuery)) return;
                renderSearchResults(q, apps, found);
            });
        });
    }

    private void renderSearchResults(String q, List<SourceApp> apps, List<ProviderResult> found) {
        results.removeAllViews();
        Map<String, List<ProviderResult>> byApp = new HashMap<>();
        for (ProviderResult item : found) {
            List<ProviderResult> list = byApp.get(item.appLabel);
            if (list == null) {
                list = new ArrayList<>();
                byApp.put(item.appLabel, list);
            }
            list.add(item);
        }

        if (found.isEmpty()) {
            setStatus("Прямые результаты не получены. Ниже — запуск поиска в установленных приложениях.");
            addInfo("Это не означает, что фильм отсутствует в сервисах: не каждое приложение публикует каталог для внешнего поиска.");
        } else {
            setStatus("Найдено карточек: " + found.size() + "  ·  запрос: «" + q + "»");
        }

        for (SourceApp app : apps) {
            List<ProviderResult> items = byApp.get(app.label);
            if (items != null && !items.isEmpty()) {
                addSectionTitle(app.label + " · " + items.size());
                for (ProviderResult item : items) addResultCard(item);
            }
        }

        addSectionTitle("ОТКРЫТЬ ПОИСК В ПРИЛОЖЕНИИ");
        for (SourceApp app : apps) addSourceCard(app, true);

        SourceApp lift = findByKey(apps, "lift");
        if (lift != null && byApp.get(lift.label) == null) {
            addInfo("Lift пока не отдаёт карточки через публичный Android Search Provider в проверенной версии. Поэтому здесь доступен запуск Lift, но не выдуманные результаты его каталога.");
        }
    }

    private List<ProviderResult> queryProviders(String q, List<SourceApp> apps) {
        List<ProviderResult> out = new ArrayList<>();
        Set<String> allowed = new HashSet<>();
        for (SourceApp app : apps) allowed.add(app.pkg);
        try {
            SearchManager manager = (SearchManager) getSystemService(SEARCH_SERVICE);
            if (manager == null) return out;
            List<SearchableInfo> searchable = manager.getSearchablesInGlobalSearch();
            if (searchable == null) return out;

            for (SearchableInfo info : searchable) {
                if (info == null || info.getSearchActivity() == null) continue;
                String pkg = info.getSearchActivity().getPackageName();
                if (!allowed.contains(pkg)) continue;
                String authority = info.getSuggestAuthority();
                if (authority == null || authority.trim().isEmpty()) continue;
                SourceApp source = sourceForPackage(apps, pkg);
                if (source == null) continue;

                Cursor cursor = null;
                try {
                    Uri.Builder builder = new Uri.Builder().scheme("content").authority(authority);
                    String path = info.getSuggestPath();
                    if (path != null && !path.trim().isEmpty()) builder.appendEncodedPath(path);
                    builder.appendPath(SearchManager.SUGGEST_URI_PATH_QUERY);

                    String selection = info.getSuggestSelection();
                    String[] selectionArgs = null;
                    if (selection == null || selection.trim().isEmpty()) builder.appendPath(q);
                    else selectionArgs = new String[]{q};
                    builder.appendQueryParameter("limit", "25");

                    cursor = getContentResolver().query(builder.build(), null, selection, selectionArgs, null);
                    if (cursor == null) continue;

                    int titleCol = cursor.getColumnIndex(SearchManager.SUGGEST_COLUMN_TEXT_1);
                    int subCol = cursor.getColumnIndex(SearchManager.SUGGEST_COLUMN_TEXT_2);
                    int actionCol = cursor.getColumnIndex(SearchManager.SUGGEST_COLUMN_INTENT_ACTION);
                    int dataCol = cursor.getColumnIndex(SearchManager.SUGGEST_COLUMN_INTENT_DATA);
                    int idCol = cursor.getColumnIndex(SearchManager.SUGGEST_COLUMN_INTENT_DATA_ID);
                    int extraCol = cursor.getColumnIndex(SearchManager.SUGGEST_COLUMN_INTENT_EXTRA_DATA);

                    int count = 0;
                    while (cursor.moveToNext() && count < 20 && out.size() < 100) {
                        String title = value(cursor, titleCol);
                        if (title.isEmpty()) continue;
                        String sub = value(cursor, subCol);
                        String action = value(cursor, actionCol);
                        if (action.isEmpty()) action = info.getSuggestIntentAction();
                        if (action.isEmpty()) action = Intent.ACTION_VIEW;
                        String data = value(cursor, dataCol);
                        String id = value(cursor, idCol);
                        Uri dataUri = null;
                        if (!data.isEmpty()) {
                            Uri base = Uri.parse(data);
                            dataUri = id.isEmpty() ? base : base.buildUpon().appendPath(id).build();
                        }
                        String extra = value(cursor, extraCol);
                        out.add(new ProviderResult(source.label, title, sub, action,
                                dataUri, extra, info.getSearchActivity(), q));
                        count++;
                    }
                } catch (Throwable ignored) {
                    // One inaccessible provider must not break other sources.
                } finally {
                    if (cursor != null) {
                        try { cursor.close(); } catch (Throwable ignored) { }
                    }
                }
            }
        } catch (Throwable ignored) { }
        return out;
    }

    private static String value(Cursor cursor, int index) {
        if (cursor == null || index < 0) return "";
        try {
            String result = cursor.getString(index);
            return result == null ? "" : result.trim();
        } catch (Throwable ignored) {
            return "";
        }
    }

    private void addResultCard(ProviderResult item) {
        LinearLayout card = card();
        LinearLayout textCol = new LinearLayout(this);
        textCol.setOrientation(LinearLayout.VERTICAL);
        textCol.addView(text(item.title, 17, TEXT, true), matchWrap());
        if (!item.subtitle.isEmpty()) {
            TextView subtitle = text(item.subtitle, 12, MUTED, false);
            LinearLayout.LayoutParams subLp = matchWrap();
            subLp.topMargin = dp(4);
            textCol.addView(subtitle, subLp);
        }
        card.addView(textCol, new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        TextView source = text(item.appLabel, 12, ACCENT, true);
        source.setGravity(Gravity.CENTER_VERTICAL);
        card.addView(source, new LinearLayout.LayoutParams(dp(130),
                LinearLayout.LayoutParams.WRAP_CONTENT));
        card.setOnClickListener(v -> openProviderResult(item));
        results.addView(card, cardLp());
    }

    private void addSourceCard(SourceApp app, boolean withQuery) {
        LinearLayout card = card();
        LinearLayout left = new LinearLayout(this);
        left.setOrientation(LinearLayout.VERTICAL);
        left.addView(text(app.label, 16, TEXT, true), matchWrap());
        TextView detail = text(withQuery
                ? "Открыть поиск по запросу «" + currentQuery + "»"
                : "Установлено на телевизоре", 12, MUTED, false);
        LinearLayout.LayoutParams detailLp = matchWrap();
        detailLp.topMargin = dp(4);
        left.addView(detail, detailLp);
        card.addView(left, new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        TextView open = text(withQuery ? "ОТКРЫТЬ" : "ГОТОВО", 12, ACCENT, true);
        open.setGravity(Gravity.CENTER);
        card.addView(open, new LinearLayout.LayoutParams(dp(110),
                LinearLayout.LayoutParams.MATCH_PARENT));
        card.setOnClickListener(v -> openAppSearch(app, withQuery ? currentQuery : ""));
        results.addView(card, cardLp());
    }

    private void openProviderResult(ProviderResult item) {
        try {
            Intent intent = new Intent(item.action);
            if (item.data != null) intent.setData(item.data);
            if (!item.extraData.isEmpty()) intent.putExtra(SearchManager.EXTRA_DATA_KEY, item.extraData);
            intent.putExtra(SearchManager.QUERY, item.query);
            if (item.searchActivity != null) intent.setComponent(item.searchActivity);
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(intent);
        } catch (Throwable e) {
            Toast.makeText(this, "Не удалось открыть карточку в " + item.appLabel,
                    Toast.LENGTH_SHORT).show();
        }
    }

    private void openAppSearch(SourceApp app, String query) {
        if (!query.isEmpty()) {
            try {
                Intent search = new Intent(Intent.ACTION_SEARCH)
                        .setPackage(app.pkg)
                        .putExtra(SearchManager.QUERY, query);
                search.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(search);
                return;
            } catch (Throwable ignored) { }
        }
        try {
            PackageManager pm = getPackageManager();
            Intent launch = pm.getLeanbackLaunchIntentForPackage(app.pkg);
            if (launch == null) launch = pm.getLaunchIntentForPackage(app.pkg);
            if (launch == null) {
                Toast.makeText(this, app.label + ": не найден экран запуска", Toast.LENGTH_SHORT).show();
                return;
            }
            if (!query.isEmpty()) launch.putExtra(SearchManager.QUERY, query);
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(launch);
        } catch (Throwable e) {
            Toast.makeText(this, "Не удалось открыть " + app.label, Toast.LENGTH_SHORT).show();
        }
    }

    private List<SourceApp> findInstalledSources() {
        List<ApplicationInfo> installed;
        try {
            installed = getPackageManager().getInstalledApplications(PackageManager.GET_META_DATA);
        } catch (Throwable e) {
            installed = Collections.emptyList();
        }
        Map<String, SourceApp> found = new HashMap<>();
        for (ApplicationInfo info : installed) {
            String pkg = info.packageName;
            String label;
            try {
                label = getPackageManager().getApplicationLabel(info).toString();
            } catch (Throwable e) {
                label = pkg;
            }
            String key = sourceKey(pkg, label);
            if (key == null) continue;
            found.put(key + "|" + pkg, new SourceApp(pkg, priorityName(key), key));
        }
        List<SourceApp> out = new ArrayList<>(found.values());
        Collections.sort(out, (a, b) -> Integer.compare(order(a.key), order(b.key)));
        return out;
    }

    private static String sourceKey(String pkg, String label) {
        String p = pkg == null ? "" : pkg.toLowerCase(Locale.ROOT);
        String n = normalize(label);
        if (p.equals("ru.kinopoisk.tv") || n.contains("кинопоиск")) return "kinopoisk";
        if (p.equals("tv.okko.androidtv") || n.equals("okko")) return "okko";
        if (p.equals("io.lift.app") || n.equals("lift") || n.startsWith("lift")) return "lift";
        if (p.equals("com.seena.app") || n.contains("seena")) return "seena";
        if (p.equals("free.zona") || p.contains("freezona") || n.contains("freezona")) return "freezona";
        if (p.equals("com.vk.tv") || n.contains("vkвидео") || n.contains("vkvideo")) return "vk";
        if (p.equals("com.google.android.youtube.tv") || p.equals("com.google.android.youtube")
                || n.equals("youtube") || n.equals("ютуб")) return "youtube";
        if (p.equals("top.rootu.lampa") || n.contains("lampa") || n.contains("лампа")) return "lampa";
        return null;
    }

    private static String normalize(String s) {
        return s == null ? "" : s.toLowerCase(Locale.ROOT).replace(" ", "").replace("-", "");
    }

    private static String priorityName(String key) {
        switch (key) {
            case "kinopoisk": return "Кинопоиск";
            case "okko": return "Okko";
            case "lift": return "Lift";
            case "seena": return "Seena";
            case "freezona": return "FreeZona";
            case "vk": return "VK Видео";
            case "youtube": return "YouTube";
            case "lampa": return "Lampa";
            default: return key;
        }
    }

    private static int order(String key) {
        switch (key) {
            case "kinopoisk": return 0;
            case "okko": return 1;
            case "lift": return 2;
            case "seena": return 3;
            case "freezona": return 4;
            case "vk": return 5;
            case "youtube": return 6;
            case "lampa": return 7;
            default: return 99;
        }
    }

    private static SourceApp sourceForPackage(List<SourceApp> apps, String pkg) {
        for (SourceApp app : apps) if (app.pkg.equals(pkg)) return app;
        return null;
    }

    private static SourceApp findByKey(List<SourceApp> apps, String key) {
        for (SourceApp app : apps) if (app.key.equals(key)) return app;
        return null;
    }

    private void startVoice() {
        Intent voice = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        voice.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        voice.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ru-RU");
        voice.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "ru-RU");
        voice.putExtra(RecognizerIntent.EXTRA_PROMPT, "Назовите фильм или сериал");
        voice.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        try {
            startActivityForResult(voice, REQUEST_VOICE);
        } catch (Throwable e) {
            Toast.makeText(this, "На ТВ не найден сервис распознавания речи", Toast.LENGTH_LONG).show();
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQUEST_VOICE && resultCode == RESULT_OK && data != null) {
            ArrayList<String> spoken = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (spoken != null && !spoken.isEmpty()) {
                queryEdit.setText(spoken.get(0));
                queryEdit.setSelection(queryEdit.length());
                search();
            }
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (event.getKeyCode() == KeyEvent.KEYCODE_SEARCH
                && event.getAction() == KeyEvent.ACTION_UP) {
            startVoice();
            return true;
        }
        return super.dispatchKeyEvent(event);
    }

    private void setStatus(String message) { status.setText(message); }

    private void addSectionTitle(String value) {
        TextView title = text(value, 12, MUTED, true);
        LinearLayout.LayoutParams lp = matchWrap();
        lp.topMargin = dp(13);
        lp.bottomMargin = dp(4);
        results.addView(title, lp);
    }

    private void addInfo(String value) {
        TextView info = text(value, 12, MUTED, false);
        info.setPadding(dp(4), dp(6), dp(4), dp(6));
        results.addView(info, matchWrap());
    }

    private LinearLayout card() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(16), dp(11), dp(16), dp(11));
        card.setFocusable(true);
        card.setClickable(true);
        card.setBackground(shape(PANEL, 12));
        card.setOnFocusChangeListener((v, focused) ->
                v.setBackground(shape(focused ? PANEL_FOCUS : PANEL, 12)));
        return card;
    }

    private Button actionButton(String label, Runnable action) {
        Button button = new Button(this);
        button.setText(label);
        button.setTextSize(14);
        button.setTextColor(TEXT);
        button.setAllCaps(false);
        button.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        button.setPadding(dp(8), 0, dp(8), 0);
        button.setBackground(shape(PANEL, 12));
        button.setFocusable(true);
        button.setOnFocusChangeListener((v, focused) ->
                v.setBackground(shape(focused ? PANEL_FOCUS : PANEL, 12)));
        button.setOnClickListener(v -> action.run());
        return button;
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView tv = new TextView(this);
        tv.setText(value);
        tv.setTextSize(size);
        tv.setTextColor(color);
        tv.setTypeface(Typeface.DEFAULT, bold ? Typeface.BOLD : Typeface.NORMAL);
        tv.setGravity(Gravity.CENTER_VERTICAL);
        return tv;
    }

    private LinearLayout.LayoutParams cardLp() {
        LinearLayout.LayoutParams lp = matchWrap();
        lp.bottomMargin = dp(7);
        return lp;
    }

    private LinearLayout.LayoutParams matchWrap() {
        return new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
    }

    private GradientDrawable shape(int color, int radiusDp) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(radiusDp));
        return bg;
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private static String join(List<String> values, String delimiter) {
        StringBuilder out = new StringBuilder();
        for (String value : values) {
            if (out.length() > 0) out.append(delimiter);
            out.append(value);
        }
        return out.toString();
    }

    @Override
    protected void onDestroy() {
        worker.shutdownNow();
        main.removeCallbacksAndMessages(null);
        super.onDestroy();
    }
}
