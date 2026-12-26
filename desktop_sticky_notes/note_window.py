from __future__ import annotations

import sys
from typing import Protocol

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import (
    QAction,
    QColor,
    QKeySequence,
    QShortcut,
    QTextOption,
)
from PySide6.QtWidgets import (
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QTextEdit,
)

from .config import AppSettings


BASE_FONT_SIZE = 15


class NoteController(Protocol):
    shutting_down: bool

    def create_note(self) -> None: ...

    def note_closed(self, note: "StickyNoteWindow") -> None: ...

    def save_note(self, note: "StickyNoteWindow") -> None: ...

    def set_note_color(self, note: "StickyNoteWindow") -> None: ...

    def open_settings(self) -> None: ...

    def request_exit(self) -> None: ...


class StickyNoteWindow(QMainWindow):
    def __init__(self, controller: NoteController, settings: AppSettings) -> None:
        super().__init__()
        self.controller = controller
        self.note_color = settings.note_color
        self._close_confirmed = False

        self.editor = QTextEdit(self)
        self.editor.setAcceptRichText(False)
        self.editor.setPlaceholderText("输入便签内容...")
        self.editor.setPlainText("")
        font = self.editor.font()
        font.setPointSize(BASE_FONT_SIZE)
        self.editor.setFont(font)
        self.editor.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.editor.viewport().installEventFilter(self)
        self.editor.setContextMenuPolicy(Qt.CustomContextMenu)
        self.editor.customContextMenuRequested.connect(self._show_context_menu)
        self.setCentralWidget(self.editor)

        self.setWindowTitle("桌面便签")
        self.resize(*settings.note_size)
        self.setMinimumSize(240, 160)
        self.setWindowOpacity(settings.opacity)
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self._apply_color(self.note_color)

        self._new_shortcut = QShortcut(QKeySequence(settings.new_note_hotkey), self)
        if sys.platform == "win32":
            self._new_shortcut.setAutoRepeat(False)
        self._new_shortcut.activated.connect(self.controller.create_note)

    def current_text(self) -> str:
        return self.editor.toPlainText()

    def apply_local_color(self, color: str) -> None:
        self.note_color = color
        self._apply_color(color)

    def update_new_note_shortcut(self, hotkey_text: str) -> None:
        self._new_shortcut.setKey(QKeySequence(hotkey_text))

    def set_local_shortcut_enabled(self, enabled: bool) -> None:
        self._new_shortcut.setEnabled(enabled)

    def force_close(self) -> None:
        self._close_confirmed = True
        self.close()

    def eventFilter(self, watched: object, event: QEvent) -> bool:
        if watched is self.editor.viewport() and event.type() == QEvent.MouseButtonDblClick:
            if getattr(event, "button", lambda: None)() == Qt.LeftButton:
                self.confirm_close()
                return True
        return super().eventFilter(watched, event)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self.controller.shutting_down or self._close_confirmed:
            event.accept()
            self.controller.note_closed(self)
            return

        if self._ask_close_confirmation():
            self._close_confirmed = True
            event.accept()
            self.controller.note_closed(self)
        else:
            event.ignore()

    def confirm_close(self) -> None:
        if self._ask_close_confirmation():
            self.force_close()

    def _ask_close_confirmation(self) -> bool:
        result = QMessageBox.question(
            self,
            "关闭便签",
            "确认关闭当前便签吗？未保存的内容会消失。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return result == QMessageBox.Yes

    def _show_context_menu(self, position) -> None:
        menu = QMenu(self)

        save_action = QAction("保存当前便签为文本文件...", self)
        save_action.triggered.connect(lambda: self.controller.save_note(self))
        menu.addAction(save_action)

        color_action = QAction("修改当前便签颜色...", self)
        color_action.triggered.connect(lambda: self.controller.set_note_color(self))
        menu.addAction(color_action)

        opacity_action = QAction("修改当前便签透明度...", self)
        opacity_action.triggered.connect(self._set_opacity)
        menu.addAction(opacity_action)

        menu.addSeparator()

        new_action = QAction("新建便签", self)
        new_action.triggered.connect(self.controller.create_note)
        menu.addAction(new_action)

        settings_action = QAction("全局设置...", self)
        settings_action.triggered.connect(self.controller.open_settings)
        menu.addAction(settings_action)

        exit_action = QAction("退出便签程序...", self)
        exit_action.triggered.connect(self.controller.request_exit)
        menu.addAction(exit_action)

        menu.addSeparator()
        standard_menu = self.editor.createStandardContextMenu()
        for action in standard_menu.actions():
            menu.addAction(action)

        menu.exec(self.editor.mapToGlobal(position))

    def _set_opacity(self) -> None:
        value, accepted = QInputDialog.getDouble(
            self,
            "修改透明度",
            "透明度（0.20 - 1.00）",
            self.windowOpacity(),
            0.2,
            1.0,
            2,
        )
        if accepted:
            self.setWindowOpacity(value)

    def _apply_color(self, color: str) -> None:
        text_color = _readable_text_color(color)
        self.editor.setStyleSheet(
            "QTextEdit {"
            f"background: {color};"
            f"color: {text_color};"
            "border: 0;"
            "padding: 10px;"
            "}"
        )


def _readable_text_color(background: str) -> str:
    color = QColor(background)
    if not color.isValid():
        return "#202124"
    brightness = (color.red() * 299 + color.green() * 587 + color.blue() * 114) / 1000
    return "#202124" if brightness > 150 else "#f8f8f2"
