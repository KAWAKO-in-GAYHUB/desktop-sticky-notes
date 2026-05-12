from __future__ import annotations

import re
from typing import Protocol

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QKeySequence,
    QShortcut,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextListFormat,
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
HEADING_SIZES = {
    1: 28,
    2: 24,
    3: 21,
    4: 18,
    5: 16,
    6: 15,
}
HEADING_PATTERN = re.compile(r"^(#{1,6})\s+")
UNORDERED_LIST_PATTERN = re.compile(r"^[-+*]\s+")
ORDERED_LIST_PATTERN = re.compile(r"^\d+[.)]\s+")
INLINE_CODE_PATTERN = re.compile(r"`([^`\n]+)`")
BOLD_PATTERN = re.compile(r"(\*\*|__)(\S(?:.*?\S)?)\1")
ITALIC_ASTERISK_PATTERN = re.compile(r"(?<!\*)\*(?!\*)(\S(?:.*?\S)?)(?<!\*)\*(?!\*)")
ITALIC_UNDERSCORE_PATTERN = re.compile(r"(?<!_)_(?!_)(\S(?:.*?\S)?)(?<!_)_(?!_)")


class NoteController(Protocol):
    shutting_down: bool

    def create_note(self) -> None: ...

    def note_closed(self, note: "StickyNoteWindow") -> None: ...

    def save_note(self, note: "StickyNoteWindow") -> None: ...

    def set_note_color(self, note: "StickyNoteWindow") -> None: ...

    def open_settings(self) -> None: ...

    def request_exit(self) -> None: ...


class MarkdownTextEdit(QTextEdit):
    def __init__(self, parent: QMainWindow | None = None) -> None:
        super().__init__(parent)
        self._applying_markdown_shortcut = False

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        pressed_return = event.key() in {Qt.Key_Return, Qt.Key_Enter}
        super().keyPressEvent(event)

        if pressed_return and not event.modifiers() & Qt.ShiftModifier:
            self._reset_current_block_format()
            return

        if event.text():
            self._apply_current_block_markdown_shortcut()

    def insertFromMimeData(self, source) -> None:  # type: ignore[override]
        if source.hasText():
            self.textCursor().insertText(source.text(), _normal_char_format())
        else:
            super().insertFromMimeData(source)
        self._apply_current_block_markdown_shortcut()

    def _apply_current_block_markdown_shortcut(self) -> None:
        if self._applying_markdown_shortcut:
            return

        self._applying_markdown_shortcut = True
        try:
            self._apply_block_markdown_shortcut()
            self._apply_inline_markdown_shortcuts()
        finally:
            self._applying_markdown_shortcut = False

    def _apply_block_markdown_shortcut(self) -> None:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return

        block = cursor.block()
        text = block.text()

        heading_match = HEADING_PATTERN.match(text)
        if heading_match is not None:
            self._apply_heading(block, len(heading_match.group(1)), heading_match.end())
            return

        unordered_match = UNORDERED_LIST_PATTERN.match(text)
        if unordered_match is not None:
            self._apply_list(block, unordered_match.end(), QTextListFormat.Style.ListDisc)
            return

        ordered_match = ORDERED_LIST_PATTERN.match(text)
        if ordered_match is not None:
            self._apply_list(block, ordered_match.end(), QTextListFormat.Style.ListDecimal)

    def _apply_heading(self, block, level: int, marker_length: int) -> None:
        cursor = self.textCursor()
        old_position = cursor.position()
        new_position = max(block.position(), old_position - marker_length)

        self._remove_block_prefix(block, marker_length)

        block_cursor = QTextCursor(block)
        block_format = block_cursor.blockFormat()
        block_format.setHeadingLevel(level)
        block_cursor.setBlockFormat(block_format)

        block_cursor.select(QTextCursor.BlockUnderCursor)
        block_cursor.mergeCharFormat(_heading_char_format(level))

        cursor.setPosition(new_position)
        cursor.setCharFormat(_heading_char_format(level))
        self.setTextCursor(cursor)

    def _apply_list(self, block, marker_length: int, style: QTextListFormat.Style) -> None:
        cursor = self.textCursor()
        old_position = cursor.position()
        new_position = max(block.position(), old_position - marker_length)

        self._remove_block_prefix(block, marker_length)

        block_cursor = QTextCursor(block)
        block_cursor.setBlockFormat(QTextBlockFormat())
        list_format = QTextListFormat()
        list_format.setStyle(style)
        list_format.setIndent(1)
        block_cursor.createList(list_format)
        block_cursor.setCharFormat(_normal_char_format())

        cursor.setPosition(new_position)
        cursor.setCharFormat(_normal_char_format())
        self.setTextCursor(cursor)

    def _remove_block_prefix(self, block, length: int) -> None:
        marker_cursor = QTextCursor(block)
        marker_cursor.setPosition(block.position())
        marker_cursor.setPosition(block.position() + length, QTextCursor.KeepAnchor)
        marker_cursor.removeSelectedText()

    def _apply_inline_markdown_shortcuts(self) -> None:
        while self._apply_inline_pattern(INLINE_CODE_PATTERN, "`", _inline_code_format()):
            pass
        while self._apply_inline_pattern(BOLD_PATTERN, None, _bold_char_format()):
            pass
        while self._apply_inline_pattern(ITALIC_ASTERISK_PATTERN, "*", _italic_char_format()):
            pass
        while self._apply_inline_pattern(ITALIC_UNDERSCORE_PATTERN, "_", _italic_char_format()):
            pass

    def _apply_inline_pattern(
        self,
        pattern: re.Pattern[str],
        literal_marker: str | None,
        char_format: QTextCharFormat,
    ) -> bool:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return False

        block = cursor.block()
        text = block.text()
        match = pattern.search(text)
        if match is None:
            return False

        if literal_marker is None:
            opening = match.group(1)
            content_start = match.start(2)
            content_end = match.end(2)
            closing_length = len(opening)
            opening_length = len(opening)
        else:
            content_start = match.start(1)
            content_end = match.end(1)
            opening_length = len(literal_marker)
            closing_length = len(literal_marker)

        block_position = block.position()
        old_position = cursor.position()
        closing_start = block_position + content_end
        opening_start = block_position + content_start - opening_length

        edit_cursor = QTextCursor(block)
        edit_cursor.beginEditBlock()
        edit_cursor.setPosition(closing_start)
        edit_cursor.setPosition(closing_start + closing_length, QTextCursor.KeepAnchor)
        edit_cursor.removeSelectedText()
        edit_cursor.setPosition(opening_start)
        edit_cursor.setPosition(opening_start + opening_length, QTextCursor.KeepAnchor)
        edit_cursor.removeSelectedText()

        content_cursor = QTextCursor(block)
        content_cursor.setPosition(block_position + content_start - opening_length)
        content_cursor.setPosition(
            block_position + content_end - opening_length,
            QTextCursor.KeepAnchor,
        )
        content_cursor.mergeCharFormat(char_format)
        edit_cursor.endEditBlock()

        new_position = max(block.position(), old_position - opening_length - closing_length)
        cursor.setPosition(new_position)
        cursor.setCharFormat(_normal_char_format())
        self.setTextCursor(cursor)
        return True

    def _reset_current_block_format(self) -> None:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return

        block_format = QTextBlockFormat(cursor.blockFormat())
        block_format.setHeadingLevel(0)
        cursor.setBlockFormat(block_format)
        cursor.setCharFormat(_normal_char_format())
        self.setTextCursor(cursor)


