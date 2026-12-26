from __future__ import annotations

import ctypes
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QFileDialog,
    QMenu,
    QMessageBox,
    QStyle,
    QSystemTrayIcon,
)

from .config import AppSettings, ensure_save_dir, load_settings, save_settings
from .hotkeys import GlobalHotkeyManager
from .note_window import StickyNoteWindow
from .settings_dialog import SettingsDialog


APP_ICON_NAME = "img.png"


@contextmanager
def windows_single_instance(name: str = r"Local\DesktopStickyNotes"):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.CreateMutexW(None, False, name)
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    # The open handle keeps the named object alive without taking ownership.
    try:
        yield error != 183  # ERROR_ALREADY_EXISTS
    finally:
        kernel.CloseHandle(handle)


class StickyNotesController(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self.settings = load_settings()
        self.notes: set[StickyNoteWindow] = set()
        self.shutting_down = False
        self._cascade_offset = 0

        self.hotkeys = GlobalHotkeyManager(self)
        self.hotkeys.activated.connect(self.create_note)
        self._restart_hotkey()

        self.app.installEventFilter(self)
        self.app.aboutToQuit.connect(self.hotkeys.stop)

        self.tray_icon: QSystemTrayIcon | None = None
        if sys.platform == "win32":
            self._setup_windows_tray()

    def start(self) -> None:
        self.create_note()

    def create_note(self) -> None:
        note = StickyNoteWindow(self, self.settings)
        note.set_local_shortcut_enabled(self._local_shortcut_enabled)
        self.notes.add(note)
        self._place_note(note)
        note.show()
        note.raise_()
        note.activateWindow()

    def note_closed(self, note: StickyNoteWindow) -> None:
        self.notes.discard(note)

    def save_note(self, note: StickyNoteWindow) -> None:
        try:
            save_dir = ensure_save_dir(self.settings)
        except OSError as exc:
            QMessageBox.warning(note, "保存失败", f"无法创建默认保存目录：\n{exc}")
            return

        default_name = f"note-{datetime.now().strftime('%Y%m%d-%H%M%S')}.txt"
        default_path = save_dir / default_name
        selected, _ = QFileDialog.getSaveFileName(
            note,
            "保存当前便签为文本文件",
            str(default_path),
            "文本文件 (*.txt);;所有文件 (*)",
        )
        if not selected:
            return

        path = Path(selected)
        if path.suffix.lower() != ".txt":
            path = path.with_suffix(".txt")

        try:
            path.write_text(note.current_text(), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(note, "保存失败", f"无法写入文件：\n{exc}")
            return

        QMessageBox.information(note, "保存成功", f"已保存到：\n{path}")

    def set_note_color(self, note: StickyNoteWindow) -> None:
        color = QColorDialog.getColor(QColor(note.note_color), note, "选择当前便签颜色")
        if color.isValid():
            note.apply_local_color(color.name())

    def open_settings(self) -> None:
        parent = next(iter(self.notes), None)
        dialog = SettingsDialog(self.settings, parent)
        if dialog.exec() != SettingsDialog.Accepted:
            return

        new_settings = dialog.selected_settings()
        try:
            save_settings(new_settings)
        except OSError as exc:
            QMessageBox.warning(
                parent,
                "设置未保存",
                "设置已在当前运行中生效，但无法写入配置文件。\n\n"
                f"错误信息：\n{exc}",
            )

        self.settings = new_settings
        self._restart_hotkey()
        self._update_tray_tooltip()

    def _restart_hotkey(self) -> None:
        active = self.hotkeys.restart(self.settings.new_note_hotkey)
        self._local_shortcut_enabled = sys.platform != "win32" or not active
        for note in self.notes:
            note.update_new_note_shortcut(self.settings.new_note_hotkey)
            note.set_local_shortcut_enabled(self._local_shortcut_enabled)

    def request_exit(self) -> None:
        if not self._confirm_exit():
            return

        self._shutdown_and_quit()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.app and event.type() == QEvent.Quit and not self.shutting_down:
            if not self._confirm_exit():
                event.ignore()
                return True
            self._shutdown_for_exit()
            return False
        return super().eventFilter(watched, event)

    def _shutdown_and_quit(self) -> None:
        self._shutdown_for_exit()
        self.app.quit()

    def _shutdown_for_exit(self) -> None:
        self.shutting_down = True
        self.hotkeys.stop()
        if self.tray_icon is not None:
            self.tray_icon.hide()
        for note in list(self.notes):
            note.force_close()

    def _setup_windows_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        icon = self.app.windowIcon()
        if icon.isNull():
            icon = self.app.style().standardIcon(QStyle.SP_FileIcon)

        tray = QSystemTrayIcon(icon, self)
        menu = QMenu()
        menu.addAction("新建便签", self.create_note)
        menu.addAction("显示所有便签", self._show_all_or_create_note)
        menu.addAction("全局设置", self.open_settings)
        menu.addSeparator()
        menu.addAction("退出便签程序", self.request_exit)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        self._tray_menu = menu
        self.tray_icon = tray
        self._update_tray_tooltip()
        tray.show()

    def _update_tray_tooltip(self) -> None:
        if self.tray_icon is not None:
            self.tray_icon.setToolTip(f"桌面便签 ({self.settings.new_note_hotkey})")

    def _show_all_or_create_note(self) -> None:
        if not self.notes:
            self.create_note()
            return
        for note in list(self.notes):
            note.showNormal()
            note.raise_()
            note.activateWindow()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._show_all_or_create_note()

    def _confirm_exit(self) -> bool:
        parent = next(iter(self.notes), None)
        result = QMessageBox.question(
            parent,
            "退出便签程序",
            "退出后，所有已存在的便签都会消失。\n\n请确认已经保存重要便签内容。是否继续退出？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return result == QMessageBox.Yes

    def _place_note(self, note: StickyNoteWindow) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return

        available = screen.availableGeometry()
        x = available.x() + 80 + self._cascade_offset
        y = available.y() + 80 + self._cascade_offset
        note.move(x, y)
        self._cascade_offset = (self._cascade_offset + 28) % 196


def main() -> int:
    if sys.platform == "win32":
        with windows_single_instance() as first:
            return _run_app() if first else 0
    return _run_app()


def _run_app() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("桌面便签")
    app.setOrganizationName("DesktopStickyNotes")
    app.setQuitOnLastWindowClosed(False)
    apply_app_icon(app)

    controller = StickyNotesController(app)
    controller.start()

    return app.exec()


def apply_app_icon(app: QApplication) -> None:
    icon_path = resource_path(APP_ICON_NAME)
    if not icon_path.exists():
        return

    icon = QIcon(str(icon_path))
    if not icon.isNull():
        app.setWindowIcon(icon)

    if sys.platform == "darwin":
        set_macos_dock_icon(icon_path)


def resource_path(name: str) -> Path:
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        return Path(bundle_dir) / name
    return Path(__file__).resolve().parent.parent / name


def set_macos_dock_icon(icon_path: Path) -> None:
    try:
        from AppKit import NSApplication, NSImage
    except Exception:
        return

    image = NSImage.alloc().initWithContentsOfFile_(str(icon_path))
    if image is None:
        return

    NSApplication.sharedApplication().setApplicationIconImage_(image)
