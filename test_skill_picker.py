"""Run with a sibling Runtime checkout on sys.path (tests + websockets).
Uses Runtime's own foreground fixture, never touches installed devices."""
import http.client
import json
import secrets
import socket
import re
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).parent/'skills/omni-eeg/scripts'))
import runtime_device_manager as m


class PickerTest(unittest.TestCase):
    def test_layout(self):
        req = dict(sites=[dict(site='FZ',required=True),dict(site='CZ',required=False)],minHz=250)
        choice = dict(id='x',epoch='a',source='sdk')
        row = dict(name='CH1',site='Fz',valid=True,quality='良好')
        state = dict(device_id='x',provenance='sdk',epoch='a',hz=250,connected=True,
            mapping_confirmed=True,connection_ready=True,channels=[row])
        def ready(**kw):return m.status_match(req,choice,{**state,**kw})['ready']
        self.assertTrue(ready())
        for change in [dict(hz=249),dict(mapping_confirmed=False),dict(connected=False),
            dict(channels=[row,row]),dict(channels=[dict(row,quality='较差')]),
            dict(channels=[dict(row,site=None)]),dict(channels=[dict(row,site='O1')])]:
            self.assertFalse(ready(**change))
        with self.assertRaises(ValueError):ready(epoch='b')
        p=dict(id='abc',category='ble',channels=2,channel_names=['B','A'],sites={'B':'CZ'})
        device=dict(id='x',model='abc',source='sdk')
        self.assertFalse(m.preview(device,[p])['channels'])
        self.assertEqual(m.preview(device,[dict(p,model='abc')])['channels'],
                         [dict(name='B',site=None),dict(name='A',site=None)])
        self.assertEqual(m.preview(dict(device,profile_id='abc'),[p])['channels'],
                         [dict(name='B',site='CZ'),dict(name='A',site=None)])

    def test_origin(self):
        with m.Server(None) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            for key,value in [('Origin','https://example.org'),('Host','example.org'),('X-Open',''),
                              ('Sec-Fetch-Site','cross-site'),('Origin','null')]:
                c=http.client.HTTPConnection(server.host)
                headers={'Content-Type':'application/json','X-Open':'picker','Origin':'http://'+server.host}
                headers[key]=value
                c.request('POST','/picker','{}',headers)
                self.assertEqual(c.getresponse().status,403)
                c.close()
            for op in ('connect','select','metrics','raw','create','disconnect','scan','confirm'):
                c=http.client.HTTPConnection(server.host)
                c.request('POST','/picker',json.dumps(dict(action=op)),
                          {'Content-Type':'application/json','X-Open':'picker','Origin':'http://'+server.host})
                self.assertEqual(c.getresponse().status,403)
                c.close()
            c=http.client.HTTPConnection(server.host)
            c.request('GET','/')
            response=c.getresponse()
            self.assertEqual(response.status,200)
            self.assertIn("script-src 'sha256-",response.headers['Content-Security-Policy'])
            self.assertEqual(response.headers['Referrer-Policy'],'same-origin')
            c.close()
            server.shutdown()

    def test_legacy_read_only(self):
        class Legacy:
            caps=dict(device_control={},methods=[],profiles=[],virtual_devices=[])
            def call(self,method):
                if method!='devices.managed.list': raise AssertionError(method)
                return []
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'test.omnirequirements'
            path.write_text(json.dumps(dict(schema=m.REQUEST_SCHEMA,minHz=100,sites=[dict(site='CZ',required=True)])))
            picker=m.Picker(Legacy(),path)
            state=picker.dispatch({'action':'state'})
            self.assertFalse(state['enabled'])
            self.assertEqual(state['actions'],[])
            with self.assertRaises(ValueError):picker.dispatch(dict(action='connect',id='x'))


