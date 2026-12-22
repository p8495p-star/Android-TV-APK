#!/usr/bin/env python3
"""Rebrand the pinned TVCleanzer source release as TV Assistant.

The upstream URLs and third-party notice files are deliberately preserved.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(sys.argv[1]).resolve()
URL_RE = re.compile(r"""https?://[^\s"'<>]+""")
TEXT_SUFFIXES = {
    ".dart", ".java", ".kt", ".xml", ".gradle", ".kts", ".yaml", ".yml",
    ".json", ".md", ".txt", ".sh", ".ps1", ".properties", ".plist",
    ".entitlements", ".strings", ".swift", ".xcconfig", ".bat", ".cpp",
    ".h", ".m", ".mm", ".html", ".css", ".toml", ".ini"
}

def replace_non_url_text(text: str) -> str:
    pieces = URL_RE.split(text)
    urls = URL_RE.findall(text)
    for i in range(len(pieces)):
        part = pieces[i]
        part = part.replace("com.tvcleanzer.tvcleanzer", "com.p8495pstar.tvassistant")
        part = part.replace("com.tvcleanzer.launcher", "com.p8495pstar.tvassistant.launcher")
        part = part.replace("com.tvcleanzer.app", "com.p8495pstar.tvassistant")
        part = part.replace("com.tvcleanzer", "com.p8495pstar.tvassistant")
        part = part.replace("TVCleanzer", "TV Assistant")
        part = part.replace("tvcleanzer", "tvassistant")
        part = part.replace("TVCLEANZER", "TVASSISTANT")
        pieces[i] = part
    out = []
    for i, part in enumerate(pieces):
        out.append(part)
        if i < len(urls):
            out.append(urls[i])
    return "".join(out)

def remove_empty_parents(path: Path, stop: Path) -> None:
    parent = path.parent
    while parent != stop and stop in parent.parents:
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent

def move_package_tree(old: Path, new: Path) -> None:
    if not old.exists():
        return
    new.parent.mkdir(parents=True, exist_ok=True)
    if new.exists():
        raise RuntimeError(f"Refusing to overwrite package tree: {new}")
    shutil.move(str(old), str(new))
    remove_empty_parents(old, ROOT)

