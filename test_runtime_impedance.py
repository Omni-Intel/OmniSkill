"""SDK boundary tests. No hardware or saved data."""
import sys,tempfile,threading,time,unittest,json
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
from runtime_view import Sources,Page
from omni_device import impedance_report


def fixture():
    return SimpleNamespace(mask=127,values_kohm=(5.25,None,None,0.0,None,float('nan'),300.,4.),
                           open_mask=6,clipped_mask=4,open_threshold_kohm=300.)


class Impedance(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for key,val in [('runtime_transport.ROOT',Path(tmp.name)),('runtime_view.serve',lambda rt:rt.done.wait(5))]:
            hook=patch(key,val)
            hook.start()
            self.addCleanup(hook.stop)
        hook=patch('omni_device.board_api')
        self.board=hook.start().return_value
        self.addCleanup(hook.stop)
        self.device=self.board.connect.return_value.__enter__.return_value
        self.device.scan_impedance_esp32.return_value=fixture()
        self.src=Sources()
        self.addCleanup(self.src.close)
        self.src.candidates['x']=('ble://fixture','fixture',time.monotonic())
        self.req=dict(id='x',confirm=True)

    def finish(self):
        self.src.imp_worker.join(3)
        self.assertFalse(self.src.imp_worker.is_alive())
        return self.src.snapshot('',0)['impedance']

    def test_quality(self):
        data=impedance_report(fixture())
        self.assertEqual([x['state'] for x in data['channels']],
                         ['measured','open','clipped','measured','invalid','invalid','open','disabled'])
        self.assertEqual([x['kohm'] for x in data['channels']],[5.25,None,None,0.,None,None,None,None])
        json.dumps(data,allow_nan=False)

    def test_reject_without_touching_device(self):
        self.src.candidates['expired']=('ble://old','expired',time.monotonic()-130)
        self.src.candidates['third']=('COM1','other',time.monotonic(),'cyton')
        for request in [{},dict(id='x'),dict(self.req,id='third'),dict(self.req,id='expired'),dict(self.req,id='unknown')]:
            self.assertRaises(ValueError,self.src.impedance,request)
        self.src.change(dict(mode='virtual'))
        self.assertRaises(ValueError,self.src.impedance,self.req)
        self.assertTrue(self.src.runtime.valid())
        self.board.connect.assert_not_called()

    def test_active_measurement(self):
        self.src.change(dict(self.req,mode='real'))
        rt=self.src.runtime
        self.assertRaises(ValueError,self.src.impedance,dict(session='stale',confirm=True))
        self.assertTrue(rt.valid())
        ready=threading.Event()
        release=threading.Event()
        def scan(on_channel):
            self.assertTrue(rt.done.is_set())
            on_channel(1,5.25,False,False)
            ready.set()
            release.wait(2)
            return fixture()
        self.device.scan_impedance_esp32.side_effect=scan
        self.src.impedance(dict(session=rt.stream.session,confirm=True))
        self.assertTrue(ready.wait(2))
        try:
            self.assertRaises(ValueError,self.src.impedance,self.req)
            self.assertRaises(ValueError,self.src.scan,'ble')
            self.assertRaises(ValueError,self.src.change,dict(mode='virtual'))
            self.assertRaises(PermissionError,self.src.samples,'',0)
            self.assertEqual(self.src.snapshot('',0)['impedance']['progress'],1)
        finally:
            release.set()
        job=self.finish()
        self.assertEqual(job['state'],'done')
        self.assertIsNone(self.src.runtime)
        self.board.connect.assert_called_once_with('ble://fixture',timeout=20)
        self.device.start.assert_not_called()
        self.src.change(dict(id=job['id'],mode='real',confirm=True))
        self.assertNotIn('impedance',self.src.snapshot('',0))

    def test_timeout_invalidates_values(self):
        self.src.impedance(self.req)
        key=self.finish()['id']
        self.device.scan_impedance_esp32.side_effect=TimeoutError('private')
        self.src.impedance(dict(id=key,confirm=True))
        failed=self.finish()
        self.assertEqual(failed['state'],'error')
        self.assertNotIn('private',str(failed))
        self.assertNotIn('channels',failed)
        self.assertFalse(self.src.candidates)
        self.board.connect.return_value.__exit__.assert_called()

    def test_http(self):
        self.src.candidates['x']=('COM8','USB',time.monotonic())
        with ThreadingHTTPServer(('127.0.0.1',0),Page) as server:
            server.sources=self.src
            server.host='127.0.0.1:'+str(server.server_port)
            server.ws='ws://127.0.0.1:1/v1/eeg'
            th=threading.Thread(target=server.serve_forever,daemon=True)
            th.start()
            base='http://'+server.host
            try:
                for headers,data,status in [({'X-Settings':self.src.access.owner},dict(id='x'),400),({'Origin':'https://example.org'},self.req,403)]:
                    with self.assertRaises(HTTPError) as err:
                        urlopen(Request(base+'/impedance',json.dumps(data).encode(),headers))
                    self.assertEqual(err.exception.code,status)
                self.board.connect.assert_not_called()
                with urlopen(Request(base+'/impedance',json.dumps(self.req).encode(),{'X-Settings':self.src.access.owner})) as res:
                    self.assertEqual(json.load(res)['state'],'running')
                self.finish()
                self.board.connect.assert_called_once_with('serial://COM8',timeout=20)
                with urlopen(Request(base+'/scope',headers={'X-Settings':self.src.access.owner})) as res:
                    self.assertEqual(len(json.load(res)['impedance']['channels']),8)
            finally:
                server.shutdown()
                th.join(2)
