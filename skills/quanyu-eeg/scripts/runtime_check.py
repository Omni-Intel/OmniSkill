"""Portable integration exercise, isolated from the user's live session."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import omni_runtime as rt
import runtime_transport as transport


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def exercise(out,encoder=None):
    out = out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    frames = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)/'.quanyu-eeg'/'runtime'
        runtime = rt.Runtime(manual=True,seconds=300,encoder=encoder)
        # The isolated test never reads an active SDK endpoint or its credentials.
        ready = threading.Event()
        server = threading.Thread(target=rt.serve,args=(runtime,root,ready),daemon=True)
        server.start()
        check(ready.wait(8),'Simulator not started')
        owner = transport.credentials(root)
        def grant(name,scopes):
            return dict(rt.request('grant',root,dict(name=name,scopes=scopes,seconds=280)),
                        port=owner['port'],ws_port=owner['ws_port'])
        listener = grant('test-events',['events'])
        reader = grant('test-state',['state'])
        reader_path = root/'reader.json'
        transport.private_file(reader_path,reader)
        def send(cmd='state'):
            return rt.request(cmd,root)
        env = dict(os.environ,HOME=tmp,USERPROFILE=tmp,OMNI_CLIENT_FILE=str(reader_path))
        agent = subprocess.Popen([sys.executable,'-IB','-X','utf8',str(rt.BRAIN),'runtime','mcp'],
                                 env=env, stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        lines = queue.Queue()
        def listen():
            for line in agent.stdout:
                lines.put(line)
        threading.Thread(target=listen,daemon=True).start()
        def rpc(method,**params):
            message = dict(jsonrpc='2.0',id=1,method=method,params=params)
            agent.stdin.write(json.dumps(message)+'\n')
            agent.stdin.flush()
            try:
                return json.loads(lines.get(timeout=50))['result']
            except queue.Empty:
                raise RuntimeError('MCP timeout')
        def capture(cmd,reason):
            state = send(cmd)
            view = json.loads(rpc('tools/call',name='get_neural_snapshot',arguments={})['content'][0]['text'])
            end = time.monotonic()+6
            while True:
                pushed = json.loads(ws.recv(timeout=max(.01,end-time.monotonic())))
                if pushed==state:
                    break
                check(time.monotonic()<end,'WebSocket did not converge')
            check(state == view == send() == pushed, 'Clients disagree: '+cmd)
            check(state['reason']==reason and state['source']=='virtual', 'Unexpected state: '+cmd+' / '+state['reason'])
            check(state['abstain']==(reason!='ready'), 'Abstention: '+cmd)
            check(('bands' in state)==(reason=='ready'), 'Leaked old data: '+cmd)
            if encoder is not None:
                check(('foundation' in state)==(reason=='ready'), 'Embedding gate: '+cmd)
                check(state['model_abstain'] and state['probability'] is None and state['confidence'] is None,
                      'An encoder is not a classifier')
                if reason=='ready':
                    check(state['foundation']['dimensions']==1024,'Unexpected dimension')
            frames.append(state)
            return state
        def warmup():
            for _ in range(9):
                send('step')
        ws = None
        try:
            rpc('initialize',protocolVersion='2024-11-05',capabilities={},
                clientInfo={'name':'acceptance','version':'1'})
            check(len(rpc('tools/list')['tools'])==1,'Read-only MCP')
            ws = transport.subscribe(listener)
            check(json.loads(ws.recv(timeout=5))['reason']=='connecting','Initial event')
            capture('normal','calibrating')
            warmup()
            capture('state','ready')
            if encoder is not None:
                import runtime_sources as src
                v0 = encoder.vector.copy()
                normal_mark = rt.request('remember',root,dict(window='now',label='普通节律',embedding=True))
            first = capture('alpha','ready')
            if encoder is not None:
                delta = float(encoder.np.linalg.norm(v0-encoder.vector))
                check(delta>1e-6,'Encoder did not respond to input change')
            check(first['alpha_delta_pp']>10,'alpha shift')
            key = first['session_id']+':'+str(first['sequence'])
            note = rt.request('remember',root,dict(window=key,label='synthetic-test-only'))
            if encoder is not None:
                alpha_mark = rt.request('remember',root,dict(window=key,label='模拟写作片段',embedding=True))
                check(len(rt.request('recall',root,dict(embedding=True))['items'])==1,'Self match')
            shifted = send('step')
            check(shifted['trigger']=='alpha_rise','Two-window trigger')
            check(json.loads(ws.recv(timeout=5))==shifted,'Trigger delivery')
            if encoder is not None:
                matches = rt.request('recall',root,dict(embedding=True))
                check(len(matches['items'])==2 and matches['items'][0]['id']==alpha_mark['id'],'Wrong nearest window')
                try:
                    rt.request('recall',root,dict(embedding=True),settings=reader)
                    raise RuntimeError('Read-only client saw memory')
                except ValueError as exc:
                    check('403' in str(exc),'Unexpected permission error')
            check(send('recall')['items'][0]['id']==note['id'],'Local recall')
            check(rt.request('forget',root,dict(id=note['id']))['deleted'],'Local deletion')
            check(capture('beta','ready')['alpha_delta_pp']<-10,'beta shift')
            before = encoder.calls if encoder is not None else None
            capture('poor','poor_signal')
            check(send('recall')['abstain'],'No recall on bad signal')
            if encoder is not None:
                check(rt.request('recall',root,dict(embedding=True))['abstain'],'Recall without signal')
            capture('dropout','invalid_window')
            capture('disconnect','disconnected')
            capture('reconnect','calibrating')
            if encoder is not None:
                check(encoder.calls==before and encoder.vector is None,'Bad signal reached the encoder')
            warmup()
            capture('state','ready')
            with runtime.lock:
                runtime.stream.at -= 6
            capture('state','stale')
            capture('normal','calibrating')
            warmup()
            capture('state','ready')
            rt.request('revoke',root,dict(client_id=listener['client_id']))
            try:
                ws.recv(timeout=4)
                raise RuntimeError('Revoked subscription remained open')
            except transport.ConnectionClosed:
                pass
            check(rt.request(settings=reader)==send(),'Independent reader')
            stop = send('stop')
            check(stop['abstain'] and stop['reason']=='stopped','Stop')
            frames.append(stop)
            server.join(5)
            check(not server.is_alive() and not (root/'session.json').exists(),'Session cleanup')
            if encoder is not None:
                # Reopen the database and recalibrate a different Runtime session.
                from runtime_policy import Memory
                second = rt.Runtime(manual=True,encoder=encoder)
                second.memory = Memory(root)
                # Use unseen noise seeds, never replay the bookmarked signal.
                with second.lock:
                    for seed in range(100,110):
                        second.publish(src.window('omni-8ch','normal',seed))
                current = second.handle('state')
                check(current['reason']=='ready' and current['session_id']!=first['session_id'],
                      'Second session did not re-calibrate')
                def action(cmd,**body):
                    return second.action(cmd,body,second.grants.owner)
                again = action('recall',embedding=True)
                check(again['items'][0]['id']==normal_mark['id'] and
                      again['baselines']['recent']['sessions']==1 and again['items'][0]['cosine']<1,'Cross-session recall')
                for mark in (normal_mark,alpha_mark):
                    check(action('forget',id=mark['id'])['deleted'],'Delete embedding')
                check(not action('recall',embedding=True)['items'] and not action('bookmarks')['items'],'Residual memory')
                second.handle('stop')
            closed = json.loads(rpc('tools/call',name='get_neural_snapshot')['content'][0]['text'])
            check(closed['abstain'] and closed['reason']=='unavailable','MCP after stop')
        finally:
            if ws:
                ws.close()
            runtime.done.set()
            agent.stdin.close()
            try:
                agent.wait(timeout=5)
            except subprocess.TimeoutExpired:
                agent.kill()
                agent.wait()
            agent.stdout.close()
            server.join(5)
    record = dict(source='virtual',hardware_verified=False,clients=['HTTP','MCP','WebSocket'],
                  checks=['trigger','recall','delete','reject_poor','revoke','independent_reader'],
                  accelerated=True,frames=frames)
    if encoder is not None:
        import omni_encoder as oe
        # Same original window and same channel order through the upstream public API.
        from neural_state import clean
        block,_ = clean(src.window('omni-8ch','normal',9))
        x = encoder.resample(encoder.np.asarray(block['data'],dtype='float32'),4,5,axis=-1)
        with encoder.torch.inference_mode():
            direct = encoder.model.extract_features(encoder.torch.from_numpy(x[None]),
                channel_names=encoder.names,pool='mean')[0].cpu().numpy()
        direct = direct/encoder.np.linalg.norm(direct)
        max_error = float(encoder.np.abs(v0-direct).max())
        check(max_error<1e-5,'Upstream features do not match')
        record['encoder'] = dict(id=oe.MODEL_ID,revision=oe.REVISION,code_revision=oe.CODE,
            sha256=oe.ASSETS,parameters=encoder.params,channels=encoder.names,device='cpu',
            load_ms=encoder.load_ms,torch=encoder.torch.__version__,calls=encoder.calls,
            direct_api_max_abs_error=max_error,changed_input_l2=delta,task_head=False,
            simulated_montage=True,raw_saved=False)
        record['memory'] = dict(first_session=matches,second_session=again,second_id=current['session_id'],
                                deleted=2,remaining=0,temporary=True,second_seed=seed,second_baseline_windows=current['baseline_windows'])
        record['checks'] += ['vector_ranking','cross_session_recall','embedding_delete','recall_scope',
                             'verified_weights','official_api_equivalence','changed_input','encoder_gate']
    template = Path(__file__).with_name('runtime_demo.html').read_text(encoding='utf8')
    payload = json.dumps(record,allow_nan=False).replace('<','\\u003c')
    (out/'report.json').write_text(payload,encoding='utf8')
    (out/'index.html').write_text(template.replace('/*TRACE*/null',payload),encoding='utf8')
    return dict(passed=True,source='virtual',session_id=frames[0]['session_id'],
                clients=record['clients'],checks=record['checks'],matched=len(frames)-1,encoder=record.get("encoder",{}).get("id"),stopped=True,hardware_verified=False,output=str(out))
