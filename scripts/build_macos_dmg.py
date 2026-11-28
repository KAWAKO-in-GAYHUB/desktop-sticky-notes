from __future__ import annotations

import importlib.util
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path


EXPECTED_PYTHON = Path("/Users/kawako/opt/anaconda3/envs/note/bin/python")
APP_NAME = "DesktopStickyNotes"
VERSION = "0.1.0"

ROOT_DIR = Path(__file__).resolve().parents[1]
BUILD_DIR = ROOT_DIR / "build"
DIST_DIR = ROOT_DIR / "dist"
MACOS_BUILD_DIR = BUILD_DIR / "macos"
PYINSTALLER_BUILD_DIR = BUILD_DIR / "pyinstaller"
ICONSET_DIR = MACOS_BUILD_DIR / f"{APP_NAME}.iconset"
ICNS_PATH = MACOS_BUILD_DIR / f"{APP_NAME}.icns"
DMG_ROOT_DIR = MACOS_BUILD_DIR / "dmg-root"

SOURCE_ICON = ROOT_DIR / "img.png"
ENTRYPOINT = ROOT_DIR / "main.py"
APP_PATH = DIST_DIR / f"{APP_NAME}.app"
DMG_PATH = DIST_DIR / f"{APP_NAME}-{VERSION}.dmg"

SIPS = Path("/usr/bin/sips")
ICONUTIL = Path("/usr/bin/iconutil")
CODESIGN = Path("/usr/bin/codesign")
HDIUTIL = Path("/usr/bin/hdiutil")
SRGB_PROFILE = Path("/System/Library/ColorSync/Profiles/sRGB Profile.icc")


def main() -> int:
    ensure_expected_python()
    ensure_inputs()
    ensure_pyinstaller()

    build_icns()
    build_app()
    update_bundle_metadata()
    sign_app()
    build_dmg()
    verify_outputs()

    print(f"Built app: {APP_PATH}")
    print(f"Built DMG: {DMG_PATH}")
    return 0


def ensure_expected_python() -> None:
    actual = Path(sys.executable)
    if actual.resolve() != EXPECTED_PYTHON.resolve():
        raise SystemExit(
            "Use the configured conda Python to build this app:\n"
            f"  {EXPECTED_PYTHON} {Path(__file__).relative_to(ROOT_DIR)}\n\n"
            f"Current Python is:\n  {actual}"
        )


def ensure_inputs() -> None:
    for path in (SOURCE_ICON, ENTRYPOINT):
        if not path.exists():
            raise SystemExit(f"Missing required file: {path}")

    for tool in (SIPS, ICONUTIL, CODESIGN, HDIUTIL, SRGB_PROFILE):
        if not tool.exists():
            raise SystemExit(f"Missing required macOS build input: {tool}")


def ensure_pyinstaller() -> None:
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit(
            "PyInstaller is not installed in the build environment.\n"
            f"Install it with:\n  {EXPECTED_PYTHON} -m pip install -r requirements-build.txt"
        )


def build_icns() -> None:
    if ICONSET_DIR.exists():
        shutil.rmtree(ICONSET_DIR)
    ICONSET_DIR.mkdir(parents=True)

    icon_sizes = {
        "icon_16x16.png": 16,
        "icon_16x16@2x.png": 32,
        "icon_32x32.png": 32,
        "icon_32x32@2x.png": 64,
        "icon_128x128.png": 128,
        "icon_128x128@2x.png": 256,
        "icon_256x256.png": 256,
        "icon_256x256@2x.png": 512,
        "icon_512x512.png": 512,
        "icon_512x512@2x.png": 1024,
    }
    for filename, size in icon_sizes.items():
        run(
            [
                SIPS,
                "-s",
                "format",
                "png",
                "-s",
                "dpiWidth",
                "72",
                "-s",
                "dpiHeight",
                "72",
                "--matchTo",
                SRGB_PROFILE,
                "-z",
                str(size),
                str(size),
                str(SOURCE_ICON),
                "--out",
                str(ICONSET_DIR / filename),
            ]
        )

    if ICNS_PATH.exists():
        ICNS_PATH.unlink()
    try:
        run([ICONUTIL, "-c", "icns", "-o", str(ICNS_PATH), str(ICONSET_DIR)])
    except subprocess.CalledProcessError:
        print(
            "iconutil could not convert the iconset; falling back to PySide6 ICNS output.",
            flush=True,
        )
        build_icns_with_qt()


