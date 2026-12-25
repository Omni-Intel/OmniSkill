"""No device or recording access. Test the workstation adapter in isolation."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).parent.resolve()/'skills/quanyu-eeg/scripts'))
from runtime_gui import GuiRuntime, status


class WorkstationTest(unittest.TestCase):
    def setUp(self):
        self.active = dict(epoch=2,session_id='example',transport='VIRTUAL_DEMO',
                           sample_rate_hz=250,stale=False,connected=True,streaming=True)
        self.runtime = GuiRuntime(8766,60,True,self.active)

    def test_source_guard(self):
        import json
        with patch('http.client.HTTPConnection') as conn:
            res = conn.return_value.getresponse.return_value
            res.status = 200
            res.read.return_value = json.dumps(self.active)
            self.assertRaises(ValueError,status,8766,False)
            res.read.return_value = json.dumps(dict(self.active,transport='BLE'))
            self.assertRaises(ValueError,status,8766,True)

    def test_changed_session(self):
        with patch('runtime_gui.status',return_value=dict(self.active,session_id='other')):
            self.assertRaises(ValueError,self.runtime.check)

    def test_gap_drops_partial_window(self):
        def ingest(*seq):
            self.runtime.ingest(dict(type='eeg',sample_rate_hz=250,channel_names=['C3'],
                frames=[dict(sequence=i,valid=True,values_uv=[1.]) for i in seq]))
        ingest(0xffffffff,0,1)
        self.assertEqual(len(self.runtime.rows),3)
        ingest(3)
        self.assertFalse(self.runtime.rows)
        self.assertEqual(self.runtime.stream.latest['reason'],'gap')


if __name__ == '__main__':
    unittest.main()
