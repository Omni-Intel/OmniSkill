"""Run with a sibling Runtime checkout on sys.path (tests + websockets).
Uses Runtime's local peer fixture without foreground privileges or installed devices."""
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
from unittest.mock import patch, MagicMock

sys.path.insert(0,str(Path(__file__).parent/'skills/omni-eeg/scripts'))
import runtime_device_manager as m


class PickerTest(unittest.TestCase):
    def test_installed_page_digest(self):
        import hashlib
        page=Path(m.__file__).with_name('device_picker.html').read_text(encoding='utf-8')
        self.assertEqual(hashlib.sha256(page.encode()).hexdigest(),m.PAGE_SHA256)

    def test_layout(self):
        req = dict(sites=[dict(site='FZ',required=True),dict(site='CZ',required=False)],minHz=250)
        choice = dict(id='x',epoch='a',source='sdk')
        row = dict(name='CH1',site='Fz',valid=True,quality='良好')
        state = dict(device_id='x',provenance='sdk',epoch='a',hz=250,connected=True,
            mapping_confirmed=True,connection_ready=True,unit='uV',channels=[row])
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

    def test_wire_unit(self):
        for sites,hz in [(('FP1','O2'),250),(('F4','F3'),500)]:
            for source in ('sdk','virtual'):
                with self.subTest(source=source,sites=sites,hz=hz):
                    req=dict(sites=[dict(site=x,required=True) for x in sites],minHz=hz)
                    selected=dict(id='x',source=source,epoch='a')
                    channels=[dict(name=x,site=x,valid=True,quality='良好') for x in sites]
                    state=dict(device_id='x',provenance=source,epoch='a',hz=hz,connected=True,
                               mapping_confirmed=True,connection_ready=True,channels=channels,unit='uV')
                    def match(data):return m.status_match(req,selected,data)
                    relay=MagicMock()
                    relay.caps=dict(virtual_devices=[],profiles=[],methods=[])
                    row=dict(id='x',provenance=source,epoch='a',connected=True,selected=True,label='test')
                    with patch.object(m,'read_requirements',return_value=(req,'digest')):
                        picker=m.Picker(relay,None)
                    picker.selected=selected
                    def current(status,quality):
                        relay.call.side_effect={'devices.managed.list':[row],'devices.status':status,
                                                'devices.quality':quality}.__getitem__
                        return picker.snapshot()['current']
                    self.assertTrue(match(state)['ready'])
                    self.assertTrue(current(state,state)['ready'])
                    for unit in ('mV','',' ','unknown','µV','μV',None,1):
                        bad=dict(state,unit=unit)
                        if unit is None:del bad['unit']
                        self.assertIn('UNIT_MISMATCH',m.input_issue(match(bad)))
                        for actual in (match(bad),current(state,bad),current(bad,state)):
                            self.assertFalse(actual['compatible'])
                            self.assertFalse(actual['ready'])
                    for change in [dict(hz=0),dict(hz=hz-1),dict(channels=channels[:1])]:
                        self.assertFalse(match(dict(state,**change))['ready'])
                    for change in [dict(epoch='old'),dict(hz=-1),dict(hz=str(hz))]:
                        with self.assertRaises(ValueError):match(dict(state,**change))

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

    def test_no_switches_or_implicit_start(self):
        class Relay:
            caps=dict(methods=[],virtual_devices=[],profiles=[])
            def call(self,method):
                if method!='devices.managed.list':raise AssertionError(method)
                return []
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'input.omnirequirements'
            path.write_text(json.dumps(dict(schema=m.REQUEST_SCHEMA,minHz=100,sites=[dict(site='CZ',required=True)])))
            picker=m.Picker(Relay(),path)
            snap=picker.snapshot()
            self.assertIsNone(snap['current'])
            snap['devices']=[dict(id='x')]
            self.assertIn(('start','x','devices.connect',dict(key='x',start=True),''),list(picker.plans(snap)))
            snap.update(active=[dict(id='x',epoch='one')],current=dict(id='x',epoch='one'))
            self.assertEqual([a[2:] for a in picker.plans(snap) if a[1]=='x'],
                             [('devices.disconnect',dict(key='x'),'one')])
            page=Path(m.__file__).with_name('device_picker.html').read_text()
            for control in ('metrics','raw','share'):
                self.assertNotIn('id="'+control+'"',page)

    def test_loss_reason_reaches_creator_without_reusing_old_source(self):
        relay=MagicMock()
        relay.caps=dict(methods=[],virtual_devices=[],profiles=[])
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'case.omnirequirements'
            path.write_text(json.dumps(dict(schema=m.REQUEST_SCHEMA,minHz=250,sites=[
                dict(site=s,required=True) for s in ('FZ','CZ','PZ')])))
            for lost in ('DISCONNECTED','SOURCE_CHANGED'):
                picker=m.Picker(relay,path)
                picker.selected=dict(id='one',source='virtual',epoch='first')
                relay.call.return_value=[] if lost=='DISCONNECTED' else [
                    dict(id='one',provenance='virtual',epoch='second',connected=True,selected=True,label='cap')]
                receipt=picker.dispatch(dict(action='receipt'))
                self.assertIsNone(receipt['selected'])
                with patch.object(m,'state_receipt',return_value=(12345,receipt)),patch.object(m,'reader_status') as reader:
                    result=m.manager_status(None,None,path)
                    self.assertFalse(result['ready'])
                    self.assertTrue(result['reason'].startswith(lost))
                    self.assertEqual(result['reason'],picker.error)
                    reader.assert_not_called()

    def test_required_interfaces(self):
        methods=['runtime.negotiate','runtime.health','runtime.capabilities',
            'devices.managed.list','devices.managed.select','devices.connect','devices.release',
            'devices.status','devices.quality','devices.confirmMapping','devices.disconnect',
            'devices.scan.start','devices.scan.cancel','devices.scan.results',
            'streams.subscribe','streams.next','streams.unsubscribe',
            'channels.subscribe','channels.next','channels.revoke']
        caps=dict(api_version='1.0',methods=methods,raw_eeg=True,
                  channels=dict(permission='local',raw_by_default=True,requires_confirmed_mapping=True),
                  device_control=dict(policy='runtime-owner/1',browser_action='loopback-navigation/1',owner_lifetime='runtime',user_action_required=True),
                  source_sharing=dict(policy='local-open/1',metrics_default=True,raw_default=True,
                                      source_selection='user',attach_only=True,consumer_extends_capture=False))
        m.probe.picker_capabilities(caps)
        # Capabilities are additive. Neither the release name nor the number
        # of other applications with a connected source decides readiness.
        m.probe.picker_capabilities(dict(caps,methods=methods+['additional.method']))
        for group, fields in [('source_sharing',['metrics_default','raw_default','attach_only','consumer_extends_capture']),
                              ('channels',['raw_by_default','requires_confirmed_mapping']),
                              ('device_control',['user_action_required'])]:
            for field in fields:
                with self.subTest(field=field), self.assertRaises(m.probe.Incompatible):
                    m.probe.picker_capabilities({**caps,group:{**caps[group],field:not caps[group][field]}})
        for change in [dict(source_sharing={}),dict(raw_eeg=False),
                       dict(device_control={}),dict(channels={}),dict(methods=methods[:-1])]:
            with self.assertRaises(m.probe.Incompatible):
                m.probe.picker_capabilities(dict(caps,**change))
        with self.assertRaisesRegex(RuntimeError,'INVALID_RESPONSE'):
            m.probe.picker_capabilities(dict(caps,methods=None))
        self.assertEqual([json.loads(x)['method'] for x in m.probe._REQUEST.splitlines()],
            ['runtime.negotiate','runtime.capabilities','runtime.health'])

    def test_sdk_receipt(self):
        selected=dict(id='x',source='sdk',epoch='one')
        req=dict(sites=[dict(site='FZ',required=True)],minHz=250)
        state=dict(device_id='x',provenance='sdk',epoch='one',connected=True,mapping_confirmed=True,
                   connection_ready=True,unit='uV',hz=250,channels=[dict(name='CH1',site='FZ',valid=True,quality='良好')])
        sdk=MagicMock()
        reader=sdk.reader.return_value.__enter__.return_value
        reader.status.return_value=state
        reader.quality.return_value=state
        receipt=(12345,dict(selected=selected,revision=1))
        root=Path('/verified')
        with patch.object(m,'runtime_sdk',return_value=sdk), patch.object(m.loader,'discover',return_value={}), \
             patch.object(m,'read_requirements',return_value=(req,'digest')), patch.object(m,'state_receipt') as current:
            current.return_value=receipt
            result=m.manager_status(root,{},None)
            self.assertTrue(result['ready'])
            self.assertFalse(any('shar' in k for k in result))
            reader.connect.assert_called_once_with('x')
            reader.status.assert_called_once_with()
            reader.quality.assert_called_once_with()
            reader.disconnect.assert_not_called()
            sdk.reader.return_value.__exit__.assert_called_once()
            reader.quality.return_value=dict(state,epoch='two')
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):m.manager_status(root,{},None)
            reader.quality.return_value=state
            current.side_effect=[receipt,(12345,dict(selected=selected,revision=2))]
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):m.manager_status(root,{},None)

    def test_error_detail(self):
        error=m.probe.ApiError(dict(code='BLUETOOTH_PERMISSION',message='系统未允许蓝牙访问。',retryable=False))
        self.assertEqual(error.detail('扫描'),'扫描 · BLUETOOTH_PERMISSION · 系统未允许蓝牙访问。')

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
                if self.role=='local-app':self.refresh()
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
                    raise m.probe.ApiError(api.failure(exc.code)) from exc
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
                if command.strip()=='second':
                    second.call('devices.connect',key='sim-band',start=True)
                    print('second OK',flush=True)
                if command.strip()=='read':
                    d=picker.selected
                    readers=[Actor(reader=True),Actor(reader=True)]
                    for reader in readers:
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
