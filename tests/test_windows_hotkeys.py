import os
import sys
import unittest
from contextlib import ExitStack
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from desktop_sticky_notes import app, hotkeys
from desktop_sticky_notes.config import AppSettings

if sys.platform == "win32":
    from pynput import keyboard
    from pynput._util.win32 import SystemHook


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class WindowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setQuitOnLastWindowClosed(False)

    def setUp(self):
        # Keep pynput's real thread and message loop, replace both OS hook calls.
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.install = stack.enter_context(patch.object(SystemHook, "_SetWindowsHookEx", return_value=1))
        self.uninstall = stack.enter_context(patch.object(SystemHook, "_UnhookWindowsHookEx"))
        stack.enter_context(patch.object(QSystemTrayIcon, "isSystemTrayAvailable", return_value=True))
        stack.enter_context(patch.object(QSystemTrayIcon, "show"))
        settings = replace(AppSettings.defaults(), new_note_hotkey="F3")
        stack.enter_context(patch.object(app, "load_settings", return_value=settings))

    def start(self):
        self.c = app.StickyNotesController(self.qt)
        self.addCleanup(self.qt.removeEventFilter, self.c)
        self.addCleanup(self.c._shutdown_for_exit)
        self.c.start()
        self.note = next(iter(self.c.notes))

    def press(self, key, global_active):
        self.note.activateWindow()
        self.note.editor.setFocus()
        self.qt.processEvents()
        self.assertTrue(self.note.editor.hasFocus())
        count = len(self.c.notes)
        if global_active:
            listener = self.c.hotkeys._listener
            code = keyboard.Key[key.lower()]
            listener.on_press(code)
            listener.on_press(code)
            listener.on_release(code)
        QTest.keyClick(self.note.editor, getattr(Qt.Key, "Key_" + key))
        self.qt.processEvents()
        self.assertEqual(len(self.c.notes), count + 1)
        for note in self.c.notes:
            self.assertEqual(note._new_shortcut.isEnabled(), not global_active)
            self.assertFalse(note._new_shortcut.autoRepeat())
            self.assertEqual(note._new_shortcut.key().toString(), key)

    def test_global_and_reload(self):
        self.start()
        self.press("F3", True)
        for key in ("F4", "F3"):
            old = self.c.hotkeys._listener
            self.c.settings = replace(self.c.settings, new_note_hotkey=key)
            self.c._restart_hotkey()
            self.assertFalse(old.is_alive())
            old.on_press(keyboard.Key.f3)
            self.press(key, True)
        self.assertEqual(self.uninstall.call_count, 2)

    def test_failure_and_recovery(self):
        self.install.return_value = 0
        self.start()
        self.press("F3", False)
        self.install.return_value = 1
        self.c._restart_hotkey()
        self.press("F3", True)
        self.install.return_value = 0
        self.c._restart_hotkey()
        self.press("F3", False)

    def test_listener_exits_early(self):
        with patch.object(keyboard.Listener, "_run", return_value=None):
            self.start()
            self.press("F3", False)

    def test_menus(self):
        self.start()
        def create(menu):
            next(a for a in menu.actions() if a.text() == "新建便签").trigger()

        def select_new_note():
            menu = self.note.findChild(QMenu)
            menu.close()
            create(menu)

        QTimer.singleShot(0, select_new_note)
        self.note._show_context_menu(QPoint())
        self.assertEqual(len(self.c.notes), 2)
        create(self.c._tray_menu)
        self.assertEqual(len(self.c.notes), 3)

    def test_mutex(self):
        name = "Local\\StickyNotesTest-" + uuid4().hex
        with app.windows_single_instance(name) as first:
            self.assertTrue(first)
            with app.windows_single_instance(name) as second:
                self.assertFalse(second)
        with app.windows_single_instance(name) as third:
            self.assertTrue(third)

    def test_mac_logic(self):
        with patch.object(sys, "platform", "darwin"), patch.object(
            hotkeys.GlobalHotkeyManager, "_start_carbon", return_value=True
        ) as carbon:
            self.start()
            carbon.assert_called_once_with("F3")
            self.assertEqual(hotkeys.to_carbon_hotkey("F2"), (120, 0))
            self.assertTrue(self.note._new_shortcut.isEnabled())
            self.assertTrue(self.note._new_shortcut.autoRepeat())
            self.assertIsNone(self.c.tray_icon)
            self.install.assert_not_called()
