import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
from runtime_direct import sdk_python
from runtime_view import Sources


class SDKTests(unittest.TestCase):
    def test_probe(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules,{'omnibci':None}), \
                patch.dict(os.environ,{},clear=True), patch('runtime_direct.subprocess.run') as run, \
                patch('runtime_direct.importlib.util.find_spec',return_value=None),patch.object(Path,'home',return_value=Path(tmp)):
            rel='Scripts/python.exe' if os.name=='nt' else 'bin/python'
            shared=Path(tmp)/'.quanyu-eeg/sdk-env'/rel
            app=Path(tmp)/'app/runtime'
            local=app.parent/'.eeg-env'/rel
            self.assertIsNone(sdk_python(app))
            for py in (shared,local):
                py.parent.mkdir(parents=True)
                py.touch()
            run.side_effect=[Mock(returncode=1),Mock(returncode=0)]
            self.assertEqual(sdk_python(app),shared)
            self.assertEqual([c.args[0][0] for c in run.call_args_list],[str(local),str(shared)])
            os.environ['OMNI_RUNTIME_REEXEC']='1'
            self.assertIsNone(sdk_python(app))

    def test_scan_errors_and_recovery(self):
        src=Sources('virtual')
        with patch('omni_device.board_api') as sdk:
            sdk.side_effect=RuntimeError('private')
            with self.assertRaisesRegex(ValueError,'omnibci') as err:
                src.scan('ble')
            self.assertNotIn('private',str(err.exception))
            sdk.side_effect=None
            sdk.return_value.discover.side_effect=[PermissionError(),OSError(),[]]
            with self.assertRaisesRegex(ValueError,'蓝牙访问权限'):
                src.scan('ble')
            with self.assertRaisesRegex(ValueError,'串口扫描失败'):
                src.scan('serial')
            self.assertEqual(src.scan('ble'),{'devices':[]})
