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

def _replace_brand_tokens(segment: str) -> str:
    segment = segment.replace("com.tvcleanzer.tvcleanzer", "com.p8495pstar.tvassistant")
    segment = segment.replace("com.tvcleanzer.launcher", "com.p8495pstar.tvassistant.launcher")
    segment = segment.replace("com.tvcleanzer.app", "com.p8495pstar.tvassistant")
    segment = segment.replace("com.tvcleanzer", "com.p8495pstar.tvassistant")
    segment = segment.replace("TVCleanzer", "TV Assistant")
    segment = segment.replace("tvcleanzer", "tvassistant")
    segment = segment.replace("TVCLEANZER", "TVASSISTANT")
    return segment

def replace_non_url_text(text: str) -> str:
    # Transform every text segment, not only the prefix before the first URL.
    # Preserve matched URLs byte-for-byte, including upstream links in credits/docs.
    pieces = []
    cursor = 0
    for match in URL_RE.finditer(text):
        pieces.append(_replace_brand_tokens(text[cursor:match.start()]))
        pieces.append(match.group(0))
        cursor = match.end()
    pieces.append(_replace_brand_tokens(text[cursor:]))
    return "".join(pieces)

# Guard against regressions in URL-aware replacement.
_probe = "TVCleanzer https://example.com/tvcleanzer TVCleanzer"
_expected_probe = "TV Assistant https://example.com/tvcleanzer TV Assistant"
if replace_non_url_text(_probe) != _expected_probe:
    raise SystemExit("URL-preserving rebrand self-test failed.")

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
    launcher_manifest_path = ROOT / "launcher/AndroidManifest.xml"
    manifest = launcher_manifest_path.read_text(encoding="utf-8")
    old_launcher_package = 'package="com.tvcleanzer.launcher"'
    new_launcher_package = 'package="com.p8495pstar.tvassistant.launcher"'
    if old_launcher_package in manifest:
        manifest = manifest.replace(old_launcher_package, new_launcher_package, 1)
        launcher_manifest_path.write_text(manifest, encoding="utf-8")
    if new_launcher_package not in manifest:
        raise SystemExit(f"TV launcher package rebrand check failed: {manifest[:500]}")
    app_manifest = (ROOT / "android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    if 'android:label="TV Assistant"' not in app_manifest:
        raise SystemExit("Phone app label rebrand check failed.")
    print(f"Rebrand complete: TV Assistant; modified {changed} text files and regenerated app/TV icons.")

if __name__ == "__main__":
    main()
