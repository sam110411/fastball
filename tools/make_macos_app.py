#!/usr/bin/env python3
"""Package work/build/mlb into /Applications/MLB The Show 26.app with Metal HUD enabled."""
import os
import plistlib
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = Path("/Applications/MLB The Show 26.app")
CONTENTS = APP / "Contents"
MACOS = CONTENTS / "MacOS"
RESOURCES = CONTENTS / "Resources"
ICONSET = ROOT / "work" / "build" / "AppIcon.iconset"


def make_icns(src_png: Path, dst_icns: Path) -> None:
    shutil.rmtree(ICONSET, ignore_errors=True)
    ICONSET.mkdir(parents=True, exist_ok=True)
    sizes = [
        ("icon_16x16.png", 16),
        ("icon_16x16@2x.png", 32),
        ("icon_32x32.png", 32),
        ("icon_32x32@2x.png", 64),
        ("icon_128x128.png", 128),
        ("icon_128x128@2x.png", 256),
        ("icon_256x256.png", 256),
        ("icon_256x256@2x.png", 512),
        ("icon_512x512.png", 512),
        ("icon_512x512@2x.png", 1024),
    ]
    for name, px in sizes:
        subprocess.run(
            ["sips", "-z", str(px), str(px), str(src_png), "--out", str(ICONSET / name)],
            check=True, capture_output=True,
        )
    subprocess.run(["iconutil", "-c", "icns", str(ICONSET), "-o", str(dst_icns)], check=True)


def main() -> None:
    mlb = ROOT / "work" / "build" / "mlb"
    xlate = ROOT / "work" / "xlate" / "totk_xlate"
    xlate_id = ROOT / "work" / "xlate" / "totk_xlate.id"
    icon_png = ROOT / "runtime" / "mlb" / "mlb.png"

    for p in (mlb, xlate, xlate_id, icon_png):
        if not p.is_file():
            raise SystemExit(f"missing required file: {p}")

    dst_pcache = ROOT / "work" / "build" / "pipeline-cache.bin"
    old_pcache = MACOS / "pipeline-cache.bin"
    if old_pcache.is_file() and (not dst_pcache.is_file() or old_pcache.stat().st_size > dst_pcache.stat().st_size):
        shutil.copy2(old_pcache, dst_pcache)

    shutil.rmtree(APP, ignore_errors=True)
    MACOS.mkdir(parents=True, exist_ok=True)
    RESOURCES.mkdir(parents=True, exist_ok=True)

    dst_exe = MACOS / "MLBTheShow26"
    shutil.copy2(mlb, dst_exe)
    dst_exe.chmod(0o755)

    dst_xlate = MACOS / "totk_xlate"
    shutil.copy2(xlate, dst_xlate)
    dst_xlate.chmod(0o755)
    shutil.copy2(xlate_id, MACOS / "totk_xlate.id")

    make_icns(icon_png, RESOURCES / "AppIcon.icns")

    plist = {
        "CFBundleName": "MLB The Show 26",
        "CFBundleDisplayName": "MLB The Show 26",
        "CFBundleIdentifier": "com.fastball.mlbts26",
        "CFBundleVersion": "0.2.1",
        "CFBundleShortVersionString": "0.2.1",
        "CFBundlePackageType": "APPL",
        "CFBundleExecutable": "MLBTheShow26",
        "CFBundleIconFile": "AppIcon",
        "LSMinimumSystemVersion": "14.4",
        "LSApplicationCategoryType": "public.app-category.games",
        "NSHighResolutionCapable": True,
        "LSEnvironment": {
            "MTL_HUD_ENABLED": "1",
            "MVK_CONFIG_FAST_MATH_ENABLED": "0",
            "MVK_CONFIG_SHOULD_MAXIMIZE_CONCURRENT_COMPILATION": "1",
            "MVK_CONFIG_RESUME_LOST_DEVICE": "1",
            "MVK_CONFIG_LOG_LEVEL": "2",
            "VK_DRIVER_FILES": f"{os.environ.get('HOMEBREW_PREFIX') or ('/opt/homebrew' if Path('/opt/homebrew').is_dir() else '/usr/local')}/etc/vulkan/icd.d/MoltenVK_icd.json",
            "TOTK_SHADER_CACHE": str(ROOT / "work" / "build" / "shader-cache"),
            "TOTK_PIPELINE_CACHE": str(dst_pcache),
            "MLB_EXEFS": str(ROOT / "work" / "update" / "exefs"),
            "MLB_ROMFS": str(ROOT / "work" / "romfs" / "romfs"),
            "MLB_PROFILE": str(ROOT / "work" / "profile"),
        },
    }
    with open(CONTENTS / "Info.plist", "wb") as f:
        plistlib.dump(plist, f)

    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(APP)], check=True)
    subprocess.run(["touch", str(APP)], check=True)
    print(f"Created {APP}")


if __name__ == "__main__":
    main()
