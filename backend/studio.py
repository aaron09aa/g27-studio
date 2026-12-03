"""Local JSON-lines worker. Only this thread owns hardware and force effects."""
import copy
import json
import os
import queue
import shutil
import tempfile
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parent))
import wheel_bridge as bridge
from touchpad import TouchpadKey

DEFAULTS = dict(force=16, vibration=80, vibration_min=0, vibration_mode='scaled',
                centering='spring', engine='auto', deadzone=0, sensitivity=100,
                invert=False, device=None)
TARGETS = [x[0] for x in bridge.LEARN_BUTTONS] + [
    'XUSB_GAMEPAD_DPAD_' + d for d in ('UP', 'DOWN', 'LEFT', 'RIGHT')] + [
    'RS_UP', 'RS_DOWN', 'RS_LEFT', 'RS_RIGHT', 'TOUCHPAD']


def right_stick(wanted):
    def axis(positive, negative):
        pos, neg = positive in wanted, negative in wanted
        return 32767 if pos and not neg else -32768 if neg and not pos else 0
    return axis('RS_RIGHT', 'RS_LEFT'), axis('RS_UP', 'RS_DOWN')


def validate(data):
    if not isinstance(data, dict):
        raise ValueError('Los ajustes deben ser un objeto JSON')
    result = copy.deepcopy(DEFAULTS)
    for k, low, high in [('force', 0, 20), ('vibration', 0, 100),
                         ('vibration_min', 0, 100), ('deadzone', 0, 25),
                         ('sensitivity', 25, 200)]:
        v = data.get(k, result[k])
        if isinstance(v, bool) or not isinstance(v, (float, int)) or not low <= v <= high:
            raise ValueError('Valor fuera de rango: ' + k)
        result[k] = int(v)
    for k, choices in [('centering', ('spring', 'native', 'off')),
                       ('engine', ('auto', 'sdl', 'logitech')),
                       ('vibration_mode', ('scaled', 'max', 'buzz', 'square', 'dirt', 'bumpy', 'shake'))]:
        result[k] = data.get(k, result[k])
        if result[k] not in choices:
            raise ValueError('Opción desconocida: ' + k)
    if not isinstance(data.get('invert', False), bool):
        raise ValueError('Invertir debe ser verdadero o falso')
    result['invert'] = data.get('invert', False)
    device = data.get('device')
    if device is not None and (isinstance(device, bool) or not isinstance(device, int) or not 0 <= device <= 15):
        raise ValueError('Dispositivo no válido')
    result['device'] = device
    return result


def validate_map(data):
    if not isinstance(data, dict):
        raise ValueError('El mapeo debe ser un objeto JSON')
    result = copy.deepcopy(bridge.DEFAULT_CONFIG)
    axes = data.get('axes', result['axes'])
    if not isinstance(axes, dict) or set(axes) != {'wheel', 'gas', 'brake'} or any(v not in bridge.AXES for v in axes.values()):
        raise ValueError('Ejes no válidos')
    buttons = data.get('buttons', result['buttons'])
    if not isinstance(buttons, dict) or any(not str(k).isdigit() or str(int(k)) != str(k) or not 1 <= int(k) <= 32 or v not in TARGETS for k, v in buttons.items()):
        raise ValueError('Asignación no válida')
    result['axes'], result['buttons'] = axes.copy(), buttons.copy()
    return result