def integration():
    runtime = Path(sys.argv[-1]).resolve()
    sys.path.insert(0,str(runtime/'tests'))
    sys.path[:0]=[str(p) for p in runtime.parent.glob('websockets*.whl')]
    from shared_ui_control import LocalAccess,api,broker,brain_reference
    import devices,station
    def replay():
        return devices.clip(runtime.parent/'musmet')
    replay()
    with patch.object(broker,'clip',replay),patch.object(station,'clip',replay), \
            tempfile.TemporaryDirectory() as tmp,patch.object(brain_reference,'root',return_value=Path(tmp)/'ref'):
        hub=broker.Hub(Path(tmp)/'hub')
        hub.access=LocalAccess()
        class Actor:
            def __init__(self,**role):
                self.api=api.ApplicationAPI(broker,hub,lambda h:dict(version=api.V,protocol=broker.PROTOCOL,devices=0,session='fixture'),**role)
                self.call('runtime.negotiate',versions=['1.0'])
                self.role='local-app' if role.get('local_app') else 'reader'
                self.pending={}
                self.refresh()
                if role.get('local_app'):
                    self.caps['device_control']['browser_action']='loopback-navigation/1'
            refresh=m.Relay.refresh
            def invoke(self,conn,revision):
                # Component fixture only. Verify what Chromium really emitted.
                stream=conn.makefile('rb')
                assert stream.readline()==b'POST /picker/action HTTP/1.1\r\n'
                h=http.client.parse_headers(stream)
                assert h['Sec-Fetch-User']=='?1' and h['Sec-Fetch-Mode']=='navigate'
                assert h['Sec-Fetch-Dest']=='document' and h['Sec-Fetch-Site']=='same-origin'
                assert h['Content-Type']=='application/x-www-form-urlencoded'
                body=stream.read(int(h['Content-Length']))
                stream.close()
                assert re.fullmatch(b'intent=[a-f0-9]{64}',body)
                intent=body[7:].decode()
                plan=self.pending.pop(intent)
                assert plan['revision']==revision and plan['origin']==h['Origin']=='http://'+h['Host']
                print('navigation verified',plan['method'],flush=True)
                return dict(intent=intent,result=self.call(plan['method'],**plan['params']))
            def call(self,rpc,**params):
                if rpc=='browser.prepare':
                    intent=secrets.token_hex(32)
                    self.pending[intent]=params
                    return dict(intent=intent)
                method=rpc
                print(self.role if hasattr(self,'role') else 'init',method,flush=True)
                try:return self.api.dispatch(method,params)
                except api.Fault as exc:
                    raise m.probe.ApiError(dict(code=exc.code,retryable=False)) from exc
        first=Actor(local_app=True)
        second=Actor(local_app=True)
        path=Path(tmp)/'test.omnirequirements'
        path.write_text(json.dumps(dict(schema=m.REQUEST_SCHEMA,minHz=250,sites=[dict(site='O1',required=True),dict(site='O2',required=True)])))
        picker=m.Picker(first,path)
        with m.Server(picker) as server:
            print('http://'+server.host+'/',flush=True)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            for command in sys.stdin:
                if command.strip()=='stop':break
                if command.strip()=='deny':hub.access.front=False
                if command.strip()=='allow':hub.access.front=True
                if command.strip()=='second':
                    second.call('devices.connect',key='sim-band',consent=True)
                    print('second OK',flush=True)
                if command.strip()=='read':
                    d=picker.selected
                    readers=[Actor(reader=True),Actor(reader=True)]
                    for reader in readers:
                        m.shared_match(reader.call('devices.shared.list'),d)
                        reader.call('devices.connect',key=d['id'])
                        assert m.status_match(picker.req,d,reader.call('devices.status'))['ready']
                    readers[0].call('devices.release')
                    readers[0].api.close()
                    assert m.status_match(picker.req,d,readers[1].call('devices.status'))['ready']
                    readers[1].call('devices.release')
                    readers[1].api.close()
                    print('readers OK',flush=True)
            server.shutdown()
        first.api.close()
        second.api.close()
        hub.close()

if __name__=='__main__':
    if '--integration' in sys.argv:integration()
    else:unittest.main()
