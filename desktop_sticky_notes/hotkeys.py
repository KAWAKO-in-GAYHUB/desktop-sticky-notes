from __future__ import annotations

import ctypes
import ctypes.util
import sys
import time
from typing import Callable

from PySide6.QtCore import QObject, Signal


CARBON_CMD = 1 << 8
CARBON_SHIFT = 1 << 9
CARBON_ALT = 1 << 11
CARBON_CTRL = 1 << 12

K_EVENT_CLASS_KEYBOARD = int.from_bytes(b"keyb", "big")
K_EVENT_HOTKEY_PRESSED = 5
HOTKEY_SIGNATURE = int.from_bytes(b"DStN", "big")

MAC_KEY_CODES = {
    "a": 0,
    "s": 1,
    "d": 2,
    "f": 3,
    "h": 4,
    "g": 5,
    "z": 6,
    "x": 7,
    "c": 8,
    "v": 9,
    "b": 11,
    "q": 12,
    "w": 13,
    "e": 14,
    "r": 15,
    "y": 16,
    "t": 17,
    "1": 18,
    "2": 19,
    "3": 20,
    "4": 21,
    "6": 22,
    "5": 23,
    "=": 24,
    "9": 25,
    "7": 26,
    "-": 27,
    "8": 28,
    "0": 29,
    "]": 30,
    "o": 31,
    "u": 32,
    "[": 33,
    "i": 34,
    "p": 35,
    "return": 36,
    "enter": 36,
    "l": 37,
    "j": 38,
    "'": 39,
    "k": 40,
    ";": 41,
    "\\": 42,
    ",": 43,
    "/": 44,
    "n": 45,
    "m": 46,
    ".": 47,
    "tab": 48,
    "space": 49,
    "`": 50,
    "delete": 51,
    "backspace": 51,
    "escape": 53,
    "esc": 53,
    "f1": 122,
    "f2": 120,
    "f3": 99,
    "f4": 118,
    "f5": 96,
    "f6": 97,
    "f7": 98,
    "f8": 100,
    "f9": 101,
    "f10": 109,
    "f11": 103,
    "f12": 111,
    "f13": 105,
    "f14": 107,
    "f15": 113,
    "f16": 106,
    "f17": 64,
    "f18": 79,
    "f19": 80,
    "f20": 90,
}


class EventTypeSpec(ctypes.Structure):
    _fields_ = [
        ("eventClass", ctypes.c_uint32),
        ("eventKind", ctypes.c_uint32),
    ]


class EventHotKeyID(ctypes.Structure):
    _fields_ = [
        ("signature", ctypes.c_uint32),
        ("id", ctypes.c_uint32),
    ]


EventHandlerProc = ctypes.CFUNCTYPE(
    ctypes.c_int32,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
)


