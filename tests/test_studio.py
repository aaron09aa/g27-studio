import copy
import json
import sys
import tempfile
import subprocess
import queue
import threading
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import studio
import wheel_bridge as bridge
from touchpad import TouchpadKey, Input
import ctypes


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = studio.Store(self.temp.name)
        self.messages = []
        self.win = Mock()
        self.device = dict(id=0, name='Logitech G27', mid=0x046d, pid=0xc29b, buttons=32)
        self.win.devices.return_value = [self.device]
        self.state = dict(X=32768, Y=65535, Z=0, R=65535, U=0, V=0, buttons=0, pov=65535)
        self.win.read.side_effect = lambda _: self.state.copy() if self.state else None
        self.w = studio.Worker(self.store, self.messages.append, self.win)

    def tearDown(self):
        self.temp.cleanup()

    def test_defaults_exact_and_validation(self):
        self.assertEqual((self.store.settings['force'], self.store.settings['vibration'], self.store.settings['vibration_min']), (16,80,0))
        for value in (-1, 21, '20', True):
            with self.assertRaises(ValueError): studio.validate(dict(force=value))
        with self.assertRaises(ValueError): studio.validate_map(dict(buttons={'33':'LS_UP'}))
        with self.assertRaises(ValueError): studio.validate_map(dict(buttons={'1':'INVALID'}))
        with self.assertRaises(ValueError): studio.validate([])
        with self.assertRaises(ValueError): studio.validate_map(dict(axes=[]))
        with self.assertRaises(ValueError): studio.validate(dict(invert='false'))

    def test_steering_clamp_deadzone_invert(self):
        s = copy.deepcopy(studio.DEFAULTS)
        self.assertEqual(studio.steering(32768,s),0)
        self.assertEqual(studio.steering(65535,s),32767)
        s.update(deadzone=10, sensitivity=200, invert=True)
        self.assertEqual(studio.steering(33000,s),0)
        self.assertEqual(studio.steering(65535,s),-32767)

    def test_profiles_roundtrip_unicode_and_defaults_keep_map(self):
        self.w.command(dict(cmd='map',button=3,target='LS_UP'))
        self.w.command(dict(cmd='settings',settings=dict(force=9)))
        self.w.command(dict(cmd='save_profile',name='Conducción suave'))
        self.w.command(dict(cmd='defaults'))
        self.assertEqual(self.store.settings['force'],16)
        self.assertEqual(self.store.mapping['buttons']['3'],'LS_UP')
        self.w.command(dict(cmd='load_profile',name='Conducción suave'))
        loaded = studio.Store(self.temp.name)
        self.assertEqual(loaded.settings['force'],9)
        self.assertIn('Conducción suave', loaded.profiles)

    def test_capture_requires_new_press(self):
        self.state['buttons']=1
        self.w.tick(10)
        self.w.command(dict(cmd='capture',target='LS_DOWN'))
        self.w.tick(10.1)
        self.assertIsNotNone(self.w.capture)
        self.state['buttons']=0
        self.w.tick(10.2)
        self.state['buttons']=4
        self.w.tick(10.3)
        self.assertIsNone(self.w.capture)
        self.assertEqual(self.store.mapping['buttons']['3'],'LS_DOWN')

    def test_mapping_remove_and_import(self):
        self.w.command(dict(cmd='map',button=1,target=''))
        self.assertNotIn('1',self.store.mapping['buttons'])
        p=Path(self.temp.name)/'old.json'
        p.write_text(json.dumps(bridge.DEFAULT_CONFIG),encoding='utf-8')
        self.w.command(dict(cmd='import_map',path=str(p)))
        self.assertEqual(self.store.mapping['buttons']['1'],'XUSB_GAMEPAD_A')

    def test_disconnect_neutralizes_and_clears_force(self):
        self.w.tick(10)
        self.w.pad=Mock()
        engine=Mock()
        self.w.engine=engine
        self.state=None
        self.w.tick(10.1)
        engine.stop.assert_called_once()
        self.w.pad.reset.assert_called_once()
        self.assertIsNone(self.w.rest)
        self.assertEqual(self.w.rumble,(0,0))

    def test_test_expires_and_releases_when_stopped(self):
        self.w.tick(10)
        engine=Mock(ready=True,on=True,name='fake')
        self.w.engine=engine
        self.w.command(dict(cmd='test',level=5))
        deadline=self.w.test_until
        self.w.tick(deadline+.1)
        engine.stop_effects.assert_called_once()
        engine.stop.assert_called_once()
        self.assertIsNone(self.w.engine)

    def test_live_settings_clear_old_vibration(self):
        engine=Mock(ready=True)
        self.w.engine=engine
        self.w.command(dict(cmd='settings',settings=dict(vibration=20,vibration_min=3)))
        engine.stop_effects.assert_called_once()
        self.assertEqual(engine.vibration,20)
        self.assertEqual(engine.threshold,3)

    def test_corrupt_settings_recovers_with_warning(self):
        self.store.path.write_text('{broken',encoding='utf-8')
        store=studio.Store(self.temp.name)
        self.assertTrue(store.warning)
        self.assertEqual(store.settings,studio.DEFAULTS)
        backup = list(Path(self.temp.name).glob('settings.recovery-*.json'))
        self.assertEqual(len(backup), 1)
        self.assertEqual(backup[0].read_text(), '{broken')

    def test_invalid_profile_preserves_current_mapping(self):
        self.store.settings['force'] = 7
        self.store.mapping['buttons']['1'] = 'RS_UP'
        self.store.profiles = {'broken': None, 'good': dict(settings=self.store.settings, mapping=self.store.mapping)}
        self.store.save()
        loaded = studio.Store(self.temp.name)
        self.assertEqual(loaded.settings['force'], 7)
        self.assertEqual(loaded.mapping['buttons']['1'], 'RS_UP')
        self.assertIn('good', loaded.profiles)
        self.assertNotIn('broken', loaded.profiles)
        self.assertTrue(loaded.warning)

    def test_failed_atomic_save_preserves_original(self):
        self.store.save()
        original = self.store.path.read_bytes()
        self.store.settings['force'] = 7
        with patch.object(studio.os, 'replace', side_effect=OSError('locked')):
            with self.assertRaises(OSError): self.store.save()
        self.assertEqual(self.store.path.read_bytes(), original)
        self.assertFalse(list(Path(self.temp.name).glob('*.tmp')))

    def test_noncanonical_button_rejected(self):
        with self.assertRaises(ValueError):
            studio.validate_map(dict(buttons={'01':'RS_UP'}))

    def test_sdl_centering_only_effects_are_renewed(self):
        e = bridge.SdlHaptic(16, 0)
        e.sdl = Mock()
        e.sdl.SDL_HapticRunEffect.return_value = 0
        e.sdl.SDL_JoystickGetAttached.return_value = True
        e.haptic, e.joy, e.ready = 1, 2, True
        e.const_id, e.sine_id, e.spring_id = 3, 4, 5
        with patch.object(bridge.time, 'monotonic', return_value=10):
            e.tick()
            e.tick()
        self.assertEqual(e.sdl.SDL_HapticRunEffect.call_count, 3)
        with patch.object(bridge.time, 'monotonic', return_value=10.6): e.tick()
        self.assertEqual(e.sdl.SDL_HapticRunEffect.call_count, 6)

    def test_monitor_never_opens_force(self):
        with patch.object(self.w,'open_engine') as f:
            self.w.tick(10)
            self.w.tick(11)
            f.assert_not_called()
        self.assertFalse(self.messages[-1]['force'])

    def test_small_signal_and_zero(self):
        for cls in (bridge.Spring,bridge.SdlHaptic):
            e=cls(16,80)
            e.rumble=(0,5)
            self.assertGreater(bridge.effective_raw(e),0)
            self.assertLess(bridge.scaled_level(bridge.effective_raw(e),80),20)
            e.rumble=(0,0)
            self.assertEqual(bridge.scaled_level(bridge.effective_raw(e),80),0)

    def test_sdk_silence_does_not_stop_spring(self):
        e=bridge.Spring(16,80)
        e.sdk,e.index=Mock(),0
        e.rumble=(15,0)
        e._apply_rumble()
        e.rumble=(0,0)
        e._apply_rumble()
        e.sdk.LogiStopSurfaceEffect.assert_called()
        e.sdk.LogiStopSpringForce.assert_not_called()

    def test_full_bridge_with_simulated_device_and_pad(self):
        self.w.tick(10)
        pad = Mock()
        vg = SimpleNamespace(VX360Gamepad=lambda: pad,
                             XUSB_BUTTON=SimpleNamespace(**{t:t for t in studio.TARGETS if t.startswith('XUSB_')}))
        engine = Mock(ready=True, on=True, name='fake', note='')
        def open_engine(): self.w.engine=engine
        with patch.dict(sys.modules, {'vgamepad':vg}), patch.object(self.w,'open_engine',side_effect=open_engine):
            self.w.start()
            self.assertTrue(self.w.running)
            self.w.tick(10.1)
            self.state.update(X=65535,Y=0,buttons=1)
            self.w.tick(10.2)
            pad.left_joystick.assert_called_with(x_value=32767,y_value=0)
            pad.right_trigger.assert_called_with(255)
            pad.press_button.assert_called_with('XUSB_GAMEPAD_A')
            self.w.on_rumble(None,None,5,0,0,None)
            self.w.tick(10.3)
            self.assertEqual(engine.rumble,(5,0))
            self.state['buttons']=0
            self.w.tick(10.4)
            pad.release_button.assert_called_with('XUSB_GAMEPAD_A')
            self.w.stop()
            self.assertIsNone(self.w.pad)
            self.assertFalse(self.w.running)
            engine.stop.assert_called()

    def test_sdk_cleanup_clears_ready(self):
        e=bridge.Spring(16,80)
        e.sdk,e.index,e.ready,e.on=Mock(),0,True,True
        e.stop()
        self.assertFalse(e.ready)
        self.assertFalse(e.on)

    def test_axis_detection_and_recalibration(self):
        self.w.tick(10)
        with patch('studio.time.monotonic',return_value=10):
            self.w.command(dict(cmd='learn_axis',role='gas'))
        self.state['Z']=65535
        self.w.tick(12)
        self.w.tick(14.1)
        self.assertEqual(self.store.mapping['axes']['gas'],'Z')
        self.assertIsNone(self.w.rest)

    def test_packaged_worker_protocol_and_unicode(self):
        root=Path(__file__).resolve().parents[1]
        proc=subprocess.Popen([sys.executable,'-u',str(root/'backend/studio.py'),'--data-dir',self.temp.name],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              text=True,encoding='utf-8')
        try:
            data='\n'.join(json.dumps(c,ensure_ascii=False) for c in [
                dict(cmd='save_profile',name='Prueba conducción'),dict(cmd='settings',settings=dict(force=7)),
                dict(cmd='defaults'),dict(cmd='quit')])+'\n'
            stdout,stderr=proc.communicate(data,timeout=15)
            self.assertEqual(proc.returncode,0,stderr)
            messages=[json.loads(line) for line in stdout.splitlines()]
            self.assertFalse(any(m['type']=='error' for m in messages),messages)
            self.assertEqual(studio.Store(self.temp.name).settings['force'],16)
            self.assertIn('Prueba conducción',studio.Store(self.temp.name).profiles)
        finally:
            if proc.poll() is None: proc.kill()

    def test_right_stick_directions_diagonals_and_opposites(self):
        for wanted, expected in [([], (0,0)), (['RS_UP'], (0,32767)),
                                 (['RS_DOWN'], (0,-32768)), (['RS_LEFT'], (-32768,0)),
                                 (['RS_RIGHT'], (32767,0)), (['RS_UP','RS_RIGHT'], (32767,32767)),
                                 (['RS_UP','RS_DOWN','RS_LEFT','RS_RIGHT'], (0,0))]:
            self.assertEqual(studio.right_stick(set(wanted)), expected)

    def test_right_stick_releases_to_center_and_keeps_r3(self):
        self.w.tick(10)
        self.w.pad=pad=Mock()
        self.w.vg=SimpleNamespace(XUSB_BUTTON=SimpleNamespace(XUSB_GAMEPAD_RIGHT_THUMB='R3'))
        self.w.running=True
        self.w.engine=Mock(ready=True,on=True,name='fake')
        for n,target in [(1,'RS_UP'),(2,'RS_LEFT'),(3,'XUSB_GAMEPAD_RIGHT_THUMB')]:
            self.w.command(dict(cmd='map',button=n,target=target))
        self.state['buttons']=7
        self.w.tick(10.1)
        pad.right_joystick.assert_called_with(x_value=-32768,y_value=32767)
        pad.press_button.assert_called_with('R3')
        self.assertEqual(self.messages[-1]['report']['right_x'],-32768)
        self.state['buttons']=0
        self.w.tick(10.2)
        pad.right_joystick.assert_called_with(x_value=0,y_value=0)
        pad.release_button.assert_called_with('R3')

    def test_new_targets_persist_without_changing_existing_mapping(self):
        before=copy.deepcopy(self.store.mapping)
        for n,target in zip(range(25,30),['RS_UP','RS_DOWN','RS_LEFT','RS_RIGHT','TOUCHPAD']):
            self.w.command(dict(cmd='map',button=n,target=target))
        loaded=studio.Store(self.temp.name)
        self.assertFalse(loaded.warning)
        self.assertEqual(loaded.mapping['axes'],before['axes'])
        for k,v in before['buttons'].items():self.assertEqual(loaded.mapping['buttons'][k],v)

    def test_touchpad_only_in_chiaki_and_releases_on_focus_loss(self):
        active=Mock(return_value=False)
        send=Mock()
        key=TouchpadKey(active,send)
        key.update(True)
        send.assert_not_called()
        active.return_value=True
        key.update(True)
        key.update(True)
        self.assertEqual(send.call_count,1)
        send.assert_called_with(True)
        active.return_value=False
        key.update(True)
        send.assert_called_with(False)
        key.update(False)
        self.assertEqual(send.call_count,2)
        self.assertEqual(ctypes.sizeof(Input),40 if ctypes.sizeof(ctypes.c_void_p)==8 else 28)

    def test_touchpad_worker_forward_and_stop(self):
        self.w.tick(10)
        self.w.pad=Mock()
        self.w.vg=Mock()
        self.w.running=True
        self.w.engine=Mock(ready=True,on=True,name='fake')
        self.w.touchpad=Mock()
        self.w.command(dict(cmd='map',button=1,target='TOUCHPAD'))
        self.state['buttons']=1
        self.w.tick(10.1)
        self.w.touchpad.update.assert_called_with(True)
        self.w.pad.press_button.assert_not_called()
        self.w.stop()
        self.w.touchpad.update.assert_called_with(False)


if __name__=='__main__':unittest.main()