class StickyNoteWindow(QMainWindow):
    def __init__(self, controller: NoteController, settings: AppSettings) -> None:
        super().__init__()
        self.controller = controller
        self.note_color = settings.note_color
        self._close_confirmed = False

        self.editor = MarkdownTextEdit(self)
        self.editor.setAcceptRichText(True)
        self.editor.setPlaceholderText("输入 Markdown 内容...")
        self.editor.setMarkdown("")
        font = self.editor.font()
        font.setPointSize(BASE_FONT_SIZE)
        self.editor.setFont(font)
        self.editor.setCurrentCharFormat(_normal_char_format())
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
        self._new_shortcut.activated.connect(self.controller.create_note)

    def current_markdown(self) -> str:
        if hasattr(self.editor, "toMarkdown"):
            return self.editor.toMarkdown()
        return self.editor.toPlainText()

    def apply_local_color(self, color: str) -> None:
        self.note_color = color
        self._apply_color(color)

    def update_new_note_shortcut(self, hotkey_text: str) -> None:
        self._new_shortcut.setKey(QKeySequence(hotkey_text))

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

        save_action = QAction("保存当前便签为 Markdown 文件...", self)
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


def _heading_char_format(level: int) -> QTextCharFormat:
    text_format = QTextCharFormat()
    text_format.setFontPointSize(HEADING_SIZES.get(level, BASE_FONT_SIZE))
    text_format.setFontWeight(QFont.Bold)
    return text_format


def _normal_char_format() -> QTextCharFormat:
    text_format = QTextCharFormat()
    text_format.setFontPointSize(BASE_FONT_SIZE)
    text_format.setFontWeight(QFont.Normal)
    text_format.setFontItalic(False)
    text_format.setFontFixedPitch(False)
    return text_format


def _bold_char_format() -> QTextCharFormat:
    text_format = QTextCharFormat()
    text_format.setFontWeight(QFont.Bold)
    return text_format


def _italic_char_format() -> QTextCharFormat:
    text_format = QTextCharFormat()
    text_format.setFontItalic(True)
    return text_format


def _inline_code_format() -> QTextCharFormat:
    text_format = QTextCharFormat()
    text_format.setFontFamily("Menlo")
    text_format.setFontFixedPitch(True)
    text_format.setBackground(QColor("#ececec"))
    return text_format


def _readable_text_color(background: str) -> str:
    color = QColor(background)
    if not color.isValid():
        return "#202124"
    brightness = (color.red() * 299 + color.green() * 587 + color.blue() * 114) / 1000
    return "#202124" if brightness > 150 else "#f8f8f2"