class GlobalHotkeyManager(QObject):
    activated = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._listener = None
        self._hotkey = None
        self._carbon = None
        self._carbon_handler = None
        self._carbon_handler_ref = ctypes.c_void_p()
        self._carbon_hotkey_ref = ctypes.c_void_p()

    def restart(self, hotkey_text: str) -> bool:
        self.stop()
        if sys.platform == "darwin" and self._start_carbon(hotkey_text):
            return True

        try:
            from pynput import keyboard

            keys = keyboard.HotKey.parse(to_pynput_hotkey(hotkey_text))
            hotkey = keyboard.HotKey(keys, self._emit_activated)
            self._hotkey = hotkey
            self._listener = keyboard.Listener(
                on_press=self._for_canonical(hotkey, hotkey.press),
                on_release=self._for_canonical(hotkey, hotkey.release),
            )
            self._listener.daemon = True
            self._listener.start()
            if sys.platform == "win32" and not self._wait_for_windows_hook():
                raise RuntimeError("Windows 键盘钩子未就绪")
            return True
        except Exception as exc:  # noqa: BLE001 - GUI apps should degrade gracefully.
            self.stop()
            print(f"全局快捷键启动失败：{exc}", file=sys.stderr)
            return False

    def _wait_for_windows_hook(self) -> bool:
        from pynput._util.win32 import SystemHook

        # pynput marks the listener ready before SetWindowsHookEx returns.
        listener = self._listener
        deadline = time.monotonic() + 1.0
        while listener.is_alive() and time.monotonic() < deadline:
            hook = SystemHook._HOOKS.get(listener.ident)
            if hook is not None and hook._hook is not None:
                return bool(hook._hook) and listener.running and listener.is_alive()
            time.sleep(0.01)
        return False

    def stop(self) -> None:
        listener = self._listener
        self._listener = None
        self._hotkey = None
        if listener is not None:
            try:
                if sys.platform != "win32":
                    listener.stop()
                elif listener.is_alive():
                    listener.stop()
                    listener.join(timeout=1.0)
                    if listener.is_alive():
                        raise RuntimeError("Windows 键盘监听线程停止超时")
            except Exception as exc:  # noqa: BLE001
                print(f"全局快捷键停止失败：{exc}", file=sys.stderr)
        self._stop_carbon()

    def _start_carbon(self, hotkey_text: str) -> bool:
        parsed = to_carbon_hotkey(hotkey_text)
        if parsed is None:
            return False

        key_code, modifiers = parsed
        carbon_path = ctypes.util.find_library("Carbon")
        if carbon_path is None:
            return False

        try:
            self._carbon = ctypes.CDLL(carbon_path)
            self._configure_carbon_signatures()
            self._carbon_handler = EventHandlerProc(self._handle_carbon_event)

            event_spec = EventTypeSpec(K_EVENT_CLASS_KEYBOARD, K_EVENT_HOTKEY_PRESSED)
            status = self._carbon.InstallEventHandler(
                self._carbon.GetApplicationEventTarget(),
                self._carbon_handler,
                1,
                ctypes.byref(event_spec),
                None,
                ctypes.byref(self._carbon_handler_ref),
            )
            if status != 0:
                raise RuntimeError(f"InstallEventHandler failed: {status}")

            hotkey_id = EventHotKeyID(HOTKEY_SIGNATURE, 1)
            status = self._carbon.RegisterEventHotKey(
                key_code,
                modifiers,
                hotkey_id,
                self._carbon.GetApplicationEventTarget(),
                0,
                ctypes.byref(self._carbon_hotkey_ref),
            )
            if status != 0:
                raise RuntimeError(f"RegisterEventHotKey failed: {status}")
        except Exception as exc:  # noqa: BLE001
            print(f"macOS 原生全局快捷键启动失败，尝试 pynput：{exc}", file=sys.stderr)
            self._stop_carbon()
            return False

        return True

    def _stop_carbon(self) -> None:
        if self._carbon is not None:
            if self._carbon_hotkey_ref.value:
                try:
                    self._carbon.UnregisterEventHotKey(self._carbon_hotkey_ref)
                except Exception as exc:  # noqa: BLE001
                    print(f"macOS 原生全局快捷键停止失败：{exc}", file=sys.stderr)
            if self._carbon_handler_ref.value:
                try:
                    self._carbon.RemoveEventHandler(self._carbon_handler_ref)
                except Exception as exc:  # noqa: BLE001
                    print(f"macOS 原生事件监听停止失败：{exc}", file=sys.stderr)

        self._carbon = None
        self._carbon_handler = None
        self._carbon_handler_ref = ctypes.c_void_p()
        self._carbon_hotkey_ref = ctypes.c_void_p()

    def _configure_carbon_signatures(self) -> None:
        if self._carbon is None:
            return

        self._carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
        self._carbon.InstallEventHandler.argtypes = [
            ctypes.c_void_p,
            EventHandlerProc,
            ctypes.c_uint32,
            ctypes.POINTER(EventTypeSpec),
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._carbon.InstallEventHandler.restype = ctypes.c_int32
        self._carbon.RemoveEventHandler.argtypes = [ctypes.c_void_p]
        self._carbon.RemoveEventHandler.restype = ctypes.c_int32
        self._carbon.RegisterEventHotKey.argtypes = [
            ctypes.c_uint32,
            ctypes.c_uint32,
            EventHotKeyID,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._carbon.RegisterEventHotKey.restype = ctypes.c_int32
        self._carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
        self._carbon.UnregisterEventHotKey.restype = ctypes.c_int32

    def _handle_carbon_event(
        self,
        next_handler: ctypes.c_void_p,
        event: ctypes.c_void_p,
        user_data: ctypes.c_void_p,
    ) -> int:
        del next_handler, event, user_data
        self._emit_activated()
        return 0

    def _for_canonical(
        self, hotkey: object, callback: Callable[[object], None]
    ) -> Callable[[object], None]:
        def wrapper(key: object) -> None:
            listener = self._listener
            if listener is None or self._hotkey is not hotkey:
                return
            callback(listener.canonical(key))

        return wrapper

    def _emit_activated(self) -> None:
        self.activated.emit()


def to_pynput_hotkey(hotkey_text: str) -> str:
    parts = [part.strip() for part in hotkey_text.replace(" ", "").split("+") if part.strip()]
    if not parts:
        return "<f2>"

    converted: list[str] = []
    for part in parts:
        key = part.lower()
        if key in {"ctrl", "control"}:
            converted.append("<ctrl>")
        elif key in {"alt", "option"}:
            converted.append("<alt>")
        elif key == "shift":
            converted.append("<shift>")
        elif key in {"cmd", "command", "meta", "super"}:
            converted.append("<cmd>")
        elif key.startswith("f") and key[1:].isdigit():
            converted.append(f"<{key}>")
        elif len(key) == 1:
            converted.append(key)
        else:
            converted.append(f"<{key}>")
    return "+".join(converted)


def to_carbon_hotkey(hotkey_text: str) -> tuple[int, int] | None:
    parts = [part.strip() for part in hotkey_text.replace(" ", "").split("+") if part.strip()]
    if not parts:
        parts = ["F2"]

    modifiers = 0
    key_code: int | None = None
    for part in parts:
        key = part.lower()
        if key in {"ctrl", "control"}:
            modifiers |= CARBON_CTRL
        elif key in {"alt", "option"}:
            modifiers |= CARBON_ALT
        elif key == "shift":
            modifiers |= CARBON_SHIFT
        elif key in {"cmd", "command", "meta", "super"}:
            modifiers |= CARBON_CMD
        elif key in MAC_KEY_CODES:
            key_code = MAC_KEY_CODES[key]
        else:
            return None

    if key_code is None:
        return None
    return key_code, modifiers
