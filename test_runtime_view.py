import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).parent.resolve()/'skills/omni-eeg/scripts'))
from runtime_view import Scope,Sources,ble_label,mac_address


class ViewTests(unittest.TestCase):
    def test_mac(self):
        dev=SimpleNamespace(name='OmniBCI-8CH',address='00:00:00:00:00:00',
                            endpoint='ble://PeripheralId(12345678-1234-1234-1234-123456789abc)')
        with patch('runtime_view.sys.platform','darwin'),patch('runtime_view.subprocess.run') as run:
            run.return_value.stdout='01:23:45:67:89:ab'
            self.assertIn('01:23:45:67:89:AB',ble_label(dev))
            run.side_effect=OSError()
            self.assertIn('12345678',ble_label(dev))
        self.assertIsNone(mac_address('FF:FF:FF:FF:FF:FF'))

    def test_ring_and_reset(self):
        scope=Scope()
        for i in range(600):
            scope.push(100,['C3'],[i])
        data=scope.read('',0)
        self.assertEqual(len(data['rows']),500)
        self.assertEqual(scope.read(data['epoch'],598)['rows'],[[598],[599]])
        scope.clear()
        self.assertFalse(scope.read(data['epoch'],599)['rows'])
        scope.push(100,['C3'],[21])
        self.assertEqual(scope.read(data['epoch'],599)['rows'],[[21]])

    def test_switch_revokes_and_closes_before_opening(self):
        manager=Sources('real')
        opened=threading.Event()
        calls=[]
        def fake(rt):
            calls.append(('open',rt.port))
            opened.set()
            rt.done.wait(4)
            calls.append(('close',rt.port))
        dev=SimpleNamespace(endpoint='ble://fixture',name='OmniBCI-8CH')
        with patch('runtime_view.serve',fake),patch('omni_device.board_api') as sdk:
            sdk.return_value.discover.return_value=[dev]
            try:
                manager.change(dict(mode='virtual',))
                self.assertTrue(opened.wait(1))
                grant=manager.access()['token']
                self.assertNotIn('wave',manager.samples(grant,'',0))
                self.assertIsNone(manager.runtime.duration)
                self.assertEqual(manager.runtime.until,float('inf'))
                with patch('time.monotonic',return_value=manager.runtime.started+86400):
                    self.assertTrue(manager.runtime.valid())
                old=grant
                grant=manager.access(True)['token']
                self.assertRaises(PermissionError,manager.samples,old,'',0)
                target=manager.scan('ble')['devices'][0]['id']
                request=dict(mode='real',id=target,)
                self.assertRaises(ValueError,manager.change,request)
                self.assertEqual(manager.samples(grant,'',0)['source'],'virtual')
                opened.clear()
                manager.change(dict(request,confirm=True))
                self.assertTrue(opened.wait(1))
                self.assertRaises(PermissionError,manager.samples,grant,'',0)
                self.assertEqual(calls,[('open',None),('close',None),('open',dev.endpoint)])
                manager.change(dict(mode='stop'))
                self.assertNotIn('wave',manager.snapshot('',0))
            finally:
                manager.close()

    def test_board_candidates_confirm_unplug_and_rescan(self):
        manager=Sources('real')
        with patch('runtime_sources.serial_candidates',return_value={'COM8':'USB'}) as ports, patch('runtime_view.serve',side_effect=lambda rt:rt.done.wait(3)):
            try:
                for board in ('cyton','ganglion','daisy'):
                    target=manager.scan(board)['devices'][0]['id']
                    request=dict(mode='real',id=target)
                    self.assertIsNone(manager.runtime)
                    self.assertRaises(ValueError,manager.change,request)
                    ports.return_value={}
                    self.assertRaises(ValueError,manager.change,dict(request,confirm=True))
                    ports.return_value={'COM8':'USB'}
                    fresh=manager.scan(board)['devices'][0]['id']
                    self.assertRaises(ValueError,manager.change,dict(request,confirm=True))
                    manager.change(dict(mode='real',id=fresh,confirm=True))
                    self.assertEqual((manager.runtime.board,manager.runtime.port),(board,'COM8'))
                    self.assertEqual(manager.runtime.stream.source,'brainflow')
                    manager.change(dict(mode='stop'))
            finally:
                manager.close()