def build_icns_with_qt() -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter

    source = QImage(str(SOURCE_ICON)).convertToFormat(QImage.Format.Format_ARGB32)
    if source.isNull():
        raise SystemExit(f"Could not read icon image: {SOURCE_ICON}")

    canvas_size = 1024
    canvas = QImage(canvas_size, canvas_size, QImage.Format.Format_ARGB32)
    canvas.fill(Qt.GlobalColor.transparent)

    scaled = source.scaled(
        canvas_size,
        canvas_size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = (canvas.width() - scaled.width()) // 2
    y = (canvas.height() - scaled.height()) // 2

    painter = QPainter(canvas)
    painter.drawImage(x, y, scaled)
    painter.end()

    if not canvas.save(str(ICNS_PATH), "ICNS"):
        raise SystemExit(f"Could not create ICNS file: {ICNS_PATH}")


def build_app() -> None:
    if APP_PATH.exists():
        shutil.rmtree(APP_PATH)

    run(
        [
            Path(sys.executable),
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--windowed",
            "--name",
            APP_NAME,
            "--icon",
            str(ICNS_PATH),
            "--add-data",
            f"{SOURCE_ICON}:.",
            "--collect-submodules",
            "pynput",
            "--distpath",
            str(DIST_DIR),
            "--workpath",
            str(PYINSTALLER_BUILD_DIR),
            "--specpath",
            str(PYINSTALLER_BUILD_DIR),
            str(ENTRYPOINT),
        ]
    )


def update_bundle_metadata() -> None:
    resources_dir = APP_PATH / "Contents" / "Resources"
    plist_path = APP_PATH / "Contents" / "Info.plist"
    resources_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ICNS_PATH, resources_dir / f"{APP_NAME}.icns")

    with plist_path.open("rb") as plist_file:
        plist = plistlib.load(plist_file)

    plist["CFBundleDisplayName"] = APP_NAME
    plist["CFBundleName"] = APP_NAME
    plist["CFBundleIconFile"] = f"{APP_NAME}.icns"
    plist["CFBundleShortVersionString"] = VERSION
    plist["CFBundleVersion"] = VERSION
    plist["NSHighResolutionCapable"] = True

    with plist_path.open("wb") as plist_file:
        plistlib.dump(plist, plist_file)


def sign_app() -> None:
    run([CODESIGN, "--force", "--deep", "--sign", "-", str(APP_PATH)])


def build_dmg() -> None:
    if DMG_ROOT_DIR.exists():
        shutil.rmtree(DMG_ROOT_DIR)
    DMG_ROOT_DIR.mkdir(parents=True)

    shutil.copytree(APP_PATH, DMG_ROOT_DIR / f"{APP_NAME}.app", symlinks=True)
    (DMG_ROOT_DIR / "Applications").symlink_to("/Applications")

    if DMG_PATH.exists():
        DMG_PATH.unlink()

    run(
        [
            HDIUTIL,
            "create",
            "-volname",
            APP_NAME,
            "-srcfolder",
            str(DMG_ROOT_DIR),
            "-ov",
            "-format",
            "UDZO",
            str(DMG_PATH),
        ]
    )


def verify_outputs() -> None:
    required_paths = [
        APP_PATH,
        APP_PATH / "Contents" / "Resources" / f"{APP_NAME}.icns",
        DMG_PATH,
    ]
    for path in required_paths:
        if not path.exists():
            raise SystemExit(f"Expected build output was not created: {path}")

    plist_path = APP_PATH / "Contents" / "Info.plist"
    with plist_path.open("rb") as plist_file:
        plist = plistlib.load(plist_file)
    if plist.get("CFBundleIconFile") != f"{APP_NAME}.icns":
        raise SystemExit("Info.plist does not point to the generated app icon.")


def run(command: list[object]) -> None:
    printable = " ".join(str(part) for part in command)
    print(f"+ {printable}", flush=True)
    subprocess.run([str(part) for part in command], cwd=ROOT_DIR, check=True)


if __name__ == "__main__":
    raise SystemExit(main())