def make_brand_assets() -> None:
    icon_dir = ROOT / "assets" / "icon"
    icon_dir.mkdir(parents=True, exist_ok=True)
    size = 512

    def draw_mark(draw: ImageDraw.ImageDraw, offset=(0, 0), scale=1.0, color=(240, 248, 255, 255)):
        ox, oy = offset
        def p(v): return int(v * scale)
        # A TV outline and a clear check mark: neutral, independent visual identity.
        draw.rounded_rectangle(
            (ox+p(76), oy+p(126), ox+p(436), oy+p(354)),
            radius=p(42), outline=color, width=max(4, p(18))
        )
        draw.rounded_rectangle(
            (ox+p(104), oy+p(154), ox+p(408), oy+p(326)),
            radius=p(24), outline=(98, 185, 255, 255), width=max(3, p(8))
        )
        draw.line(
            [(ox+p(178), oy+p(244)), (ox+p(226), oy+p(288)), (ox+p(330), oy+p(190))],
            fill=(97, 235, 206, 255), width=max(6, p(24)), joint="curve"
        )
        draw.line(
            [(ox+p(202), oy+p(372)), (ox+p(310), oy+p(372))],
            fill=color, width=max(4, p(16))
        )
        draw.line(
            [(ox+p(256), oy+p(355)), (ox+p(256), oy+p(372))],
            fill=color, width=max(4, p(16))
        )
        draw.line(
            [(ox+p(190), oy+p(106)), (ox+p(222), oy+p(78)),
             (ox+p(256), oy+p(106)), (ox+p(290), oy+p(78)),
             (ox+p(322), oy+p(106))],
            fill=color, width=max(3, p(9))
        )

    # Full-colour rounded app icon.
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pix = icon.load()
    for y in range(size):
        t = y / (size - 1)
        c1, c2 = (11, 17, 32), (27, 55, 94)
        c = tuple(round(c1[k] * (1-t) + c2[k] * t) for k in range(3)) + (255,)
        for x in range(size):
            pix[x, y] = c
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size-1, size-1), radius=108, fill=255)
    icon.putalpha(mask)
    draw_mark(ImageDraw.Draw(icon))
    icon.save(icon_dir / "icon.png")

    # Android adaptive foreground and background.
    fg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw_mark(ImageDraw.Draw(fg), offset=(42, 44), scale=0.84)
    fg.save(icon_dir / "icon_fg.png")
    bg = Image.new("RGBA", (size, size), (11, 17, 32, 255))
    bg.save(icon_dir / "icon_bg.png")
    icon.resize((512, 512), Image.Resampling.LANCZOS).save(icon_dir / "splash.png")

    # TV launcher icon.
    launcher_icon = ROOT / "launcher" / "res" / "mipmap-xhdpi" / "ic_launcher.png"
    launcher_icon.parent.mkdir(parents=True, exist_ok=True)
    icon.resize((192, 192), Image.Resampling.LANCZOS).save(launcher_icon)

    # Android TV banner, with the same mark and the new name.
    banner = Image.new("RGBA", (640, 360), (11, 17, 32, 255))
    bd = ImageDraw.Draw(banner)
    for y in range(360):
        t = y / 359
        c = tuple(round((11, 17, 32)[k] * (1-t) + (27, 55, 94)[k] * t) for k in range(3)) + (255,)
        bd.line((0, y, 639, y), fill=c)
    mark = icon.resize((224, 224), Image.Resampling.LANCZOS)
    banner.alpha_composite(mark, (40, 68))
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    font = ImageFont.truetype(font_path, 42) if Path(font_path).exists() else ImageFont.load_default()
    bd = ImageDraw.Draw(banner)
    bd.text((296, 135), "TV ASSISTANT", font=font, fill=(245, 249, 255, 255))
    banner_path = ROOT / "launcher" / "res" / "drawable-xhdpi" / "banner.png"
    banner_path.parent.mkdir(parents=True, exist_ok=True)
    banner.save(banner_path)

