from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QKeySequenceEdit,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
    QColorDialog,
)

from .config import AppSettings


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("全局设置")
        self.setModal(True)
        self._color = settings.note_color

        self.save_dir_edit = QLineEdit()
        self.browse_button = QPushButton("选择...")
        self.color_button = QPushButton()
        self.width_spin = QSpinBox()
        self.height_spin = QSpinBox()
        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_label = QLabel()
        self.hotkey_edit = QKeySequenceEdit()

        self.width_spin.setRange(240, 1400)
        self.height_spin.setRange(160, 1000)
        self.opacity_slider.setRange(20, 100)
        self.color_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        self.browse_button.clicked.connect(self._choose_save_dir)
        self.color_button.clicked.connect(self._choose_color)
        self.opacity_slider.valueChanged.connect(self._update_opacity_label)

        form = QFormLayout()
        form.addRow("默认保存位置", self._path_row())
        form.addRow("默认便签颜色", self.color_button)
        form.addRow("默认宽度", self.width_spin)
        form.addRow("默认高度", self.height_spin)
        form.addRow("默认透明度", self._opacity_row())
        form.addRow("新建便签快捷键", self.hotkey_edit)

        self.reset_button = QPushButton("恢复初始化设置")
        self.reset_button.clicked.connect(lambda: self.apply_settings(AppSettings.defaults()))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.reset_button, alignment=Qt.AlignLeft)
        layout.addWidget(buttons)

        self.apply_settings(settings)

    def selected_settings(self) -> AppSettings:
        sequence = self.hotkey_edit.keySequence().toString(QKeySequence.PortableText)
        return AppSettings(
            save_dir=self.save_dir_edit.text().strip() or AppSettings.defaults().save_dir,
            note_color=self._color,
            note_size=(self.width_spin.value(), self.height_spin.value()),
            opacity=self.opacity_slider.value() / 100,
            new_note_hotkey=sequence or AppSettings.defaults().new_note_hotkey,
        )

    def apply_settings(self, settings: AppSettings) -> None:
        self._color = settings.note_color
        self.save_dir_edit.setText(settings.save_dir)
        self.width_spin.setValue(settings.note_size[0])
        self.height_spin.setValue(settings.note_size[1])
        self.opacity_slider.setValue(int(settings.opacity * 100))
        self.hotkey_edit.setKeySequence(QKeySequence(settings.new_note_hotkey))
        self._refresh_color_button()
        self._update_opacity_label(self.opacity_slider.value())

    def _path_row(self) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.save_dir_edit)
        layout.addWidget(self.browse_button)
        return row

    def _opacity_row(self) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.opacity_slider)
        layout.addWidget(self.opacity_label)
        return row

    def _choose_save_dir(self) -> None:
        current = self.save_dir_edit.text().strip()
        start_dir = current if current else str(Path.home())
        selected = QFileDialog.getExistingDirectory(self, "选择默认保存位置", start_dir)
        if selected:
            self.save_dir_edit.setText(selected)

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._color), self, "选择默认便签颜色")
        if color.isValid():
            self._color = color.name()
            self._refresh_color_button()

    def _refresh_color_button(self) -> None:
        self.color_button.setText(self._color)
        self.color_button.setStyleSheet(
            f"QPushButton {{ background: {self._color}; min-width: 88px; }}"
        )

    def _update_opacity_label(self, value: int) -> None:
        self.opacity_label.setText(f"{value}%")
