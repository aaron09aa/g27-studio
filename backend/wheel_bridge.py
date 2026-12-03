"""Logitech G27 -> mando Xbox 360 virtual (ViGEm) para Chiaki-ng en Windows.

Los ejes y botones se leen con la API estándar de Windows (winmm), igual que
el panel "Configurar controladores de juego". No depende del SDK de Logitech.
El SDK solo se usa, si existe, para el resorte de centrado.

Modos:
  (sin opciones)  puente activo
  --monitor       muestra en vivo ejes y botones crudos (no crea mando)
  --learn         asistente: te pide girar, pisar pedales y pulsar botones
                  y guarda g27_map.json
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAP_FILE = HERE / "g27_map.json"
SDK_DLL = Path(r"C:\Program Files\Logitech\Gaming Software\SDKs\LogiSteeringWheel.dll")
SDK_DLL_ALT = Path(r"C:\Program Files\Logitech\Gaming Software\SDKs\LogitechSteeringWheel.dll")

AXES = ("X", "Y", "Z", "R", "U", "V")
AXIS_FIELD = {"X": "dwXpos", "Y": "dwYpos", "Z": "dwZpos",
              "R": "dwRpos", "U": "dwUpos", "V": "dwVpos"}
G27_PIDS = {0xC29B, 0xC299, 0xC29A, 0xC294, 0xC298}  # G27, G25, DFGT, DF, DFP

# Valores por defecto (los números de botón son 1..32 como en Windows).
# Si no coinciden con tu G27, ejecuta ASISTENTE_G27.bat.
DEFAULT_CONFIG = {
    "device": None,
    "axes": {"wheel": "X", "gas": "Y", "brake": "R"},
    "buttons": {
        "1": "XUSB_GAMEPAD_A", "2": "XUSB_GAMEPAD_X",
        "3": "XUSB_GAMEPAD_B", "4": "XUSB_GAMEPAD_Y",
        "5": "XUSB_GAMEPAD_RIGHT_SHOULDER", "6": "XUSB_GAMEPAD_LEFT_SHOULDER",
        "9": "XUSB_GAMEPAD_BACK", "10": "XUSB_GAMEPAD_START",
        "11": "XUSB_GAMEPAD_RIGHT_THUMB", "12": "XUSB_GAMEPAD_LEFT_THUMB",
    },
}

# Orden del asistente: (nombre XUSB, etiqueta en español)
LEARN_BUTTONS = [
    ("XUSB_GAMEPAD_A", "A  (= Cruz en PS5)"),
    ("XUSB_GAMEPAD_B", "B  (= Círculo)"),
    ("XUSB_GAMEPAD_X", "X  (= Cuadrado)"),
    ("XUSB_GAMEPAD_Y", "Y  (= Triángulo)"),
    ("XUSB_GAMEPAD_LEFT_SHOULDER", "LB (= L1)"),
    ("XUSB_GAMEPAD_RIGHT_SHOULDER", "RB (= R1)"),
    ("XUSB_GAMEPAD_BACK", "Back (= Share/Touchpad)"),
    ("XUSB_GAMEPAD_START", "Start (= Options)"),
    ("XUSB_GAMEPAD_LEFT_THUMB", "L3"),
    ("XUSB_GAMEPAD_RIGHT_THUMB", "R3"),
    ("LS_UP", "Joystick izquierdo ARRIBA"),
    ("LS_DOWN", "Joystick izquierdo ABAJO"),
    ("XUSB_GAMEPAD_GUIDE", "Botón PS (Guide)"),
    ("TRIGGER_R2", "R2 (gatillo derecho, acelerar)"),
    ("TRIGGER_L2", "L2 (gatillo izquierdo, frenar)"),
]
EXTRA_TARGETS = ("LS_UP", "LS_DOWN", "XUSB_GAMEPAD_GUIDE", "TRIGGER_R2", "TRIGGER_L2")
TRIGGER_TARGETS = ("TRIGGER_R2", "TRIGGER_L2")  # botón -> gatillo al máximo (además de los pedales)
STICK_TARGETS = ("LS_UP", "LS_DOWN")  # no son botones del mando: mueven el eje Y


# ---------------------------------------------------------------- lógica pura
def load_config(path: Path = MAP_FILE) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        for key in ("device",):
            if key in data:
                cfg[key] = data[key]
        cfg["axes"].update(data.get("axes", {}))
        if "buttons" in data:
            cfg["buttons"] = data["buttons"]
    return cfg


def pedal_trigger(raw: int, rest: int) -> int:
    """0..255. El reposo puede leerse como 0 o como 65535 según el perfil."""
    travel = max(rest, 65535 - rest, 1)
    return max(0, min(255, round(abs(raw - rest) * 255 / travel)))


def wheel_axis(raw: int) -> int:
    return max(-32768, min(32767, raw - 32768))


def pov_buttons(pov: int) -> set[str]:
    if (pov & 0xFFFF) == 0xFFFF or pov > 35999:
        return set()
    deg = pov / 100
    out = set()
    for heading, name in ((0, "UP"), (90, "RIGHT"), (180, "DOWN"), (270, "LEFT")):
        if abs((deg - heading + 180) % 360 - 180) <= 45:
            out.add(f"XUSB_GAMEPAD_DPAD_{name}")
    return out


def pressed_numbers(mask: int) -> list[int]:
    return [n for n in range(1, 33) if mask & (1 << (n - 1))]


def mapped_buttons(state: dict, cfg: dict) -> set[str]:
    out = {cfg["buttons"][str(n)] for n in pressed_numbers(state["buttons"])
           if str(n) in cfg["buttons"]}
    return out | pov_buttons(state["pov"])


def stick_y(wanted: set[str]) -> int:
    up, down = "LS_UP" in wanted, "LS_DOWN" in wanted
    return 32767 if up and not down else -32768 if down and not up else 0


def describe(state: dict) -> str:
    axes = " ".join(f"{a}={state[a]}" for a in AXES)
    return f"{axes} pov={state['pov']} botones={pressed_numbers(state['buttons'])}"


# ------------------------------------------------------------------- winmm
class Winmm:
    """Lectura de joysticks con winmm (sólo Windows)."""

    class CAPS(ctypes.Structure):
        _fields_ = [("wMid", ctypes.c_uint16), ("wPid", ctypes.c_uint16),
                    ("szPname", ctypes.c_wchar * 32)] + \
                   [(n, ctypes.c_uint32) for n in (
                       "wXmin", "wXmax", "wYmin", "wYmax", "wZmin", "wZmax",
                       "wNumButtons", "wPeriodMin", "wPeriodMax",
                       "wRmin", "wRmax", "wUmin", "wUmax", "wVmin", "wVmax",
                       "wCaps", "wMaxAxes", "wNumAxes", "wMaxButtons")] + \
                   [("szRegKey", ctypes.c_wchar * 32), ("szOEMVxD", ctypes.c_wchar * 260)]

    class INFOEX(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint32) for n in (
            "dwSize", "dwFlags", "dwXpos", "dwYpos", "dwZpos", "dwRpos",
            "dwUpos", "dwVpos", "dwButtons", "dwButtonNumber", "dwPOV",
            "dwReserved1", "dwReserved2")]

    RETURNALL = 0xFF

    def __init__(self):
        self.dll = ctypes.WinDLL("winmm")
        self.dll.joyGetNumDevs.restype = ctypes.c_uint
        self.dll.joyGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.c_void_p, ctypes.c_uint]
        self.dll.joyGetPosEx.argtypes = [ctypes.c_uint, ctypes.c_void_p]

    def devices(self) -> list[dict]:
        found = []
        for i in range(self.dll.joyGetNumDevs()):
            caps = self.CAPS()
            if self.dll.joyGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) != 0:
                continue
            if self.read(i) is None:
                continue
            found.append({"id": i, "name": caps.szPname, "mid": caps.wMid,
                          "pid": caps.wPid, "buttons": caps.wNumButtons})
        return found

    def read(self, dev_id: int) -> dict | None:
        info = self.INFOEX()
        info.dwSize = ctypes.sizeof(info)
        info.dwFlags = self.RETURNALL
        if self.dll.joyGetPosEx(dev_id, ctypes.byref(info)) != 0:
            return None
        state = {a: getattr(info, AXIS_FIELD[a]) for a in AXES}
        state["pov"] = info.dwPOV
        state["buttons"] = info.dwButtons
        return state


def pick_device(devices: list[dict], wanted: int | None) -> dict | None:
    if wanted is not None:
        return next((d for d in devices if d["id"] == wanted), None)
    def score(d):
        name = d["name"].lower()
        if "xbox" in name or "xinput" in name or "virtual" in name:
            return -1
        if "g27" in name:
            return 3
        if d["mid"] == 0x046D and d["pid"] in G27_PIDS:
            return 2
        if "logitech" in name or "racing wheel" in name:
            return 1
        return 0
    best = max(devices, key=score, default=None)
    return best if best is not None and score(best) > 0 else None


# ------------------------------------------------------- resorte (opcional)
def scaled_level(raw: float, vibration: int) -> int:
    # Señal nula = silencio; señales débiles se realzan sin un suelo del 25 %.
    return max(1, round(vibration * raw ** 0.7)) if raw > 0 and vibration > 0 else 0


def effective_raw(engine) -> float:
    """Fuerza 0..1 que manda el juego, ignorando lo que esté bajo el umbral."""
    large, small = engine.rumble
    raw = max(large, small) / 255
    return raw if raw * 100 >= engine.threshold else 0.0


class Spring:
    """Centrado y vibración con el SDK de Logitech. Si falla, se ignora."""
    threshold = 0   # % de vibración de la PS5 por debajo del cual se ignora

    def __init__(self, strength: int, vibration: int = 0, mode: str = "scaled"):
        self.mode = mode                # max | buzz | square | dirt | bumpy | shake
        self._sign = 1
        self._next_flip = 0.0
        self._shaking = False
        self.strength = strength
        self.vibration = vibration      # 0-100 % de intensidad máxima
        self.rumble = (0, 0)            # (motor grande, motor pequeño) 0-255, de la PS5
        self._applied = (0, 0)
        self.sdk = None
        self.index = None
        self.on = False                 # resorte activo
        self.ready = False              # el G27 acepta efectos de fuerza
        self.note = ""
        self._window = None
        self._user = None

    def start(self) -> None:
        dll = next((p for p in (SDK_DLL, SDK_DLL_ALT) if p.is_file()), None)
        if dll is None:
            self.note = "No encontré el SDK de Logitech (Logitech Gaming Software)."
            return
        sdk = ctypes.CDLL(str(dll))
        for name in ("LogiUpdate", "LogiPlaySpringForce", "LogiPlayConstantForce",
                     "LogiPlaySurfaceEffect", "LogiPlayDirtRoadEffect", "LogiPlayBumpyRoadEffect"):
            if hasattr(sdk, name):
                getattr(sdk, name).restype = ctypes.c_bool
        sdk.LogiSteeringInitializeWithWindow.argtypes = [ctypes.c_bool, ctypes.c_void_p]
        sdk.LogiSteeringInitializeWithWindow.restype = ctypes.c_bool
        sdk.LogiIsModelConnected.argtypes = [ctypes.c_int, ctypes.c_int]
        sdk.LogiIsModelConnected.restype = ctypes.c_bool
        sdk.LogiHasForceFeedback.argtypes = [ctypes.c_int]
        sdk.LogiHasForceFeedback.restype = ctypes.c_bool
        sdk.LogiPlaySpringForce.argtypes = [ctypes.c_int] * 4
        sdk.LogiStopSpringForce.argtypes = [ctypes.c_int]
        try:
            sdk.LogiPlaySurfaceEffect.argtypes = [ctypes.c_int] * 4
            sdk.LogiStopSurfaceEffect.argtypes = [ctypes.c_int]
            sdk.LogiPlayConstantForce.argtypes = [ctypes.c_int] * 2
            sdk.LogiStopConstantForce.argtypes = [ctypes.c_int]
            for name in ("DirtRoad", "BumpyRoad"):
                getattr(sdk, f"LogiPlay{name}Effect").argtypes = [ctypes.c_int] * 2
                getattr(sdk, f"LogiStop{name}Effect").argtypes = [ctypes.c_int]
        except AttributeError:
            self.vibration = 0
        user = ctypes.WinDLL("user32")
        user.CreateWindowExW.restype = ctypes.c_void_p
        user.CreateWindowExW.argtypes = [ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p,
                                        ctypes.c_uint32, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        user.GetDesktopWindow.restype = ctypes.c_void_p
        own = user.CreateWindowExW(0, "STATIC", "G27", 0x80000000, 0, 0, 1, 1, None, None, None, None)
        self._window, self._user = own, user
        for hwnd in (own, user.GetDesktopWindow()):
            if not hwnd or not sdk.LogiSteeringInitializeWithWindow(False, hwnd):
                continue
            for _ in range(10):
                sdk.LogiUpdate()
                time.sleep(.05)
            idx = next((i for i in range(4) if sdk.LogiIsModelConnected(i, 0)), None)
            if idx is not None:
                self.sdk, self.index = sdk, idx
                break
            sdk.LogiSteeringShutdown()
        if self.sdk is None:
            self.note = "El SDK de Logitech no encontró el G27."
            return
        if not self.sdk.LogiHasForceFeedback(self.index):
            self.note = "El SDK dice que el G27 no tiene force feedback disponible."
            return
        self.ready = True
        if self.strength:
            self.on = bool(self.sdk.LogiPlaySpringForce(self.index, 0, self.strength * 5, 100))
            self.note = "" if self.on else "No se pudo activar el resorte."
            if not self.on:
                self.ready = False

    def _apply_shake(self) -> None:
        large, small = self.rumble
        raw = effective_raw(self)
        if not raw:
            if self._shaking:
                self.sdk.LogiStopConstantForce(self.index)
                self._shaking = False
            return
        now = time.monotonic()
        if self._shaking and now < self._next_flip:
            return
        # golpe grave = sacudida lenta y amplia; zumbido agudo = rápida y corta
        half = 0.06 if large >= small else 0.035
        if self.mode == "scaled":
            magnitude = scaled_level(raw, self.vibration)
        else:
            scale = 1.0 if self.mode == "max" else 0.6
            magnitude = int(min(100, max(raw ** 0.5, 0.4) * self.vibration) * scale)
        self._sign = -self._sign
        self._next_flip = now + half
        self._shaking = True
        self.sdk.LogiPlayConstantForce(self.index, self._sign * magnitude)

    name = "logitech"

    def push(self, percent: int) -> None:
        if percent:
            self.sdk.LogiPlayConstantForce(self.index, percent)
        else:
            self.sdk.LogiStopConstantForce(self.index)

    def stop_effects(self) -> None:
        """Detiene todo efecto de vibración (cada tipo que el SDK tenga)."""
        for fn in ("LogiStopSurfaceEffect", "LogiStopConstantForce",
                   "LogiStopDirtRoadEffect", "LogiStopBumpyRoadEffect"):
            stop = getattr(self.sdk, fn, None)
            if stop:
                stop(self.index)
        self._shaking = False

    def _apply_rumble(self) -> None:
        if self.mode in ("shake", "max", "scaled"):
            self._apply_shake()
        if self.mode == "shake":
            return
        if self.rumble == self._applied:
            return
        self._applied = rumble = self.rumble
        large, small = rumble
        raw = effective_raw(self)
        # Los juegos suelen vibrar poco: la raíz cuadrada realza lo suave y
        # un mínimo del 30 % hace que cualquier vibración se note en el volante.
        level = int(min(self.vibration, max(raw ** 0.5 * self.vibration, 0.3 * self.vibration))) if raw else 0
        if self.mode == "max" and raw:
            level = self.vibration       # todo al máximo, sin escalas
        elif self.mode == "scaled":
            level = scaled_level(raw, self.vibration)
        if level < 1:
            self.stop_effects()
        elif self.mode in ("max", "scaled"):
            period = 40 if large >= small else 16
            self.sdk.LogiPlaySurfaceEffect(self.index, 1, level, period)
            self.sdk.LogiPlayDirtRoadEffect(self.index, level)
        elif self.mode in ("buzz", "square"):
            # motor grande = golpe grave (~25 Hz), pequeño = zumbido agudo (~60 Hz)
            period = 40 if large >= small else 16
            self.sdk.LogiPlaySurfaceEffect(self.index, 0 if self.mode == "buzz" else 1, level, period)
        elif self.mode == "dirt":
            self.sdk.LogiPlayDirtRoadEffect(self.index, level)
        elif self.mode == "bumpy":
            self.sdk.LogiPlayBumpyRoadEffect(self.index, level)

    def tick(self) -> None:
        if self.sdk:
            self.sdk.LogiUpdate()
            if not self.sdk.LogiIsModelConnected(self.index, 0):
                self.ready = False
                return
            if self.ready and self.vibration:
                self._apply_rumble()

    def stop(self) -> None:
        if self.sdk:
            if self.ready and self.vibration:
                self.stop_effects()
            if self.on:
                self.sdk.LogiStopSpringForce(self.index)
            self.sdk.LogiSteeringShutdown()
            self.sdk = None
        if self._window and self._user:
            self._user.DestroyWindow.argtypes = [ctypes.c_void_p]
            self._user.DestroyWindow(self._window)
            self._window = None
        self.ready = self.on = False


# ------------------------------------------------- XInput (solo diagnóstico)
class XInput:
    """Hace vibrar los mandos XInput (incluido el virtual) para probar la cadena."""

    class VIBRATION(ctypes.Structure):
        _fields_ = [("left", ctypes.c_uint16), ("right", ctypes.c_uint16)]

    def __init__(self):
        self.dll = ctypes.WinDLL("xinput1_4")

    def connected(self) -> list[int]:
        buf = ctypes.create_string_buffer(16)
        return [i for i in range(4) if self.dll.XInputGetState(i, buf) == 0]

    def vibrate(self, index: int, left: int, right: int) -> None:
        self.dll.XInputSetState(index, ctypes.byref(self.VIBRATION(left, right)))



# ------------------------------------------------ motor SDL (DirectInput FFB)
class HapticDirection(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint8), ("dir", ctypes.c_int32 * 3)]


class HapticConstant(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint16), ("direction", HapticDirection), ("length", ctypes.c_uint32),
                ("delay", ctypes.c_uint16), ("button", ctypes.c_uint16), ("interval", ctypes.c_uint16),
                ("level", ctypes.c_int16), ("attack_length", ctypes.c_uint16),
                ("attack_level", ctypes.c_uint16), ("fade_length", ctypes.c_uint16),
                ("fade_level", ctypes.c_uint16)]


class HapticPeriodic(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint16), ("direction", HapticDirection), ("length", ctypes.c_uint32),
                ("delay", ctypes.c_uint16), ("button", ctypes.c_uint16), ("interval", ctypes.c_uint16),
                ("period", ctypes.c_uint16), ("magnitude", ctypes.c_int16), ("offset", ctypes.c_int16),
                ("phase", ctypes.c_uint16), ("attack_length", ctypes.c_uint16),
                ("attack_level", ctypes.c_uint16), ("fade_length", ctypes.c_uint16),
                ("fade_level", ctypes.c_uint16)]


class HapticCondition(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint16), ("direction", HapticDirection), ("length", ctypes.c_uint32),
                ("delay", ctypes.c_uint16), ("button", ctypes.c_uint16), ("interval", ctypes.c_uint16),
                ("right_sat", ctypes.c_uint16 * 3), ("left_sat", ctypes.c_uint16 * 3),
                ("right_coeff", ctypes.c_int16 * 3), ("left_coeff", ctypes.c_int16 * 3),
                ("deadband", ctypes.c_uint16 * 3), ("center", ctypes.c_int16 * 3)]


class HapticEffect(ctypes.Union):
    _fields_ = [("type", ctypes.c_uint16), ("constant", HapticConstant), ("periodic", HapticPeriodic),
                ("condition", HapticCondition), ("pad", ctypes.c_uint8 * 160)]


SDL_HAPTIC_CONSTANT, SDL_HAPTIC_SINE, SDL_HAPTIC_SPRING = 1, 2, 1 << 7
SDL_INFINITY = 0xFFFFFFFF


class SdlHaptic:
    """Fuerza del volante con SDL2 (DirectInput, igual que ATS/ETS2). Misma interfaz que Spring."""

    name = "sdl"
    threshold = 0
    autocenter = True    # centrado nativo del G27 (SDL lo apaga al abrir si no se pide)

    def __init__(self, strength: int, vibration: int = 0, mode: str = "scaled"):
        self.strength, self.vibration, self.mode = strength, vibration, mode
        self.rumble = (0, 0)
        self.on = False
        self.ready = False
        self.note = ""
        self.sdl = None
        self._initialized = False
        self.haptic = self.joy = None
        self.const_id = self.sine_id = -1
        self.const = self.sine = None
        self._applied = (0, 0)
        self._sign = 1
        self._next_flip = 0.0
        self._shaking = False

    # -- utilidades
    def _err(self) -> str:
        return (self.sdl.SDL_GetError() or b"").decode("utf-8", "replace")

    def _direction(self, kind: int) -> HapticDirection:
        d = HapticDirection()
        d.type = kind                    # 3 = eje del volante, 1 = cartesiano
        d.dir[0] = 1 if kind == 1 else 0
        return d

    def _new_effect(self, make):
        for kind in (3, 1):              # primero el eje del volante, luego cartesiano
            eff = make(self._direction(kind))
            ident = self.sdl.SDL_HapticNewEffect(self.haptic, ctypes.byref(eff))
            if ident >= 0:
                return ident, eff
        return -1, None

    def start(self, sdl=None) -> None:
        try:
            self._start(sdl)
        except Exception as error:      # cualquier fallo: se informa y se usa el otro motor
            self.ready = False
            self.note = f"SDL: {error}"

    def _start(self, sdl=None) -> None:
        import os
        for hint in ("SDL_JOYSTICK_HIDAPI", "SDL_JOYSTICK_RAWINPUT", "SDL_JOYSTICK_WGI"):
            os.environ.setdefault(hint, "0")   # que G27 llegue por DirectInput
        if sdl is None:
            dll = HERE / "deps" / "SDL2.dll"
            if not dll.is_file():
                self.note = f"Falta {dll}"
                return
            os.add_dll_directory(str(dll.parent)) if hasattr(os, "add_dll_directory") else None
            sdl = ctypes.CDLL(str(dll))
            sdl.SDL_GetError.restype = ctypes.c_char_p
            sdl.SDL_JoystickNameForIndex.restype = ctypes.c_char_p
            sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
            sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
            sdl.SDL_JoystickNameForIndex.argtypes = [ctypes.c_int]
            sdl.SDL_HapticOpenFromJoystick.restype = ctypes.c_void_p
            sdl.SDL_HapticOpenFromJoystick.argtypes = [ctypes.c_void_p]
            sdl.SDL_HapticClose.argtypes = [ctypes.c_void_p]
            sdl.SDL_JoystickClose.argtypes = [ctypes.c_void_p]
            sdl.SDL_HapticQuery.argtypes = [ctypes.c_void_p]
            sdl.SDL_HapticSetGain.argtypes = [ctypes.c_void_p, ctypes.c_int]
            sdl.SDL_HapticSetAutocenter.argtypes = [ctypes.c_void_p, ctypes.c_int]
            sdl.SDL_HapticNewEffect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            sdl.SDL_HapticRunEffect.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
            sdl.SDL_HapticUpdateEffect.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
            sdl.SDL_HapticStopAll.argtypes = [ctypes.c_void_p]
            sdl.SDL_JoystickGetAttached.argtypes = [ctypes.c_void_p]
            sdl.SDL_QuitSubSystem.argtypes = [ctypes.c_uint32]
        self.sdl = sdl
        if sdl.SDL_Init(0x200 | 0x1000) != 0:       # JOYSTICK | HAPTIC
            self.note = f"SDL no inició: {self._err()}"
            return
        self._initialized = True
        names = [(i, (sdl.SDL_JoystickNameForIndex(i) or b"").decode("utf-8", "replace"))
                 for i in range(sdl.SDL_NumJoysticks())]
        pick = next((i for i, n in names if "g27" in n.lower()), None)
        if pick is None:
            pick = next((i for i, n in names if any(k in n.lower() for k in ("logitech", "racing wheel"))), None)
        if pick is None:
            self.note = "SDL no ve el G27. Dispositivos: " + (", ".join(n for _, n in names) or "ninguno")
            return
        self.joy = sdl.SDL_JoystickOpen(pick)
        if not self.joy:
            self.note = f"SDL no abrió el volante: {self._err()}"
            return
        self.haptic = sdl.SDL_HapticOpenFromJoystick(self.joy)
        if not self.haptic:
            self.note = f"SDL no abrió la fuerza del volante: {self._err()}"
            return
        sdl.SDL_HapticSetGain(self.haptic, 100)
        if sdl.SDL_HapticSetAutocenter(self.haptic, 100 if self.autocenter else 0) < 0:
            self.note = "El controlador rechazó el autocentrado: " + self._err()
            if self.autocenter:
                return
        caps = sdl.SDL_HapticQuery(self.haptic)

        def constant(direction):
            e = HapticEffect()
            e.constant.type = SDL_HAPTIC_CONSTANT
            e.constant.direction = direction
            e.constant.length = 1500
            e.constant.level = 0
            return e

        def sine(direction):
            e = HapticEffect()
            e.periodic.type = SDL_HAPTIC_SINE
            e.periodic.direction = direction
            e.periodic.length = 1500
            e.periodic.period = 30
            e.periodic.magnitude = 0
            return e

        self.const_id, self.const = self._new_effect(constant)
        self.sine_id, self.sine = self._new_effect(sine)
        if self.const_id < 0 and self.sine_id < 0:
            self.note = f"El G27 rechazó los efectos (capacidades {caps:#x}): {self._err()}"
            return
        for ident in (self.const_id, self.sine_id):
            if ident >= 0:
                if sdl.SDL_HapticRunEffect(self.haptic, ident, 1) < 0:
                    self.note = "SDL no pudo iniciar el efecto: " + self._err()
                    return
        if self.mode not in ("scaled", "max", "shake") and self.sine_id < 0:
            self.note = "Este dispositivo no admite el efecto periódico seleccionado."
            return
        self.ready = True
        if self.strength:
            def spring(direction):
                e = HapticEffect()
                c = e.condition
                c.type = SDL_HAPTIC_SPRING
                c.direction = direction
                c.length = 1500
                for k in range(3):
                    c.right_sat[k] = c.left_sat[k] = 32767
                    c.right_coeff[k] = c.left_coeff[k] = min(32767, int(self.strength / 20 * 32767))
                return e
            ident, _eff = self._new_effect(spring)
            self.spring_id = ident
            self._spring = _eff
            if ident >= 0:
                self.on = sdl.SDL_HapticRunEffect(self.haptic, ident, 1) == 0
            self.note = "" if self.on else "SDL no pudo activar el resorte."
            if not self.on:
                self.ready = False

    # -- efectos
    def _set_const(self, percent: int) -> None:
        if self.const_id < 0:
            return
        self.const.constant.level = int(max(-100, min(100, percent)) / 100 * 32767)
        if self.sdl.SDL_HapticUpdateEffect(self.haptic, self.const_id, ctypes.byref(self.const)) < 0:
            raise RuntimeError("Se perdió el efecto de fuerza: " + self._err())

    def _set_sine(self, percent: int, period: int = 30) -> None:
        if self.sine_id < 0:
            return
        self.sine.periodic.magnitude = int(max(0, min(100, percent)) / 100 * 32767)
        self.sine.periodic.period = period
        if self.sdl.SDL_HapticUpdateEffect(self.haptic, self.sine_id, ctypes.byref(self.sine)) < 0:
            raise RuntimeError("Se perdió el efecto de vibración: " + self._err())

    def push(self, percent: int) -> None:
        self._set_const(percent)

    def stop_effects(self) -> None:
        if self.ready:
            self._set_const(0)
            self._set_sine(0)
        self._shaking = False
        self._applied = (0, 0)

    def tick(self) -> None:
        if self.sdl and self.joy:
            self.sdl.SDL_JoystickUpdate()
            if not self.sdl.SDL_JoystickGetAttached(self.joy):
                self.ready = False
                return
        # Finite effects expire if the worker stalls or loses its UI pipe.
        # Refresh on the hardware-owning thread, including centering-only mode.
        now = time.monotonic()
        if self.ready and now >= getattr(self, '_renew_at', 0):
            for ident in (self.const_id, self.sine_id, getattr(self, 'spring_id', -1)):
                if ident >= 0 and self.sdl.SDL_HapticRunEffect(self.haptic, ident, 1) < 0:
                    raise RuntimeError('No se pudo renovar el efecto SDL: ' + self._err())
            self._renew_at = now + .5
        if not self.ready or not self.vibration:
            return
        large, small = self.rumble
        raw = effective_raw(self)
        if not raw:
            if self._shaking or self._applied != (0, 0):
                self.stop_effects()
            return
        if self.mode == "max":
            level = self.vibration                    # siempre igual de fuerte
        elif self.mode == "scaled":
            level = scaled_level(raw, self.vibration)   # proporcional, con curva que realza lo suave
        else:
            level = int(min(100, max(raw ** 0.5, 0.4) * self.vibration))
        if self.mode in ("shake", "max", "scaled"):
            now = time.monotonic()
            if not self._shaking or now >= self._next_flip:
                self._sign = -self._sign
                self._next_flip = now + (0.06 if large >= small else 0.035)
                self._shaking = True
                scale = 0.6 if self.mode == "shake" else 1.0
                self._set_const(int(self._sign * level * scale))
        if self.mode != "shake" and self.rumble != self._applied:
            self._applied = self.rumble
            self._set_sine(level, 40 if large >= small else 16)

    def stop(self) -> None:
        if self.sdl and self.haptic:
            self.sdl.SDL_HapticStopAll(self.haptic)
            self.sdl.SDL_HapticClose(self.haptic)
        if self.sdl and self.joy:
            self.sdl.SDL_JoystickClose(self.joy)
        self.haptic = self.joy = None
        if self.sdl and self._initialized:
            self.sdl.SDL_QuitSubSystem(0x200 | 0x1000)
            self._initialized = False
        self.ready = False
        self.on = False


def start_engine(args, logitech_factory, sdl_factory):
    """Prueba los motores de fuerza en orden y devuelve el primero que funcione."""
    order = {"auto": ("sdl", "logitech"), "sdl": ("sdl",), "logitech": ("logitech",)}[args.engine]
    notes, engine = [], None
    for name in order:
        factory = sdl_factory if name == "sdl" else logitech_factory
        centering = getattr(args, "centering", "native")
        engine = factory(args.force if centering == "spring" else 0, args.vibration, args.vibration_mode)
        engine.name = name
        engine.autocenter = centering == "native"
        engine.threshold = args.vibration_min
        try:
            engine.start()
        except Exception as error:
            engine.ready = False
            engine.note = f"{name}: {error}"
        if engine.ready:
            return engine
        notes.append(f"{name}: {engine.note}")
        engine.stop()
    engine.note = " | ".join(notes)
    return engine


# ---------------------------------------------------------------- asistente
def wait_axis(win, dev_id, seconds, exclude=()):
    lo = {a: 65535 for a in AXES}
    hi = {a: 0 for a in AXES}
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        s = win.read(dev_id)
        if s:
            for a in AXES:
                lo[a], hi[a] = min(lo[a], s[a]), max(hi[a], s[a])
        time.sleep(.01)
    spans = {a: hi[a] - lo[a] for a in AXES if a not in exclude}
    best = max(spans, key=spans.get)
    return best if spans[best] > 12000 else None


def wait_button(win, dev_id, seconds, ignore):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        s = win.read(dev_id)
        if s:
            new = [n for n in pressed_numbers(s["buttons"]) if n not in ignore]
            if new:
                n = new[0]
                while (win.read(dev_id) or {"buttons": 0})["buttons"] & (1 << (n - 1)):
                    time.sleep(.02)
                return n
        time.sleep(.01)
    return None


def learn(win, dev, out=print, extra_only=False, base=None) -> dict:
    cfg = base or {"device": dev["id"], "axes": {}, "buttons": {}}
    dev_id = dev["id"]
    targets = [t for t in LEARN_BUTTONS if t[0] in EXTRA_TARGETS] if extra_only else LEARN_BUTTONS
    out(f"Asistente para: {dev['name']} (id {dev_id}). Suelta pedales y no toques nada 2 s...")
    time.sleep(2)
    used = []
    axis_steps = (("wheel", "GIRA el volante de un lado a otro"),
                  ("gas", "PISA el ACELERADOR a fondo y suéltalo"),
                  ("brake", "PISA el FRENO a fondo y suéltalo"))
    for key, text in (() if extra_only else axis_steps):
        out(f"\n{text} (4 s)...")
        axis = wait_axis(win, dev_id, 4, used)
        if axis is None:
            axis = DEFAULT_CONFIG["axes"][key]
            out(f"  No detecté movimiento; uso {axis} por defecto.")
        else:
            out(f"  Detectado eje {axis}")
        cfg["axes"][key] = axis
        used.append(axis)
    asked = {t[0] for t in targets}
    old = {v: n for n, v in cfg["buttons"].items() if v in asked}   # asignaciones previas
    for n in old.values():
        del cfg["buttons"][n]
    taken = [int(n) for n in cfg["buttons"]] if extra_only else []
    taken += [int(n) for n in old.values()]
    for name, label in targets:
        keep = f" (ahora: botón {old[name]}; no pulses nada para conservarlo)" if name in old else ""
        out(f"\nPulsa el botón que quieres para {label}{keep}  (si no pulsas nada en 6 s, se omite)")
        if name in old:
            taken.remove(int(old[name]))
        n = wait_button(win, dev_id, 6, taken)
        if n is None:
            if name in old:
                cfg["buttons"][old[name]] = name
                taken.append(int(old[name]))
                out(f"  Se conserva el botón {old[name]}")
            else:
                out("  Omitido")
            continue
        taken.append(n)
        cfg["buttons"][str(n)] = name
        out(f"  Botón {n} -> {name}")
    out("\nLa cruceta del shifter se usa automáticamente como cruceta del mando.")
    return cfg


def run_chain_test(xi, spring, events, seconds: float = 2.0) -> int:
    """Hace vibrar el mando virtual desde Windows (sin Chiaki) y mide qué llega."""
    pads = xi.connected()
    if not pads:
        print("XInput no ve ningún mando. ¿Está instalado ViGEmBus?")
        return 1
    ok = True
    for label, (left, right) in (("motor grande", (65535, 0)), ("motor pequeño", (0, 65535)),
                                 ("apagado", (0, 0))):
        before = len(events)
        for i in pads:
            xi.vibrate(i, left, right)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if spring:
                spring.tick()
            time.sleep(.016)
        got = len(events) - before
        print(f"Prueba {label}: el puente recibió {got} evento(s)", flush=True)
        if (left or right) and got == 0:
            ok = False
    if not ok:
        print("El puente NO recibe vibración del mando virtual: problema en ViGEm/puente.")
        return 1
    print("El puente SÍ recibe vibración. Si sentiste el volante, la cadena puente->volante funciona;\n"
          "  si en el juego no vibra, Chiaki-ng/la PS5 no está enviando vibración (revisa sus ajustes).")
    return 0


# --------------------------------------------------------------------- main
def main(argv=None, win=None, vg=None, spring_factory=Spring, xinput=None, sdl_factory=SdlHaptic) -> int:
    ap = argparse.ArgumentParser(description="Volante Logitech G27 para Chiaki-ng")
    ap.add_argument("--monitor", action="store_true", help="Mostrar ejes y botones crudos")
    ap.add_argument("--learn", action="store_true", help="Asistente de mapeo (crea g27_map.json)")
    ap.add_argument("--learn-extra", action="store_true",
                    help="Solo configurar joystick arriba/abajo y botón PS (conserva el resto)")
    ap.add_argument("--centering", choices=("native", "spring", "off"), default="spring",
                    help="native = solicitar autocentrado al controlador (no garantiza la dureza original); "
                         "spring = resorte permanente del puente (predeterminado, usa --force); off = sin centrado")
    ap.add_argument("--force", type=int, default=16,
                    help="Fuerza del resorte 0-20, solo con --centering spring (20 = muy duro)")
    ap.add_argument("--vibration", type=int, default=80,
                    help="Intensidad de la vibración de la PS5 en el volante 0-100 (0 = apagada)")
    ap.add_argument("--vibration-min", type=int, default=0,
                    help="Ignorar vibraciones de la PS5 por debajo de este %% (0-100); sube el valor para quitar el ruido del motor")
    ap.add_argument("--vibration-mode", choices=("scaled", "max", "buzz", "square", "dirt", "bumpy", "shake"), default="scaled",
                    help="scaled = sacudida + zumbido proporcionales a la vibración del juego (predeterminado); max = siempre igual de fuerte; buzz = zumbido; square = zumbido cuadrado; dirt/bumpy = "
                         "efectos de camino de tierra / baches; shake = sacudidas izquierda/derecha")
    ap.add_argument("--engine", choices=("auto", "sdl", "logitech"), default="auto",
                    help="Motor de fuerza: sdl (DirectInput, como los juegos), logitech (SDK) o auto (prueba sdl y luego logitech)")
    ap.add_argument("--debug-vibration", action="store_true",
                    help="Imprimir cada vibración que llega de la PS5")
    ap.add_argument("--test-chain", action="store_true",
                    help="Diagnóstico: hace vibrar el mando virtual y comprueba que llegue al volante")
    ap.add_argument("--test-vibration", action="store_true",
                    help="Prueba que el G27 vibre (no crea mando virtual)")
    ap.add_argument("--device", type=int, default=None, help="Id winmm del volante")
    ap.add_argument("--seconds", type=float, default=None, help="Parar tras N segundos")
    args = ap.parse_args(argv)
    if not 0 <= args.force <= 20:
        ap.error("--force debe estar entre 0 y 20")
    if not 0 <= args.vibration <= 100:
        ap.error("--vibration debe estar entre 0 y 100")
    if not 0 <= args.vibration_min <= 100:
        ap.error("--vibration-min debe estar entre 0 y 100")

    win = win or Winmm()
    devices = win.devices()
    print("Dispositivos de juego detectados por Windows:")
    for d in devices:
        print(f"  id {d['id']}: {d['name']}  (VID {d['mid']:04X} PID {d['pid']:04X}, {d['buttons']} botones)")
    cfg = load_config()
    dev = pick_device(devices, args.device if args.device is not None else cfg["device"])
    if dev is None:
        print("Error: no veo el G27. Revisa el USB y que aparezca en "
              "'Configurar controladores de juego USB' de Windows.", file=sys.stderr)
        return 1
    print(f"Usando: {dev['name']} (id {dev['id']})")
    dev_id = dev["id"]

    if args.learn or args.learn_extra:
        if args.learn_extra:
            if not MAP_FILE.is_file():
                print("Primero ejecuta ASISTENTE_G27.bat (mapeo completo).", file=sys.stderr)
                return 1
            base = load_config()
            base["device"] = dev["id"]
            new = learn(win, dev, extra_only=True, base=base)
        else:
            new = learn(win, dev)
        MAP_FILE.write_text(json.dumps(new, indent=2), encoding="utf-8")
        print(f"\nGuardado en {MAP_FILE}. Ahora abre INICIAR_VOLANTE.bat.")
        return 0

    if args.monitor:
        last = None
        deadline = time.monotonic() + args.seconds if args.seconds else None
        print("Mueve el volante, pedales y pulsa botones. Ctrl+C para salir.")
        try:
            while deadline is None or time.monotonic() < deadline:
                s = win.read(dev_id)
                text = describe(s) if s else "sin lectura"
                if text != last:
                    print(text, flush=True)
                    last = text
                time.sleep(.016)
        except KeyboardInterrupt:
            pass
        return 0

    if args.test_vibration:
        args.vibration = max(args.vibration, 100)
        # La prueba conserva el centrado seleccionado.
        engines = ("sdl", "logitech") if args.engine == "auto" else (args.engine,)
        demos = (("buzz", "1 zumbido"), ("shake", "2 sacudidas izquierda/derecha"),
                 ("max", "3 MÁXIMO (todo a la vez)"))
        any_ready = False
        print("Apoya las manos en el volante (sin sujetarlo muy fuerte).")
        for name in engines:
            args.engine = name
            test = start_engine(args, spring_factory, sdl_factory)
            print(f"\n=== Motor {name.upper()} ===", flush=True)
            if not test.ready or not test.vibration:
                print(f"  No disponible: {test.note or 'sin efectos de fuerza'}")
                test.stop()
                continue
            any_ready = True
            try:
                print("  Efecto 0: empuje fijo, 1 s a la derecha y 1 s a la izquierda ...", flush=True)
                for force in (60, -60):
                    test.push(force)
                    end = time.monotonic() + 1
                    while time.monotonic() < end:
                        test.tick()
                        time.sleep(.016)
                test.push(0)
                time.sleep(.5)
                for mode, label in demos:
                    test.stop_effects()
                    test.mode, test.rumble, test._applied = mode, (0, 0), (0, 0)
                    print(f"  Efecto {label} ...", flush=True)
                    test.rumble = (255, 0)
                    end = time.monotonic() + 3
                    while time.monotonic() < end:
                        test.tick()
                        time.sleep(.016)
                    test.rumble = (0, 0)
                    test.tick()
                    time.sleep(.5)
                print("  Efecto 4 proporcional: muy suave, suave, medio, alto, fuerte (1,5 s cada uno) ...", flush=True)
                test.stop_effects()
                test.mode, test.rumble, test._applied = "scaled", (0, 0), (0, 0)
                for level in (5, 15, 60, 130, 255):
                    test.rumble = (level, 0)
                    end = time.monotonic() + 1.5
                    while time.monotonic() < end:
                        test.tick()
                        time.sleep(.016)
                test.rumble = (0, 0)
                test.tick()
                time.sleep(.5)
            finally:
                test.stop()
        if not any_ready:
            print("\nNingún motor pudo mover el G27. Copia estos mensajes y envíamelos.")
            return 1
        print("\nListo. Dime en qué motor (SDL o LOGITECH) sentiste cada número (0-4).")
        return 0

    if vg is None:
        sys.path.insert(0, str(HERE / "deps"))
        import vgamepad as vg
    pad = vg.VX360Gamepad()
    spring = None

    class EventCounter:
        count = 0

        def append(self, value):
            self.count += 1

        def __len__(self):
            return self.count

    events = EventCounter()

    def on_rumble(client, target, large_motor, small_motor, led_number, user_data):
        events.append((large_motor, small_motor))
        if args.debug_vibration or len(events) == 1:
            print(f"Vibración recibida de la PS5/Chiaki: grande={large_motor} pequeño={small_motor}", flush=True)
        if spring:  # hilo de ViGEm: solo guarda el valor; el hilo principal lo aplica
            spring.rumble = (large_motor, small_motor)
    axes = cfg["axes"]
    rest = None
    held: set[str] = set()
    last_report = None
    deadline = time.monotonic() + args.seconds if args.seconds else None
    try:
        if args.vibration or args.centering == "native" or (args.centering == "spring" and args.force):
            spring = start_engine(args, spring_factory, sdl_factory)
            if args.centering == "native":
                print("Centrado: autocentrado solicitado al controlador." if spring.ready else spring.note)
            elif args.centering == "spring":
                print(f"Centrado con resorte del puente (motor {spring.name}, fuerza {args.force})." if spring.on else
                      f"Resorte NO activo: {spring.note}\n"
                      "  Prueba --centering native.")
            if args.vibration:
                if spring.ready and spring.vibration:
                    print(f"Vibración de la PS5 -> volante activa ({spring.vibration} %, motor {spring.name}).")
                else:
                    print(f"Vibración NO activa: {spring.note or 'el SDK no admite efectos'}")
        if args.vibration:
            pad.register_notification(on_rumble)
        print("Mando Xbox 360 virtual activo. Abre Chiaki-ng y conecta la PS5. Ctrl+C para salir.", flush=True)
        if args.test_chain:
            return run_chain_test(xinput or XInput(), spring, events)
        next_reconnect = 0.0
        while deadline is None or time.monotonic() < deadline:
            if spring and not spring.ready and time.monotonic() >= next_reconnect:
                spring.stop()
                reconnected = pick_device(win.devices(), args.device)
                if reconnected:
                    dev_id = reconnected["id"]
                spring = start_engine(args, spring_factory, sdl_factory)
                next_reconnect = time.monotonic() + 2.0
                if spring.ready:
                    print("Fuerza del volante restablecida.", flush=True)
            if spring:
                spring.tick()
            s = win.read(dev_id)
            if s is None:
                if spring and spring.ready:
                    spring.rumble = (0, 0)
                    spring.stop()
                    spring.ready = False
                if last_report is not None:
                    print("Volante desconectado; mando centrado.", flush=True)
                    pad.reset()
                    pad.update()
                    last_report, rest, held = None, None, set()
                time.sleep(.25)
                continue
            if rest is None:
                rest = (s[axes["gas"]], s[axes["brake"]])
                print(f"Pedales en reposo: gas={rest[0]} freno={rest[1]}", flush=True)
            wanted = mapped_buttons(s, cfg)
            r2 = 255 if "TRIGGER_R2" in wanted else 0
            l2 = 255 if "TRIGGER_L2" in wanted else 0
            report = (wheel_axis(s[axes["wheel"]]), stick_y(wanted),
                      max(r2, pedal_trigger(s[axes["gas"]], rest[0])),
                      max(l2, pedal_trigger(s[axes["brake"]], rest[1])), frozenset(wanted))
            wanted = {w for w in wanted if w not in STICK_TARGETS and w not in TRIGGER_TARGETS}
            if report != last_report:
                pad.left_joystick(x_value=report[0], y_value=report[1])
                pad.right_trigger(report[2])
                pad.left_trigger(report[3])
                for name in wanted - held:
                    pad.press_button(getattr(vg.XUSB_BUTTON, name))
                for name in held - wanted:
                    pad.release_button(getattr(vg.XUSB_BUTTON, name))
                pad.update()
                held = set(wanted)
                last_report = report
            time.sleep(.008)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            pad.unregister_notification()
        except Exception:
            pass
        pad.reset()
        pad.update()
        if spring:
            spring.stop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
