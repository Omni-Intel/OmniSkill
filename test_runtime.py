"""Offline cross-platform tests for the shared runtime contract."""
import http.client
import json
from pathlib import Path
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
import omni_runtime as rt
import runtime_sources as src
from neural_state import Stream


class Contract(unittest.TestCase):
    def test_quality_mains_steps_and_timing(self):
        import math
        from neural_state import clean
        for freq in (50,60):
            block=src.window('omni-8ch','normal',3)
            ref,_=clean(block)
            for i,t in enumerate(block['t']):
                block['data'][0][i]+=5*math.sin(2*math.pi*freq*t)
            result,info=clean(block)
            self.assertEqual(info['usable_channels'],8)
            self.assertLess(max(abs(a-b) for a,b in zip(ref['data'][0],result['data'][0])),1e-9)
            block['data'][0]=[60*math.sin(2*math.pi*freq*t) for t in block['t']]
            stream=Stream('virtual','test')
            stream.push(block,0)
            self.assertEqual(stream.read(0)['diagnostics']['channel_flags']['1'],'mains')
            block=src.window('omni-8ch','normal',3)
            block['data'][1][20]+=200
            stream.push(block,2)
            self.assertEqual(stream.read(2)['diagnostics']['channel_flags']['2'],'abrupt_step')
            block['t'][9]=block['t'][8]
            stream.push(block,4)
            self.assertEqual(stream.read(4)['reason'],'invalid_window')

    def test_vector_partition_and_erasure(self):
        from types import SimpleNamespace
        from runtime_policy import Memory
        import time
        enc=SimpleNamespace(names=('O1','O2'),vector=[1.]+[0.]*1023)
        now=time.time()
        base=dict(session_id='one',sequence=1,source='virtual',device='headband',layout=[256,['a','b']],
                  method='freq',baseline_method='v2',measured_at=now-172800,abstain=False,
                  bands=[.2,.3],baseline=[.1,.2],foundation=dict(id='encoder',revision='v1'))
        with tempfile.TemporaryDirectory() as tmp:
            store=Memory(Path(tmp))
            def recall(state):
                return store.apply('recall',state,dict(embedding=True),enc)
            self.assertFalse(recall(base)['items'])
            self.assertFalse(store.path.exists())
            body=dict(embedding=True,window='one:1',label='测试')
            self.assertTrue(store.apply('remember',base,body)['abstain'])
            note=store.apply('remember',base,body,enc)
            self.assertFalse(recall(base)['items'])
            other=dict(base,session_id='two',measured_at=now)
            current=recall(other)
            self.assertEqual(current['items'][0]['cosine'],1)
            self.assertEqual(current['baselines']['recent']['sessions'],1)
            self.assertEqual(current['baselines']['today']['sessions'],0)
            self.assertNotIn('vector',json.dumps(current))
            for update in [dict(source='sdk'),dict(device='other'),dict(baseline_method='other'),
                           dict(foundation=dict(id='encoder',revision='v2')),dict(abstain=True,reason='poor')]:
                self.assertFalse(recall(dict(other,**update))['items'])
            enc.names=('O2','O1')
            self.assertFalse(recall(other)['items'])
            enc.names=('O1','O2')
            self.assertTrue(store.apply('forget',dict(abstain=True),note)['deleted'])
            self.assertFalse(recall(other)['items'])
            self.assertEqual(recall(other)['baselines']['recent']['sessions'],0)

    def test_installer_consent_and_integrity(self):
        import model_manager as manager
        import omni_encoder as oe
        import hashlib
        with tempfile.TemporaryDirectory() as tmp, patch('model_manager.run') as run:
            media=Path(tmp)
            root=media/'test'
            weights=root/'weights'
            digest=hashlib.sha256(b'valid').hexdigest()
            (media/'repo.tar.gz').write_bytes(b'valid')
            (media/'sample').write_bytes(b'bad')
            with patch.multiple(oe,HOME=root,WEIGHTS=weights,ASSETS={'sample':digest}), \
                    patch.object(manager,'ARCHIVE',digest),patch.object(manager,'available',return_value=True):
                with self.assertRaises(ValueError):
                    manager.prepare(False,media)
                self.assertFalse(root.exists())
                with self.assertRaisesRegex(ValueError,'verification failed'):
                    manager.prepare(True,media)
                self.assertFalse(weights.exists())
                (media/'sample').write_bytes(b'valid')
                self.assertTrue(manager.prepare(True,media)['changed'])
                self.assertFalse(manager.prepare(True,media)['changed'])
                (weights/'sample').write_bytes(b'corrupt')
                self.assertFalse(manager.inspect()['ready'])
                self.assertTrue(manager.prepare(True,media)['ready'])
                run.assert_not_called()

    def test_baseline_and_rejection(self):
        for device in src.PRESETS:
            stream = Stream('virtual','test')
            for i in range(10):
                frame = src.window(device,'alpha' if not i else 'normal',i)
                stream.push(frame,i*2)
                self.assertEqual(stream.read(i*2)['abstain'], i<9)
            self.assertLess(abs(stream.read(18)['alpha_delta_pp']), 2)
            self.assertEqual(stream.read(23)['reason'], 'stale')
            stream.push(frame,24)
            self.assertEqual(stream.read(24)['baseline_windows'],1)
            frame['data'][0][0] = float('nan')
            stream.push(frame,26)
            self.assertTrue(stream.read(26)['abstain'])
            self.assertNotIn('bands',stream.read(26))

    def test_model_gate(self):
        from unittest.mock import Mock
        encoder = Mock()
        encoder.encode.return_value = {'dimensions':1024}
        runtime = rt.Runtime(manual=True,encoder=encoder)
        for _ in range(9):
            self.assertNotIn('foundation',runtime.handle('step'))
        encoder.encode.assert_not_called()
        self.assertEqual(runtime.handle('step')['decision'],'embedding_only')
        self.assertTrue(runtime.handle('state')['model_abstain'])
        encoder.encode.assert_called_once()
        encoder.encode.side_effect = ValueError('invalid')
        self.assertEqual(runtime.handle('step')['reason'],'encoder_error')
        self.assertNotIn('foundation',runtime.handle('state'))
        encoder.reset.assert_called()

    def test_model_inputs(self):
        from argparse import Namespace
        import omni_encoder as oe
        args = Namespace(command='live',board='ganglion',channels=None)
        with self.assertRaises(ValueError):
            oe.channels_for(args)
        args.channels = 'C3,C4'
        with self.assertRaises(ValueError):
            oe.channels_for(args)
        args.channels += ',O1,O2'
        self.assertEqual(oe.channels_for(args),('C3','C4','O1','O2'))
        with tempfile.TemporaryDirectory() as tmp, patch.object(oe,'WEIGHTS',Path(tmp)):
            with self.assertRaises(FileNotFoundError):
                oe.Encoder(oe.DEMO8)
            (Path(tmp)/'model.safetensors').write_bytes(b'broken')
            with self.assertRaisesRegex(ValueError,'verification failed'):
                oe.Encoder(oe.DEMO8)

    def test_sdk_reader(self):
        from contextlib import contextmanager
        @contextmanager
        def fake(port,seconds):
            self.assertEqual(port,'serial://FAKE')
            yield 250, ['CH'+str(i) for i in range(8)], ((i/250,[float(i%10)]*8) for i in range(1000))
        with patch('omni_device.source',fake):
            blocks=list(src.live_windows('serial://FAKE',4))
        self.assertEqual([len(b['t']) for b in blocks],[500,500])
        self.assertEqual([b['gaps'] for b in blocks],[0,0])
        with self.assertRaises(ValueError):
            rt.Runtime(port='serial://FAKE').handle('alpha')

    def test_session(self):
        with tempfile.TemporaryDirectory() as base, patch.object(rt.ref,'generation',return_value='allowed') as grant:
            folder=Path(base)/'runtime'
            active=rt.Runtime(manual=True)
            ready=threading.Event()
            thread=threading.Thread(target=rt.serve,args=(active,folder,ready))
            thread.start()
            try:
                self.assertTrue(ready.wait(5))
                data=json.loads((folder/'session.json').read_text())
                conn=http.client.HTTPConnection(rt.HOST,data['port'],timeout=3)
                conn.request('POST','/v1/state')
                self.assertEqual(conn.getresponse().status,403)
                conn.close()
                with self.assertRaises(OSError):
                    with rt.exclusive(folder):
                        self.fail('Duplicate owner')
                self.assertEqual(rt.request('state',folder),rt.request('state',folder))
                grant.return_value='pause:new'
                self.assertTrue(active.handle('state')['abstain'])
                self.assertTrue(active.done.is_set())
            finally:
                active.done.set()
                thread.join(5)
            self.assertFalse((folder/'session.json').exists())

    def test_duration(self):
        session=rt.Runtime(seconds=0)
        self.assertEqual(session.handle('state')['reason'],'stopped')

    @unittest.skipIf(os.name=='nt','Legacy macOS monitor')
    def test_monitor(self):
        from background_monitor import Gate
        gate=Gate()
        for i in range(10):
            frame=src.window('omni-8ch','alpha' if i==0 else 'normal',i)
            gate.update(frame,None)
        self.assertEqual(gate.streak,0)
        gate.update(src.window('omni-8ch','alpha',10),None)
        self.assertEqual(gate.streak,2)
        gate.update(src.window('omni-8ch','poor',11),None)
        self.assertEqual(gate.streak,0)



    def test_grant_scope_and_revocation(self):
        r=rt.Runtime(manual=True)
        entry=r.action('grant',dict(name='one',scopes=['state'],seconds=30),r.grants.owner)
        other=r.action('grant',dict(name='two',scopes=['events'],seconds=30),r.grants.owner)
        token=entry['token']
        self.assertNotIn('token',r.grants.listing()[0])
        with self.assertRaises(PermissionError):
            r.action('stop',{},token)
        for method in ('grant','remember','events','recall','revoke','alpha'):
            with self.assertRaises(PermissionError):
                r.action(method,{},token)
        self.assertEqual(r.action('state',{},token),r.action('events',{},other['token']))
        r.action('revoke',dict(client_id=entry['client_id']),r.grants.owner)
        with self.assertRaises(PermissionError):
            r.action('state',{},token)
        self.assertTrue(r.action('events',{},other['token'])['abstain'])
        r.grants.clients[other['client_id']]['expires_at']=0
        with self.assertRaises(PermissionError):
            r.action('events',{},other['token'])

    def test_saved_summary_boundaries(self):
        from runtime_policy import Memory
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            store=Memory(root)
            info=dict(session_id='a',source='virtual',device='test',layout=[250,['CH1']],
                      method='test',baseline_method='test',alpha_delta_pp=1.0,beta_delta_pp=3.0,
                      sequence=7,abstain=False,measured_at=1)
            self.assertFalse(store.apply('bookmarks',info,{})['items'])
            self.assertFalse(store.path.exists())
            with self.assertRaises(ValueError):
                store.apply('remember',info,dict(window='a:6',label='test'))
            note=store.apply('remember',info,dict(window='a:7',label='我的模拟片段'))
            self.assertEqual(store.apply('recall',info,{})['items'],[])
            again=dict(info,measured_at=2,alpha_delta_pp=4,beta_delta_pp=7)
            self.assertEqual(Memory(root).apply('recall',again,{})['items'][0]['distance_pp'],5)
            for changes in (dict(source='sdk'),dict(method='v2'),dict(layout=[500,['CH1']]),dict(abstain=True,reason='stale')):
                self.assertFalse(store.apply('recall',dict(again,**changes),{})['items'])
            self.assertTrue(store.apply('forget',again,note)['deleted'])
            self.assertFalse(store.apply('recall',again,{})['items'])

    def test_model_guard(self):
        from runtime_decoder import decode
        from unittest.mock import Mock
        model=Mock(version='fixture')
        self.assertTrue(decode(model,dict(abstain=True))['model_abstain'])
        model.predict.assert_not_called()
        for value in (None,{},dict(state='x',probability=2,confidence=0.5),
                      dict(state='x',probability=0.1,confidence=float('nan'))):
            model.predict.return_value=value
            self.assertTrue(decode(model,dict(abstain=False))['model_abstain'])
        model.predict.return_value=dict(state='test',probability=.5,confidence=.7)
        self.assertEqual(decode(model,dict(abstain=False))['model'],'fixture')

    def test_third_party_stream(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        for device,bid,hz,n in [('cyton',0,250,8),('ganglion',1,200,4),('daisy',2,125,16)]:
            with self.subTest(device=device):
                shim=Mock()
                board=shim.return_value
                shim.get_sampling_rate.return_value=hz
                shim.get_eeg_channels.return_value=list(range(n))
                shim.get_timestamp_channel.return_value=n
                board.get_board_data_count.return_value=2*hz
                board.get_board_data.return_value=[list(range(2*hz))]*n+[[i/hz for i in range(2*hz)]]
                module=SimpleNamespace(BoardShim=shim,BrainFlowInputParams=SimpleNamespace)
                with patch.dict(sys.modules,{'brainflow.board_shim':module}):
                    source=src.brainflow_windows(device,'test',4)
                    block=next(source)
                    self.assertEqual((block['gaps'],block['hz'],len(block['channels'])),(0,hz,n))
                    self.assertEqual(shim.call_args.args[0],bid)
                    self.assertEqual(shim.call_args.args[1].serial_port,'test')
                    with self.assertRaises(ValueError):
                        next(source)
                    board.stop_stream.assert_called_once()
                    board.release_session.assert_called_once()

    def test_trigger_dedup_and_cooldown(self):
        from runtime_policy import Trigger
        signal=Trigger()
        def push(n,alpha,reason='ready'):
            return signal.observe(dict(sequence=n,alpha_delta_pp=alpha,
                                      reason=reason,abstain=reason!='ready'))
        self.assertEqual(push(1,0),'ready')
        self.assertIsNone(push(2,14))
        self.assertIsNone(push(2,14))
        self.assertEqual(push(3,14),'alpha_rise')
        self.assertIsNone(push(4,14))
        self.assertEqual(push(5,0,'stale'),'suspended')
        self.assertEqual(push(6,0),'ready')
        self.assertIsNone(push(7,-11))
        self.assertIsNone(push(8,-11))


if __name__=='__main__':
    unittest.main(verbosity=2)
