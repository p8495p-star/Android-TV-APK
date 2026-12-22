#!/usr/bin/env python3
"""TV-side mixed photo/video frame playback, storage, thumbnails and remote navigation."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
L = ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher"

def once(path: Path, old: str, new: str, label: str) -> None:
    s = path.read_text(encoding="utf-8")
    if new in s and old not in s: return
    n = s.count(old)
    if n != 1: raise SystemExit(f"{label}: expected one anchor in {path}, got {n}")
    path.write_text(s.replace(old, new, 1), encoding="utf-8")

def method(path: Path, start: str, end: str, replacement: str, required: tuple[str, ...], label: str) -> None:
    s = path.read_text(encoding="utf-8")
    if replacement.strip() in s: return
    if s.count(start) != 1 or s.count(end) != 1:
        raise SystemExit(f"{label}: method anchors changed in {path}")
    a = s.index(start); b = s.index(end, a + len(start))
    old = s[a:b]
    miss = [x for x in required if x not in old]
    if miss: raise SystemExit(f"{label}: missing expected old-code markers: {miss}")
    path.write_text(s[:a] + replacement.rstrip() + "\n\n" + s[b:], encoding="utf-8")

# A separate directory keeps slideshow clips independent of home-screen live wallpaper.
(L / "Videos.java").write_text(r'''package com.p8495pstar.tvassistant.launcher;

import android.content.Context;
import android.graphics.Bitmap;
import android.media.MediaMetadataRetriever;
import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

final class Videos {
    private Videos() {}
    private static final String[] EXT = {"mp4", "m4v", "3gp", "webm"};

    static boolean supported(String ext) {
        if (ext == null) return false;
        String e = ext.toLowerCase(java.util.Locale.ROOT);
        for (String x : EXT) if (x.equals(e)) return true;
        return false;
    }
    static File dir(Context c) {
        File d = new File(c.getFilesDir(), "frame-videos");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }
    static File legacyDir(Context c) {
        File e = c.getExternalFilesDir(null);
        return e == null ? null : new File(e, "frame-videos");
    }
    static synchronized File newFile(Context c, String extension) {
        String ext = supported(extension) ? extension.toLowerCase(java.util.Locale.ROOT) : "mp4";
        File d = dir(c);
        long t = System.currentTimeMillis();
        File f;
        do { f = new File(d, "v" + (t++) + "." + ext); } while (f.exists());
        return f;
    }
    static List<File> list(Context c) {
        List<File> out = new ArrayList<>();
        add(out, dir(c));
        add(out, legacyDir(c));
        Collections.sort(out, (a, b) -> {
            int byTime = Long.compare(a.lastModified(), b.lastModified());
            return byTime != 0 ? byTime : a.getName().compareTo(b.getName());
        });
        return out;
    }
    private static void add(List<File> out, File d) {
        if (d == null) return;
        File[] fs = d.listFiles();
        if (fs == null) return;
        for (File f : fs) {
            String n = f.getName();
            int dot = n.lastIndexOf('.');
            String ext = dot < 0 ? "" : n.substring(dot + 1);
            if (f.isFile() && f.length() > 0 && supported(ext)) out.add(f);
        }
    }
    static int count(Context c) { return list(c).size(); }
    static File find(Context c, String name) {
        if (name == null || name.isEmpty() || name.contains("/") || name.startsWith(".")
                || !name.matches("[A-Za-z0-9_.-]+")) return null;
        for (File f : list(c)) if (f.getName().equals(name)) return f;
        return null;
    }
    static int delete(Context c, String names) {
        if (names == null) return 0;
        int n = 0;
        for (String name : names.split(",")) {
            File f = find(c, name.trim());
            if (f != null && f.delete()) n++;
        }
        File[] ts = thumbDir(c).listFiles();
        if (ts != null) for (File t : ts) {
            String base = t.getName().replaceFirst("_\\d+\\.jpg$", "");
            if (find(c, base) == null) {
                //noinspection ResultOfMethodCallIgnored
                t.delete();
            }
        }
        return n;
    }
    private static File thumbDir(Context c) {
        File d = new File(c.getCacheDir(), "frame-video-thumbs");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }
    static File thumb(Context c, File src) throws java.io.FileNotFoundException {
        File target = new File(thumbDir(c), src.getName() + "_" + src.lastModified() + ".jpg");
        if (target.isFile() && target.length() > 0) return target;
        MediaMetadataRetriever r = new MediaMetadataRetriever();
        Bitmap b = null;
        try {
            r.setDataSource(src.getAbsolutePath());
            b = r.getFrameAtTime(1_000_000L, MediaMetadataRetriever.OPTION_CLOSEST_SYNC);
            if (b == null) b = r.getFrameAtTime(0L, MediaMetadataRetriever.OPTION_CLOSEST_SYNC);
            if (b == null) throw new java.io.FileNotFoundException(src.getName());
            float scale = Math.min(1f, 320f / Math.max(b.getWidth(), b.getHeight()));
            if (scale < 1f) {
                Bitmap small = Bitmap.createScaledBitmap(b,
                        Math.max(1, Math.round(b.getWidth() * scale)),
                        Math.max(1, Math.round(b.getHeight() * scale)), true);
                if (small != b) b.recycle();
                b = small;
            }
            try (FileOutputStream out = new FileOutputStream(target)) {
                if (!b.compress(Bitmap.CompressFormat.JPEG, 78, out))
                    throw new java.io.IOException("Could not encode video thumbnail");
            }
            return target;
        } catch (Exception e) {
            //noinspection ResultOfMethodCallIgnored
            target.delete();
            throw new java.io.FileNotFoundException(src.getName());
        } finally {
            try { r.release(); } catch (Exception ignored) {}
            if (b != null && !b.isRecycled()) b.recycle();
        }
    }
    static void clear(Context c) {
        for (File f : list(c)) {
            //noinspection ResultOfMethodCallIgnored
            f.delete();
        }
        File[] ts = thumbDir(c).listFiles();
        if (ts != null) for (File f : ts) {
            //noinspection ResultOfMethodCallIgnored
            f.delete();
        }
    }
}
''', encoding="utf-8")

# Provider: list videos, return TV-generated poster frames, and accept streamed uploads.
state = L / "StateProvider.java"
once(state, '            c.addRow(new Object[]{"photos", Photos.count(getContext())});\n',
     '            c.addRow(new Object[]{"photos", Photos.count(getContext())});\n'
     '            c.addRow(new Object[]{"videos", Videos.count(getContext())});\n',
     "Expose frame-video count")
once(state, '        if ("inputs".equals(path)) {\n',
     '        if ("videos".equals(path)) {\n'
     '            MatrixCursor c = new MatrixCursor(new String[]{"name", "size"});\n'
     '            for (File f : Videos.list(getContext())) c.addRow(new Object[]{f.getName(), f.length()});\n'
     '            return c;\n'
     '        }\n'
     '        if ("inputs".equals(path)) {\n',
     "Expose frame-video file list")
once(state,
'''        if (getContext() != null && !mode.contains("w") && parts.size() == 2 && "thumb".equals(parts.get(0))) {
            // 2.29: content read --uri …/thumb/<name>: a small copy of one photo for the phone
            File src = Photos.find(getContext(), parts.get(1));
            if (src == null) throw new FileNotFoundException(uri.toString());
            return ParcelFileDescriptor.open(Photos.thumb(getContext(), src), ParcelFileDescriptor.MODE_READ_ONLY);
        }
''',
'''        if (getContext() != null && !mode.contains("w") && parts.size() == 2 && "thumb".equals(parts.get(0))) {
            File src = Photos.find(getContext(), parts.get(1));
            if (src == null) throw new FileNotFoundException(uri.toString());
            return ParcelFileDescriptor.open(Photos.thumb(getContext(), src), ParcelFileDescriptor.MODE_READ_ONLY);
        }
        if (getContext() != null && !mode.contains("w") && parts.size() == 2 && "video-thumb".equals(parts.get(0))) {
            File src = Videos.find(getContext(), parts.get(1));
            if (src == null) throw new FileNotFoundException(uri.toString());
            return ParcelFileDescriptor.open(Videos.thumb(getContext(), src), ParcelFileDescriptor.MODE_READ_ONLY);
        }
        if (getContext() != null && mode.contains("w") && !parts.isEmpty() && "video".equals(parts.get(0))) {
            File f = Videos.newFile(getContext(), parts.size() > 1 ? parts.get(1) : "mp4");
            return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_WRITE_ONLY
                    | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_TRUNCATE);
        }
''',
"Add video transfer and preview endpoints")

# ConfigReceiver has already had the photos trim logic removed by the earlier cap patch.
receiver = L / "ConfigReceiver.java"
once(receiver,
'''        if (intent.hasExtra("photos")) {
            if ("clear".equals(intent.getStringExtra("photos"))) Photos.clear(context);
            // Upload batches only bump the revision. Never trim older slideshow photos.
            p.bumpPhotos();
        }
''',
'''        if (intent.hasExtra("photos")) {
            if ("clear".equals(intent.getStringExtra("photos"))) Photos.clear(context);
            // Upload batches only bump the revision. Never trim older slideshow photos.
            p.bumpPhotos();
        }
        if (intent.hasExtra("videoDel")) {
            Videos.delete(context, intent.getStringExtra("videoDel"));
            p.bumpPhotos();
        }
        if (intent.hasExtra("videos")) {
            if ("clear".equals(intent.getStringExtra("videos"))) Videos.clear(context);
            p.bumpPhotos();
        }
''',
"Handle frame-video delete and clear")

# Mixed playlist and video player; the existing live-wallpaper fallback remains available
# when the frame has no saved photo or video items.
photo = L / "PhotoFrame.java"
if "import android.widget.VideoView;" not in photo.read_text(encoding="utf-8"):
    once(photo, "import android.widget.TextView;\n",
         "import android.widget.TextView;\nimport android.widget.VideoView;\n", "Import VideoView")
if "import android.net.Uri;" not in photo.read_text(encoding="utf-8"):
    once(photo, "import android.os.Looper;\n",
         "import android.os.Looper;\nimport android.net.Uri;\n", "Import Uri")
once(photo, "    private List<File> photos = new ArrayList<>();\n",
     "    private List<File> media = new ArrayList<>();\n"
     "    private VideoView videoView;\n"
     "    private int mediaGeneration;\n", "Add mixed media fields")
once(photo,
'''        photos = Photos.list(ctx);
        if (photos.isEmpty() && Wallpaper.exists(ctx)) photos.add(Wallpaper.file(ctx));
        boolean video = prefs.frameLive() && LiveWall.exists(ctx);
        clockOnly = photos.isEmpty() && !video;
''',
'''        media = Photos.list(ctx);
        media.addAll(Videos.list(ctx));
        java.util.Collections.sort(media, (a, b) -> {
            int byTime = Long.compare(a.lastModified(), b.lastModified());
            return byTime != 0 ? byTime : a.getName().compareTo(b.getName());
        });
        if (media.isEmpty() && Wallpaper.exists(ctx)) media.add(Wallpaper.file(ctx));
        boolean liveVideo = media.isEmpty() && prefs.frameLive() && LiveWall.exists(ctx);
        clockOnly = media.isEmpty() && !liveVideo;
''', "Compose time-ordered photo and video playlist")
once(photo,
'''        root = new FrameLayout(ctx);
        root.setBackgroundColor(0xFF000000);
        views = new ImageView[2];
''',
'''        root = new FrameLayout(ctx);
        root.setBackgroundColor(0xFF000000);
        videoView = new VideoView(ctx);
        videoView.setVisibility(View.GONE);
        root.addView(videoView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        views = new ImageView[2];
''', "Add full-screen video surface")
once(photo, "        if (video) addLive();\n", "        if (liveVideo) addLive();\n", "Retain live-wallpaper fallback")
once(photo,
'''        if (started && !photos.isEmpty()) {
            index = random.nextInt(photos.size());
            handler.post(next);
        }
''',
'''        if (started && !media.isEmpty()) {
            index = random.nextInt(media.size());
            showCurrent();
        }
''', "Start media list after live wallpaper fails")
once(photo,
'''        } else if (!photos.isEmpty()) {
            index = random.nextInt(photos.size());
            handler.post(next);
        }
''',
'''        } else if (!media.isEmpty()) {
            index = random.nextInt(media.size());
            showCurrent();
        }
''', "Start media slideshow")
once(photo,
'''    private final Runnable next = new Runnable() {
        @Override public void run() {
            showNext();
            handler.postDelayed(this, prefs.photoSec() * 1000L);
        }
    };
''',
'''    private final Runnable next = new Runnable() {
        @Override public void run() { showNext(); }
    };
''', "Make video duration drive slideshow timer")

media_methods = r'''    private void showNext() {
        if (!started || media.isEmpty()) return;
        index = (index + 1) % media.size();
        showCurrent();
    }

    /** Left/right on the remote: negative goes back, positive goes forward. */
    boolean step(int direction) {
        if (!started || media.isEmpty() || direction == 0) return false;
        handler.removeCallbacks(next);
        index = (index + (direction < 0 ? -1 : 1) + media.size()) % media.size();
        showCurrent();
        return true;
    }

    private static boolean isVideo(File f) {
        String n = f.getName().toLowerCase(java.util.Locale.ROOT);
        return n.endsWith(".mp4") || n.endsWith(".m4v") || n.endsWith(".3gp") || n.endsWith(".webm");
    }

    private void showCurrent() {
        if (media.isEmpty()) return;
        File f = media.get(index);
        if (isVideo(f)) showVideo(f); else showPhoto(f);
    }

    private void stopVideo() {
        if (videoView == null) return;
        try { videoView.stopPlayback(); } catch (Exception ignored) {}
        videoView.setVisibility(View.GONE);
        videoView.setOnPreparedListener(null);
        videoView.setOnCompletionListener(null);
        videoView.setOnErrorListener(null);
    }

    private void showVideo(File f) {
        final int token = ++mediaGeneration;
        handler.removeCallbacks(next);
        for (ImageView v : views) {
            v.setVisibility(View.GONE);
            v.setImageDrawable(null);
            v.setBackground(null);
        }
        if (videoView == null) { handler.post(next); return; }
        videoView.setVisibility(View.VISIBLE);
        videoView.bringToFront();
        if (shade != null) shade.bringToFront();
        if (info != null) info.bringToFront();
        videoView.setOnPreparedListener(mp -> {
            if (token != mediaGeneration || !started) return;
            try {
                mp.setLooping(false);
                mp.start();
            } catch (Exception e) { handler.post(next); }
        });
        videoView.setOnCompletionListener(mp -> {
            if (token == mediaGeneration && started) handler.postDelayed(next, 350L);
        });
        videoView.setOnErrorListener((mp, what, extra) -> {
            if (token == mediaGeneration && started) handler.post(next);
            return true;
        });
        try { videoView.setVideoURI(Uri.fromFile(f)); }
        catch (Exception e) { handler.post(next); }
    }

    private void showPhoto(File f) {
        final int token = ++mediaGeneration;
        stopVideo();
        for (ImageView v : views) v.setVisibility(View.VISIBLE);
        io.execute(() -> {
            final Bitmap b = Photos.load(ctx, f);
            if (b != null) b.prepareToDraw();
            Bitmap back = null;
            if (b != null) {
                float sw = ctx.getResources().getDisplayMetrics().widthPixels;
                float sh = Math.max(1, ctx.getResources().getDisplayMetrics().heightPixels);
                float r = b.getWidth() / (float) Math.max(1, b.getHeight()), rs = sw / sh;
                if (r < rs * 0.7f || r > rs * 1.4f)
                    back = Bitmap.createScaledBitmap(b, 24, Math.max(1, Math.round(24 / rs)), true);
            }
            final Bitmap blur = back;
            handler.post(() -> {
                if (token != mediaGeneration || !started || b == null || views == null) {
                    if (b != null && !b.isRecycled()) b.recycle();
                    if (blur != null && blur != b && !blur.isRecycled()) blur.recycle();
                    if (started && b == null) handler.post(next);
                    return;
                }
                ImageView in = views[1 - front], out = views[front];
                front = 1 - front;
                if (fadeOut != null) { fadeOut.setImageDrawable(null); fadeOut.setBackground(null); }
                if (blur != null) {
                    android.graphics.drawable.BitmapDrawable d =
                            new android.graphics.drawable.BitmapDrawable(ctx.getResources(), blur);
                    d.setFilterBitmap(true);
                    d.setColorFilter(0xFF6E6E6E, android.graphics.PorterDuff.Mode.MULTIPLY);
                    in.setBackground(d);
                    in.setScaleType(ImageView.ScaleType.FIT_CENTER);
                } else {
                    in.setBackground(null);
                    in.setScaleType(ImageView.ScaleType.CENTER_CROP);
                }
                in.setImageBitmap(b);
                in.setAlpha(0f);
                in.setScaleX(1f);
                in.setScaleY(1f);
                in.bringToFront();
                fadeIn = in;
                fadeOut = out.getDrawable() == null ? null : out;
                fadeStart = android.os.SystemClock.uptimeMillis();
                zoom = prefs.anim() != Prefs.ANIM_OFF;
                zoomView = in;
                zoomStart = fadeStart;
                zoomMs = prefs.photoSec() * 1000L + FADE_MS;
                if (shade != null) shade.bringToFront();
                if (info != null) info.bringToFront();
                handler.removeCallbacks(tick);
                handler.post(tick);
                handler.postDelayed(next, prefs.photoSec() * 1000L);
            });
        });
    }

'''
method(photo, "    private void showNext() {\n", "    void stop() {\n", media_methods,
       ("photos.get(index % photos.size())", "Photos.load(ctx, f)", "zoomMs = prefs.photoSec() * 1000L + FADE_MS"),
       "Replace image-only playback with mixed media")
once(photo,
'''        handler.removeCallbacksAndMessages(null);
        stopMusic();
''',
'''        handler.removeCallbacksAndMessages(null);
        stopVideo();
        stopMusic();
''', "Stop video decoder when frame stops")
once(photo,
'''    void stop() {
        started = false;
''',
'''    void stop() {
        started = false;
        mediaGeneration++;
''', "Invalidate video callbacks when frame stops")

# Screensaver: interactive only for left/right; all other remote keys preserve dismissal.
dream = L / "PhotoDream.java"
once(dream, "import android.service.dreams.DreamService;\n",
     "import android.service.dreams.DreamService;\n", "Keep DreamService import without unsupported callback types")
once(dream, "        setInteractive(false);\n", "        setInteractive(true);\n", "Enable TV remote input")
once(dream,
'''        android.view.View root = frame.build();
        setScreenBright(!frame.clockOnly());
        setContentView(root);
''',
'''        android.view.View root = frame.build();
        root.setFocusable(true);
        root.setFocusableInTouchMode(true);
        root.setOnKeyListener((view, keyCode, event) -> {
            boolean arrow = keyCode == android.view.KeyEvent.KEYCODE_DPAD_LEFT
                    || keyCode == android.view.KeyEvent.KEYCODE_DPAD_RIGHT;
            if (arrow && event.getAction() == android.view.KeyEvent.ACTION_DOWN
                    && event.getRepeatCount() == 0) {
                if (frame != null) frame.step(keyCode == android.view.KeyEvent.KEYCODE_DPAD_LEFT ? -1 : 1);
                return true;
            }
            if (!arrow && event.getAction() == android.view.KeyEvent.ACTION_UP) {
                // All non-arrow keys retain the old screensaver-dismiss behavior.
                wakeUp();
                return true;
            }
            return arrow;
        });
        setScreenBright(!frame.clockOnly());
        setContentView(root);
        root.requestFocus();
''', "Route screen saver remote input through its focused root view")
activity = L / "FrameActivity.java"
once(activity,
'''        if (k == KeyEvent.KEYCODE_VOLUME_UP || k == KeyEvent.KEYCODE_VOLUME_DOWN || k == KeyEvent.KEYCODE_VOLUME_MUTE) {
            return super.dispatchKeyEvent(e);
        }
        if (e.getAction() == KeyEvent.ACTION_UP) finish();
''',
'''        if (k == KeyEvent.KEYCODE_VOLUME_UP || k == KeyEvent.KEYCODE_VOLUME_DOWN || k == KeyEvent.KEYCODE_VOLUME_MUTE) {
            return super.dispatchKeyEvent(e);
        }
        if (k == KeyEvent.KEYCODE_DPAD_LEFT || k == KeyEvent.KEYCODE_DPAD_RIGHT) {
            if (e.getAction() == KeyEvent.ACTION_DOWN && e.getRepeatCount() == 0 && frame != null)
                frame.step(k == KeyEvent.KEYCODE_DPAD_LEFT ? -1 : 1);
            return true;
        }
        if (e.getAction() == KeyEvent.ACTION_UP) finish();
''', "Handle arrows in the manual Show Now frame")

# Bump embedded launcher so 2.88 installations receive this feature.
manifest = ROOT / "launcher/AndroidManifest.xml"
once(manifest, 'android:versionCode="288"', 'android:versionCode="289"', "Bump TV launcher versionCode")
once(manifest, 'android:versionName="2.88"', 'android:versionName="2.89"', "Bump TV launcher versionName")
manager = ROOT / "lib/services/adb_package_manager.dart"
once(manager, "static const bundledLauncherVersion = 288;", "static const bundledLauncherVersion = 289;",
     "Synchronize embedded launcher version")
once(manager, "  static const photoEditLauncher = 229;\n",
     "  static const photoEditLauncher = 229;\n  static const frameVideoLauncher = 289;\n",
     "Expose launcher minimum for video management")

# Validation is performed here before the workflow attempts any APK build.
checks = {
    "Videos storage": "class Videos" in (L / "Videos.java").read_text(encoding="utf-8"),
    "mixed photo/video playlist": "media.addAll(Videos.list(ctx))" in photo.read_text(encoding="utf-8"),
    "video playback": "videoView.setVideoURI(Uri.fromFile(f))" in photo.read_text(encoding="utf-8"),
    "left/right media navigation": "boolean step(int direction)" in photo.read_text(encoding="utf-8"),
    "interactive screensaver key listener": "root.setOnKeyListener" in dream.read_text(encoding="utf-8"),
    "launcher version 2.89": 'android:versionName="2.89"' in manifest.read_text(encoding="utf-8"),
    "phone launcher requirement 289": "bundledLauncherVersion = 289" in manager.read_text(encoding="utf-8"),
}
bad = [k for k, v in checks.items() if not v]
if bad: raise SystemExit("TV frame-video patch validation failed: " + ", ".join(bad))
print("TV side: photo/video playback, ordered navigation, thumbnails and video storage wired.")
print("TV launcher version bumped to 2.89.")