def steering(raw, settings):
    x = max(-1., min(1., (raw - 32768) / 32767))
    dz = settings['deadzone'] / 100
    x = (max(0, abs(x) - dz) / (1 - dz)) * (-1 if x < 0 else 1)
    x *= settings['sensitivity'] / 100 * (-1 if settings['invert'] else 1)
    return round(max(-1, min(1, x)) * 32767)


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / 'settings.json'
        self.settings = copy.deepcopy(DEFAULTS)
        self.mapping = copy.deepcopy(bridge.DEFAULT_CONFIG)
        self.profiles = {}
        self.warning = ''
        if self.path.exists():
            try:
                if self.path.stat().st_size > 1024 * 1024:
                    raise ValueError('Archivo demasiado grande')
                data = json.loads(self.path.read_text(encoding='utf-8-sig'))
                self.settings = validate(data['settings'])
                self.mapping = validate_map(data['mapping'])
                profiles = data.get('profiles', {})
                if not isinstance(profiles, dict) or len(profiles) > 100:
                    raise ValueError('Perfiles no válidos')
                for k, v in profiles.items():
                    try:
                        if not isinstance(k, str) or not 1 <= len(k) <= 80:
                            raise ValueError('Nombre de perfil no válido')
                        self.profiles[k] = dict(settings=validate(v['settings']), mapping=validate_map(v['mapping']))
                    except (ValueError, KeyError, TypeError, AttributeError):
                        self.warning = 'Se omitieron perfiles inválidos; los ajustes y el mapeo se conservaron.'
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                self.warning = 'Configuración inválida; revisa la copia de recuperación: ' + str(e)
            if self.warning:
                # Never silently overwrite the original damaged configuration.
                backup = self.root / ('settings.recovery-' + str(time.time_ns()) + '.json')
                shutil.copy2(self.path, backup)

    def save(self):
        fd, name = tempfile.mkstemp(prefix='settings-', suffix='.tmp', dir=self.root)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(dict(settings=self.settings, mapping=self.mapping,
                               profiles=self.profiles), f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, self.path)
        finally:
            Path(name).unlink(missing_ok=True)


