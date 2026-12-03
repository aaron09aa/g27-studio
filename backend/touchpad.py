"""Touchpad click via Chiaki's default T shortcut, restricted to its foreground process."""
import ctypes
from ctypes import wintypes
from pathlib import PureWindowsPath
import time


class KeyboardInput(ctypes.Structure):
    _fields_ = [('vk', wintypes.WORD), ('scan', wintypes.WORD),
                ('flags', wintypes.DWORD), ('time', wintypes.DWORD),
                ('extra', ctypes.c_size_t)]


class InputUnion(ctypes.Union):
    # INPUT union must accommodate MOUSEINPUT (32 bytes on x64).
    _fields_ = [('keyboard', KeyboardInput), ('padding', ctypes.c_ubyte * (32 if ctypes.sizeof(ctypes.c_void_p) == 8 else 24))]


class Input(ctypes.Structure):
    _fields_ = [('type', wintypes.DWORD), ('data', InputUnion)]


class TouchpadKey:
    def __init__(self, foreground=None, send=None):
        self.held = False
        self._cached_hwnd = None
        self._cached_time = 0
        self._cached_allowed = False
        if foreground is None or send is None:
            self.user = ctypes.WinDLL('user32', use_last_error=True)
            self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            self.user.GetForegroundWindow.restype = wintypes.HWND
            self.user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            self.user.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int]
            self.user.SendInput.restype = wintypes.UINT
            self.kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            self.kernel.OpenProcess.restype = wintypes.HANDLE
            self.kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
            self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.foreground = foreground or self._is_chiaki
        self.send = send or self._send

    def _is_chiaki(self):
        hwnd = self.user.GetForegroundWindow()
        now = time.monotonic()
        if hwnd == self._cached_hwnd and now - self._cached_time < .1:
            return self._cached_allowed
        self._cached_hwnd, self._cached_time, self._cached_allowed = hwnd, now, False
        pid = wintypes.DWORD()
        self.user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = self.kernel.OpenProcess(0x1000, False, pid.value)
        if handle:
            try:
                buf, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
                if self.kernel.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    name = PureWindowsPath(buf.value).name.lower()
                    self._cached_allowed = name in ('chiaki.exe', 'chiaki-ng.exe', 'chiaki4deck.exe')
            finally:
                self.kernel.CloseHandle(handle)
        return self._cached_allowed

    def _send(self, down):
        event = Input()
        event.type = 1  # INPUT_KEYBOARD
        event.data.keyboard.vk = ord('T')
        event.data.keyboard.flags = 0 if down else 2  # KEYEVENTF_KEYUP
        if self.user.SendInput(1, ctypes.byref(event), ctypes.sizeof(event)) != 1:
            raise RuntimeError('No se pudo enviar el panel táctil. Ejecuta Chiaki y G27 Studio con el mismo nivel de permisos.')

    def update(self, pressed):
        down = bool(pressed and self.foreground())
        if down != self.held:
            self.send(down)
            self.held = down
