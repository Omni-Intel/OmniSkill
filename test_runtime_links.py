"""No real registration, permissions, hardware or recordings."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import sys,threading,time
sys.path.insert(0,str(Path(__file__).parent.resolve()/'skills/quanyu-eeg/scripts'))
from runtime_links import Links
from runtime_client import _identity,_discover
from runtime_view import open_view
import runtime_view


class Pairing(unittest.TestCase):
    def test_restart_switch_revoke(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(Path,'home',return_value=Path(folder)):
            owner=Path(folder)
            ident=_identity('demo',owner/'project')
            self.assertEqual(ident,_identity('demo',owner/'project'))
            self.assertNotEqual(ident,_identity('demo',owner/'other'))
            import runtime_links
            service=owner/'.quanyu-eeg/links'
            def run():
                ready=threading.Event()
                real=runtime_view.ThreadingHTTPServer
                def capture(*args):
                    self.server=real(*args)
                    return self.server
                with patch.object(runtime_view,'ThreadingHTTPServer',capture),patch.object(runtime_view,'publish',lambda port:runtime_links.publish(port)),patch.object(runtime_view.webbrowser,'open',side_effect=lambda url:ready.set()):
                    thread=threading.Thread(target=open_view,daemon=True)
                    thread.start()
                    self.assertTrue(ready.wait(3))
                    try:
                        _,status,key=_discover('demo',ident)
                        links=self.server.sources.links
                        if status=='pending':
                            self.assertFalse(links.allows(key))
                            links.decide(ident,'allowed')
                            self.assertTrue(links.allows(key))
                        else:
                            self.assertEqual(status,'allowed')
                            links.decide(ident,'denied')
                            self.assertFalse(links.allows(key))
                            self.assertEqual(_discover('demo',ident)[1],'denied')
                        return status,key
                    finally:
                        self.server.shutdown()
                        thread.join(4)
            original=runtime_links.publish
            from contextlib import contextmanager
            from runtime_transport import exclusive,private_file
            @contextmanager
            def local(port):
                with exclusive(service):
                    links=Links(service)
                    private_file(service/'service.json',dict(port=port,boot=links.boot))
                    yield links
            with patch.object(runtime_links,'publish',local):
                a=run()
                b=run()
            self.assertEqual((a[0],b[0]),('pending','allowed'))
            self.assertNotEqual(a[1],b[1])