class Worker:
    def __init__(self, store, emit, win=None):
        self.store, self.emit = store, emit
        self.win = win or bridge.Winmm()
        self.devices, self.dev = [], None
        self.pad = self.engine = None
        self.running = False
        self.rumble = (0, 0)
        self.events = 0
        self.rest = None
        self.raw = None
        self.held = set()
        self.capture = None
        self.axis_capture = None
        self.test_until = 0
        self.test_level = 0
        self.retry = 0
        self.last_scan = 0
        self.last_status = 0
        self.force_note = ''
        self.touchpad = None

    def log(self, message):
        self.emit(dict(type='log', message=message))

    def config(self):
        self.emit(dict(type='config', settings=self.store.settings, mapping=self.store.mapping,
                       profiles=sorted(self.store.profiles)))

    def stop_engine(self):
        engine, self.engine = self.engine, None
        self.test_until = 0
        if engine:
            try:
                engine.stop()
            except Exception as e:
                self.log('No se pudo cerrar limpiamente el efecto: ' + str(e))

    def open_engine(self):
        s = self.store.settings
        if not (s['vibration'] or (s['centering'] == 'spring' and s['force']) or s['centering'] == 'native'):
            return
        self.engine = bridge.start_engine(SimpleNamespace(**s), bridge.Spring, bridge.SdlHaptic)
        self.force_note = self.engine.note
        if not self.engine.ready:
            self.log('Fuerza no disponible: ' + self.engine.note)
        elif s['centering'] == 'native' and self.engine.name == 'logitech':
            self.log('El SDK no confirma el autocentrado nativo. Usa Resorte para dureza controlada.')

    def start(self):
        if self.running:
            return
        if not self.dev:
            raise ValueError('Conecta el G27 antes de iniciar.')
        self.stop_engine()
        sys.path.insert(0, str(Path(__file__).parent / 'deps'))
        import vgamepad
        self.vg = vgamepad
        try:
            self.pad = vgamepad.VX360Gamepad()
            self.pad.register_notification(self.on_rumble)
            self.open_engine()
            self.running = True
            self.rest = None
            self.rumble = (0, 0)
            self.log('Puente iniciado. Suelta los pedales al iniciar; abre tu sesión en Chiaki-ng.')
        except Exception:
            self.stop()
            raise

    def on_rumble(self, client, target, large, small, led, data):
        self.rumble = (large, small)
        self.events += 1

    def stop(self):
        self.running = False
        if self.touchpad:
            try:
                self.touchpad.update(False)
            except Exception as e:
                self.log('Error al liberar el panel táctil: ' + str(e))
        self.stop_engine()
        if self.pad:
            pad, self.pad = self.pad, None
            try:
                pad.unregister_notification()
                # vgamepad retains the ctypes callback after unregistering.
                # Break its reference to this worker before dropping the pad.
                pad.cmp_func = None
                pad.reset()
                pad.update()
            except Exception as e:
                self.log('Error al liberar el mando virtual: ' + str(e))
        self.held.clear()
        self.rumble = (0, 0)

    def update_settings(self, settings):
        previous = self.store.settings
        new = validate(settings)
        rebuild = any(previous[k] != new[k] for k in ('force', 'centering', 'engine'))
        if previous['device'] != new['device']:
            self.stop()
            self.dev = None
            self.last_scan = 0
        self.store.settings = new
        self.store.save()
        if rebuild or self.test_until:
            self.stop_engine()
            if self.running:
                self.open_engine()
        elif self.engine:
            self.engine.stop_effects()
            self.engine.vibration = new['vibration']
            self.engine.threshold = new['vibration_min']
            self.engine.mode = new['vibration_mode']
            self.engine._applied = (0, 0)
        self.config()

    def command(self, data):
        cmd = data['cmd']
        if cmd == 'start':
            self.start()
        elif cmd == 'stop':
            self.stop()
            self.log('Puente detenido; efectos liberados.')
        elif cmd == 'settings':
            self.update_settings(data['settings'])
        elif cmd == 'defaults':
            self.update_settings(copy.deepcopy(DEFAULTS))
            self.log('Ajustes restaurados: dureza 16, vibración 80, umbral 0. Mapeo conservado.')
        elif cmd == 'reset_mapping':
            self.store.mapping = copy.deepcopy(bridge.DEFAULT_CONFIG)
            self.store.save()
            self.rest = None
            self.config()
        elif cmd == 'map':
            candidate = copy.deepcopy(self.store.mapping)
            number = str(int(data['button']))
            if not 1 <= int(number) <= 32:
                raise ValueError('Botón fuera de rango')
            if data['target']:
                candidate['buttons'][number] = data['target']
            else:
                candidate['buttons'].pop(number, None)
            self.store.mapping = validate_map(candidate)
            self.store.save()
            self.config()
        elif cmd == 'capture':
            if not self.dev or not self.raw:
                raise ValueError('No hay volante conectado para detectar botones.')
            if data['target'] not in TARGETS:
                raise ValueError('Destino no válido')
            self.capture = (data['target'], time.monotonic() + 10, self.raw['buttons'])
            self.log('Pulsa el botón físico para asignar ' + data['target'] + ' (10 s).')
        elif cmd == 'cancel_capture':
            self.capture = self.axis_capture = None
        elif cmd == 'axes':
            candidate = copy.deepcopy(self.store.mapping)
            candidate['axes'] = data['axes']
            self.store.mapping = validate_map(candidate)
            self.store.save()
            self.rest = None
            self.config()
        elif cmd == 'learn_axis':
            role = data['role']
            if role not in ('wheel', 'gas', 'brake') or not self.raw:
                raise ValueError('Conecta el volante para detectar los ejes.')
            self.axis_capture = (role, time.monotonic() + 4, self.raw.copy(), self.raw.copy())
            self.log('Mueve solo ' + dict(wheel='el volante', gas='el acelerador', brake='el freno')[role] + ' durante 4 segundos.')
        elif cmd == 'calibrate':
            self.rest = None
            self.log('Reposo de pedales recalibrado con su posición actual.')
        elif cmd == 'test':
            if not self.dev:
                raise ValueError('Conecta el volante para probar vibración.')
            level = int(data['level'])
            if level not in (5, 15, 60, 130, 255):
                raise ValueError('Nivel de prueba no válido')
            if not self.engine:
                self.open_engine()
            if not self.engine or not self.engine.ready:
                raise ValueError('No hay motor de fuerza disponible.')
            self.test_level, self.test_until = level, time.monotonic() + 1.5
            self.log('Prueba de vibración: ' + str(level) + '/255 durante 1,5 s.')
        elif cmd == 'save_profile':
            name = str(data['name']).strip()
            if not name or len(name) > 50:
                raise ValueError('Nombre de perfil: 1 a 50 caracteres.')
            self.store.profiles[name] = copy.deepcopy(dict(settings=self.store.settings, mapping=self.store.mapping))
            self.store.save()
            self.config()
            self.log('Perfil guardado: ' + name)
        elif cmd == 'load_profile':
            profile = copy.deepcopy(self.store.profiles[data['name']])
            self.store.mapping = profile['mapping']
            self.rest = None
            self.update_settings(profile['settings'])
            self.log('Perfil cargado: ' + data['name'])
        elif cmd == 'delete_profile':
            del self.store.profiles[data['name']]
            self.store.save()
            self.config()
        elif cmd == 'import_map':
            path = Path(data['path'])
            if path.stat().st_size > 1000000:
                raise ValueError('Archivo demasiado grande')
            self.store.mapping = validate_map(json.loads(path.read_text(encoding='utf-8-sig')))
            self.store.save()
            self.rest = None
            self.config()
            self.log('Mapeo importado.')
        else:
            raise ValueError('Comando desconocido: ' + cmd)

    def tick(self, now):
        if self.capture and now >= self.capture[1]:
            self.capture = None
            self.log('Detección finalizada sin pulsación.')
        if now - self.last_scan >= 1:
            self.last_scan = now
            self.devices = self.win.devices()
            found = bridge.pick_device(self.devices, self.store.settings['device'])
            if found != self.dev:
                self.stop_engine()
                self.rest = None
                self.rumble = (0, 0)
                if self.pad:
                    self.pad.reset()
                    self.pad.update()
                self.held.clear()
                self.dev = found
                self.log('G27 conectado: ' + found['name'] if found else 'Volante desconectado. Esperando reconexión…')
                self.retry = 0
        self.raw = self.win.read(self.dev['id']) if self.dev else None
        if not self.raw:
            if self.touchpad:
                self.touchpad.update(False)
            self.axis_capture = None
            if self.engine:
                self.stop_engine()
                self.rumble = (0, 0)
            if self.pad:
                self.pad.reset()
                self.pad.update()
            self.held.clear()
            self.rest = None
        if self.running and self.raw and (not self.engine or not self.engine.ready) and now >= self.retry:
            self.stop_engine()
            self.open_engine()
            self.retry = now + 3
        if self.test_until and now >= self.test_until:
            self.test_until = 0
            if self.engine:
                self.engine.rumble = (0, 0)
                self.engine.stop_effects()
            if not self.running:
                self.stop_engine()
        if self.engine:
            self.engine.rumble = (self.test_level, 0) if self.test_until else self.rumble
            self.engine.tick()
        report = dict(wheel=0, gas=0, brake=0, right_x=0, right_y=0, targets=[], buttons=[])
        if self.raw:
            s, axes = self.raw, self.store.mapping['axes']
            if self.rest is None:
                self.rest = (s[axes['gas']], s[axes['brake']])
            wanted = bridge.mapped_buttons(s, self.store.mapping)
            rx, ry = right_stick(wanted)
            report = dict(wheel=steering(s[axes['wheel']], self.store.settings),
                          gas=max(255 if 'TRIGGER_R2' in wanted else 0, bridge.pedal_trigger(s[axes['gas']], self.rest[0])),
                          brake=max(255 if 'TRIGGER_L2' in wanted else 0, bridge.pedal_trigger(s[axes['brake']], self.rest[1])),
                          right_x=rx, right_y=ry,
                          targets=sorted(wanted), buttons=bridge.pressed_numbers(s['buttons']))
            if self.running and self.pad:
                self.pad.left_joystick(x_value=report['wheel'], y_value=bridge.stick_y(wanted))
                self.pad.right_joystick(x_value=rx, y_value=ry)
                if 'TOUCHPAD' in wanted and self.touchpad is None:
                    self.touchpad = TouchpadKey()
                if self.touchpad:
                    self.touchpad.update('TOUCHPAD' in wanted)
                self.pad.right_trigger(report['gas'])
                self.pad.left_trigger(report['brake'])
                buttons = {t for t in wanted if t.startswith('XUSB_')}
                for t in buttons - self.held:
                    self.pad.press_button(getattr(self.vg.XUSB_BUTTON, t))
                for t in self.held - buttons:
                    self.pad.release_button(getattr(self.vg.XUSB_BUTTON, t))
                self.held = buttons
                self.pad.update()
            if self.capture:
                target, deadline, previous = self.capture
                pressed = bridge.pressed_numbers(s['buttons'] & ~previous)
                if pressed:
                    self.command(dict(cmd='map', button=pressed[0], target=target))
                    self.log('Botón ' + str(pressed[0]) + ' asignado.')
                    self.capture = None
                elif now > deadline:
                    self.capture = None
                    self.log('Detección finalizada sin pulsación.')
                else:
                    self.capture = (target, deadline, s['buttons'])
            if self.axis_capture:
                role, deadline, lo, hi = self.axis_capture
                for a in bridge.AXES:
                    lo[a], hi[a] = min(lo[a], s[a]), max(hi[a], s[a])
                if now >= deadline:
                    a = max(bridge.AXES, key=lambda a: hi[a] - lo[a])
                    if hi[a] - lo[a] > 12000:
                        self.store.mapping['axes'][role] = a
                        self.store.save()
                        self.rest = None
                        self.config()
                        self.log('Eje detectado: ' + role + ' → ' + a)
                    else:
                        self.log('Movimiento insuficiente; asignación conservada.')
                    self.axis_capture = None
        if now - self.last_status >= .05:
            self.last_status = now
            self.emit(dict(type='status', connected=bool(self.raw), running=self.running,
                           device=self.dev, devices=self.devices, report=report,
                           raw=self.raw, rumble=self.rumble, events=self.events,
                           force=bool(self.engine and self.engine.ready),
                           spring=bool(self.engine and self.engine.on),
                           engine=self.engine.name if self.engine else '',
                           capture=bool(self.capture or self.axis_capture), testing=bool(self.test_until)))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stdin.reconfigure(encoding='utf-8')
    root = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'G27Studio'
    if '--data-dir' in sys.argv:
        root = Path(sys.argv[sys.argv.index('--data-dir') + 1])
    commands = queue.Queue(maxsize=256)
    def reader():
        while True:
            line = sys.stdin.readline(65537)
            if not line:
                break
            if len(line) > 65536:
                commands.put('{"cmd":"quit"}')
                return
            commands.put(line)
        commands.put('{"cmd":"quit"}')
    threading.Thread(target=reader, daemon=True).start()
    def emit(data):
        try:
            print(json.dumps(data, ensure_ascii=False), flush=True)
        except (BrokenPipeError, OSError):
            raise SystemExit(1)
    worker = Worker(Store(root), emit)
    try:
        worker.config()
        if worker.store.warning:
            worker.log(worker.store.warning)
        while True:
            try:
                line = commands.get_nowait()
            except queue.Empty:
                line = None
            if line:
                try:
                    data = json.loads(line)
                    if data['cmd'] == 'quit':
                        break
                    worker.command(data)
                except Exception as e:
                    emit(dict(type='error', message=str(e)))
            try:
                worker.tick(time.monotonic())
            except Exception as e:
                worker.stop()
                emit(dict(type='error', message='Puente detenido: ' + str(e)))
                time.sleep(.25)
            time.sleep(.008)
    finally:
        worker.stop()


if __name__ == '__main__':
    main()