def main() -> None:
    if not (ROOT / "pubspec.yaml").is_file() or not (ROOT / "launcher" / "build.sh").is_file():
        raise SystemExit("Unexpected upstream source layout; refusing to rebrand.")

    # Move source files to match their new Java/Kotlin package declarations.
    move_package_tree(
        ROOT / "android/app/src/main/kotlin/com/tvcleanzer/tvcleanzer",
        ROOT / "android/app/src/main/kotlin/com/p8495pstar/tvassistant"
    )
    move_package_tree(
        ROOT / "launcher/src/com/tvcleanzer/launcher",
        ROOT / "launcher/src/com/p8495pstar/tvassistant/launcher"
    )

    changed = 0
    for path in list(ROOT.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in {".git", "build"} for part in path.parts):
            continue
        if path.name.lower() in {"notice.md"} or path.name.lower().startswith("license"):
            continue
        try:
            old = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new = replace_non_url_text(old)
        if path.name == "pubspec.yaml":
            new = new.replace('image_path: "assets/icon/ny/icon.png"',
                              'image_path: "assets/icon/icon.png"')
            new = new.replace('adaptive_icon_foreground: "assets/icon/ny/icon_fg.png"',
                              'adaptive_icon_foreground: "assets/icon/icon_fg.png"')
            new = new.replace('adaptive_icon_background: "assets/icon/ny/icon_bg.png"',
                              'adaptive_icon_background: "#0B1120"')
        if new != old:
            path.write_text(new, encoding="utf-8")
            changed += 1

    # The supporter service is shared with the upstream account system. Its appId is a
    # server-side token namespace, not the Android package or the visible product name.
    supporter = ROOT / "lib" / "services" / "supporter.dart"
    supporter_text = supporter.read_text(encoding="utf-8")
    supporter_text, app_id_count = re.subn(
        r"(?m)^  static const appId = 'tvassistant';$",
        "  static const appId = 'tvcleanzer';",
        supporter_text,
    )
    if app_id_count != 1:
        raise SystemExit("Could not preserve the supporter service appId contract.")
    supporter.write_text(supporter_text, encoding="utf-8")

    # DemoAdbClient reports its HomeKey service by component/package, not by the visible label.
    # This keeps its response compatible with the rebranded _homeKeyBound package check.
    demo_tv = ROOT / "lib" / "services" / "demo_tv.dart"
    demo_text = demo_tv.read_text(encoding="utf-8")
    old_service_label = "Service[label=TV Assistant: кнопка Домой]"
    new_service_component = "Service[component=com.p8495pstar.tvassistant.launcher/.HomeKeyService]"
    if old_service_label not in demo_text:
        raise SystemExit("Demo TV HomeKey service label anchor was not found.")
    demo_tv.write_text(demo_text.replace(old_service_label, new_service_component), encoding="utf-8")

    # Rename source paths and filenames, deepest-first.
    for path in sorted(ROOT.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if path == ROOT:
            continue
        new_name = path.name.replace("TVCleanzer", "TVAssistant").replace(
            "tvcleanzer", "tvassistant").replace("TVCLEANZER", "TVASSISTANT")
        if new_name != path.name:
            target = path.with_name(new_name)
            if target.exists():
                raise RuntimeError(f"Path rename collision: {target}")
            path.rename(target)

    make_brand_assets()

    gradle = (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8")
    if 'applicationId = "com.p8495pstar.tvassistant"' not in gradle:
        raise SystemExit("Android applicationId rebrand check failed.")
    manifest = (ROOT / "launcher/AndroidManifest.xml").read_text(encoding="utf-8")
    # The launcher manifest carries its own legacy package attribute; normalize it explicitly.
    manifest, replacements = re.subn(r'package="[^"]+"', 'package="com.p8495pstar.tvassistant.launcher"', manifest, count=1)
    if replacements != 1:
        raise SystemExit("TV launcher manifest package attribute was not found.")
    (ROOT / "launcher/AndroidManifest.xml").write_text(manifest, encoding="utf-8")
    if 'package="com.p8495pstar.tvassistant.launcher"' not in manifest:
        raise SystemExit("TV launcher package rebrand check failed.")

    # A distinct version is required: v2.87 also existed in the unpatched upstream build.
    # The phone updates the TV launcher only when installed versionCode < bundledLauncherVersion.
    manifest, code_count = re.subn(r'android:versionCode="287"', 'android:versionCode="288"', manifest, count=1)
    manifest, name_count = re.subn(r'android:versionName="2\\.87"', 'android:versionName="2.88"', manifest, count=1)
    if code_count != 1 or name_count != 1:
        raise SystemExit("Could not bump the bundled TV launcher to the distinct 2.88 release.")
    (ROOT / "launcher" / "AndroidManifest.xml").write_text(manifest, encoding="utf-8")

    manager = ROOT / "lib" / "services" / "adb_package_manager.dart"
    manager_text = manager.read_text(encoding="utf-8")
    manager_text, version_count = re.subn(
        r"(?m)^  static const bundledLauncherVersion = 287;$",
        "  static const bundledLauncherVersion = 288;",
        manager_text,
    )
    if version_count != 1:
        raise SystemExit("Could not synchronize bundledLauncherVersion with launcher v2.88.")
    manager.write_text(manager_text, encoding="utf-8")
    app_manifest = (ROOT / "android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    app_manifest, app_label_count = re.subn(r'android:label="[^"]+"', 'android:label="TV Assistant"', app_manifest, count=1)
    if app_label_count != 1:
        raise SystemExit("Phone app manifest label attribute was not found.")
    (ROOT / "android/app/src/main/AndroidManifest.xml").write_text(app_manifest, encoding="utf-8")
    if 'android:label="TV Assistant"' not in app_manifest:
        raise SystemExit("Phone app label rebrand check failed.")
    print(f"Rebrand complete: TV Assistant; modified {changed} text files and regenerated app/TV icons.")

if __name__ == "__main__":
    main()
