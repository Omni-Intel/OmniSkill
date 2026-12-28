"""Opt-in local, bounded session. One producer, snapshot reads never acquire data."""
import argparse
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import brain_reference as ref
from runtime_core import Runtime
from runtime_mcp import mcp
from runtime_transport import (HOST,ROOT,serve,exclusive,request,credentials,private_file,
                               WebSocketException,watch)
import runtime_sources as src
import omni_encoder

BRAIN = Path(__file__).resolve().with_name('brain')


def start(args):
    flags = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS) if os.name=='nt' else dict(start_new_session=True)
    child = subprocess.Popen([sys.executable,'-IB','-X','utf8',str(BRAIN),'runtime','serve',
                              '--device',args.device,'--seconds',str(args.seconds),
                              *(['--omnieeg'] if args.omnieeg else [])],
                             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**flags)
    for _ in range(1200 if args.omnieeg else 300):
        if child.poll() is not None:
            break
        try:
            if json.loads((ROOT/'session.json').read_text())['pid'] == child.pid:
                return request()
        except (OSError,ValueError):
            pass
        time.sleep(.1)
    if child.poll() is None:
        child.terminate()
    raise ValueError('Start failed. Check for an existing session or paused access.')


def ensure_virtual(args):
    """Owner only. Reuse a matching session without extending its consent."""
    if not args.confirm or not args.virtual:
        raise ValueError('Explicit consent and virtual source required')
    try:
        cfg = credentials()
    except FileNotFoundError:
        cfg = None
    if cfg is not None:
        if cfg.get('source') != 'virtual':
            raise ValueError('Different source active')
        try:
            state = request(settings=cfg)
        except ConnectionRefusedError:
            pass  # serve still takes the exclusive device lock
        else:
            if state['device'] != args.device or state['reason'] == 'stopped':
                raise ValueError('Existing session incompatible or stopping')
            return dict(state, lifecycle='reused')
    return dict(start(args), lifecycle='started')


def main(argv):
    parser = argparse.ArgumentParser(prog='brain runtime')
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('start','serve','live','ensure'):
        p = sub.add_parser(name)
        p.add_argument('--seconds',type=int,default=300)
        if name == 'ensure':
            p.set_defaults(omnieeg=False)
        else:
            p.add_argument('--omnieeg',action='store_true')
        if name == 'ensure':
            p.add_argument('--virtual',action='store_true')
            p.add_argument('--confirm',action='store_true')
        if name in ('serve','live'):
            p.add_argument('--panel',action='store_true')
        if name == 'live':
            p.add_argument('--port',required=True)
            p.add_argument('--channels',help='Verified comma-separated electrode order')
            p.add_argument('--board',choices=['cyton','daisy','ganglion'])
        else:
            p.add_argument('--device',choices=src.PRESETS,default='omni-8ch')
    app=sub.add_parser('app',help='创建有独立 App ID 的实时应用')
    app.add_argument('--out',required=True,type=Path)
    app.add_argument('--name')
    app.add_argument('--input-spec',type=Path,help='omni.input.v1 应用采集位置声明')
    app.add_argument('--control',choices=['trigger','continuous','scan4'],help='生成只消费控制事件的桌面应用')
    app.add_argument('--idea',default='')
    app.add_argument('--id')
    rename=sub.add_parser('rename',help='修改应用显示名，保留 App ID')
    rename.add_argument('--project',required=True,type=Path)
    rename.add_argument('--name',required=True)
    view = sub.add_parser('view')
    view.add_argument('--source',choices=['virtual','real'])
    action=view.add_mutually_exclusive_group()
    action.add_argument('--link',action='store_true',help='启动或复用设备页，返回可点击链接，不弹浏览器')
    action.add_argument('--status',action='store_true',help='只查设备选择和当前来源，不启动服务')
    gui = sub.add_parser('gui')
    gui.add_argument('--gui-port',type=int,default=8766)
    gui.add_argument('--seconds',type=int,default=300)
    gui.add_argument('--virtual',action='store_true')
    gui.add_argument('--panel',action='store_true')
    parser.add_argument('--client-file',default=os.environ.get('OMNI_CLIENT_FILE'))
    model = sub.add_parser('model')
    model.add_argument('action',choices=['check','install','recommend'])
    mode=model.add_argument_group('model selection')
    mode.add_argument('--use',help='raw, bandpower, motor-imagery, ssvep, erp, emotion, attention, fatigue, classification, encoder')
    mode.add_argument('--commercial',action='store_true')
    model.add_argument('--wheels',type=Path)
    model.add_argument('--bundle',type=Path)
    model.add_argument('--confirm',action='store_true')
    grant = sub.add_parser('grant')
    grant.add_argument('name')
    grant.add_argument('--scopes',nargs='+',choices=['state','events','recall'],default=['state'])
    grant.add_argument('--seconds',type=int,default=120)
    sub.add_parser('revoke').add_argument('client_id')
    remember = sub.add_parser('remember')
    sub.add_parser('recall').add_argument('--embedding',action='store_true')
    remember.add_argument('--embedding',action='store_true')
    remember.add_argument('--window',required=True)
    sub.add_parser('forget').add_argument('id')
    for name in ('state','stop','mcp','clients','bookmarks','capabilities'):
        sub.add_parser(name)
    sub.add_parser('watch').add_argument('--seconds',type=int,default=60)
    sub.add_parser('simulate').add_argument('scene',choices=src.SCENES)
    test = sub.add_parser('test')
    test.add_argument('--out',type=Path,required=True)
    test.add_argument('--omnieeg',action='store_true',help='Run the optional local OmniEEG encoder')
    args = parser.parse_args(argv)
    try:
        if not 2 <= getattr(args,'seconds',300) <= 900:
            raise ValueError('Duration must be 2..900 seconds')
        cmd = args.command
        if args.client_file and cmd not in ('state','watch','mcp','recall'):
            raise ValueError('Client mode is read-only')
        use_encoder = getattr(args,'omnieeg',False)
        if use_encoder and cmd!='live' and omni_encoder.PYTHON.is_file() and Path(sys.prefix).resolve()!=(omni_encoder.HOME/'venv').resolve():
            raise SystemExit(subprocess.call([omni_encoder.interpreter(),'-IB','-X','utf8',str(BRAIN),'runtime',*argv]))
        def encoder():
            return omni_encoder.Encoder(omni_encoder.channels_for(args)) if use_encoder else None
        if cmd == 'model':
            import model_manager
            if args.action=='recommend':
                result=model_manager.recommend(args.use,args.commercial)
            elif args.use or args.commercial:
                raise ValueError('Use model recommend for selection')
            elif args.action=='check':
                result=model_manager.inspect()
            else:
                result=model_manager.prepare(args.confirm,args.bundle,args.wheels)
        elif cmd == 'capabilities':
            import importlib.util
            result = dict(transports=['cli','stdio-mcp','http','websocket'],
                          virtual=list(src.PRESETS),scripted_inputs=src.TAGS,sdk_installed=bool(importlib.util.find_spec('omnibci')),
                          brainflow_installed=bool(importlib.util.find_spec('brainflow')),
                          foundation_model=omni_encoder.status(),hardware_verified=False)
        elif cmd == 'test':
            from runtime_check import exercise
            result = exercise(args.out,encoder=encoder())
        elif cmd == 'mcp':
            return mcp(args.client_file)
        elif cmd == 'rename':
            from app_profile import profile
            name,app_id=profile(args.project,args.name,rename=True)
            result=dict(name=name,app_id=app_id)
        elif cmd == 'app':
            from app_profile import profile
            import shutil
            import eeg_input,runtime_control
            spec=eeg_input.load(args.input_spec) if args.input_spec else (runtime_control.POSTERIOR if args.control else eeg_input.DEFAULT)
            if args.control and (spec['mode']!='sites' or spec['min_hz']<100):
                raise ValueError('控制应用须声明位置，采样率至少 100 Hz')
            args.out.mkdir(parents=True,exist_ok=False)
            (args.out/'eeg-input.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2),encoding='utf8')
            title,app_id=profile(args.out,args.name,args.idea,args.id)
            for name in ('eeg_input.py','runtime_client.py','runtime_app.py','runtime_app.html','runtime_home.py'):
                shutil.copyfile(Path(__file__).with_name(name),args.out/name)
            if args.control:
                for suffix in ('py','html'):
                    shutil.copyfile(BRAIN.parent/('runtime_play.'+suffix),args.out/('runtime_app.'+suffix))
                (args.out/'control.json').write_text(json.dumps(dict(default=runtime_control.declaration(args.control)),indent=2),encoding='utf8')
            runtime_dir=args.out/'runtime'
            runtime_dir.mkdir()
            for filename in ('runtime_direct.py','runtime_view.py','runtime_control.py','eeg_input.py','runtime_signal.py','runtime_links.py','runtime_view.html',
                    'omni-ble-address','vendor/corebluetooth-address-LICENSE.txt','runtime_panel.py',
                    'runtime_live.html','runtime_core.py','runtime_transport.py','runtime_sources.py','emotion_studio.py','emotion_archive.py','emotion_plan.py',
                    'runtime_policy.py','runtime_decoder.py','brain_reference.py','signal_io.py',
                    'omni_device.py','layout_protocol.py','runtime_apps.py','neural_state.py','neural_memory.py','starter.py',
                    'vendor/websockets-15.0.1-py3-none-any.whl','vendor/websockets-LICENSE.txt'):
                dest=runtime_dir/filename
                dest.parent.mkdir(exist_ok=True)
                shutil.copy2(BRAIN.parent/filename,dest)
            result=dict(name=title,app_id=app_id,entry=str(args.out/'runtime_app.py'),schema='omni.control.v1' if args.control else 'omni.eeg.v1',source='runtime')
        elif cmd == 'view':
            from runtime_home import open_settings,device_page
            status='checked' if args.status else open_settings(args.source,link_only=args.link)
            page=device_page(args.source)
            if not page:
                raise RuntimeError('未找到可用的设备选择页，请执行 brain runtime view --link')
            result=dict(settings=status,requested=args.source,auto_start=False,**page)
            result['link']='[打开 Runtime，选择设备]('+page['url']+')'
        elif cmd == 'gui':
            from runtime_gui import run
            return run(args)
        elif cmd in ('live','serve'):
            from runtime_direct import start_session
            if cmd == 'live' and use_encoder:
                omni_encoder.channels_for(args)
            return start_session(args.seconds, args.panel, port=getattr(args,'port',None),
                                 board=getattr(args,'board',None), preset=getattr(args,'device','omni-8ch'),
                                 encoder_factory=encoder)
        elif cmd == 'watch':
            return watch(args.seconds,credentials(path=args.client_file))
        elif cmd == 'grant':
            owner = credentials()
            client = request('grant',body=dict(name=args.name,scopes=args.scopes,seconds=args.seconds),settings=owner)
            path = ROOT/(client['client_id']+'.json')
            private_file(path,dict(client,port=owner['port'],ws_port=owner['ws_port']))
            result = dict(client_id=client['client_id'],client_file=str(path),expires_at=client['expires_at'])
        elif cmd == 'revoke':
            result = request('revoke',body=dict(client_id=args.client_id))
            if result['revoked']:
                (ROOT/(args.client_id+'.json')).unlink(missing_ok=True)
        elif cmd == 'remember':
            result = request(cmd,body=dict(window=args.window,label=sys.stdin.readline().strip(),embedding=args.embedding))
        elif cmd == 'recall':
            result = request(cmd,body=dict(embedding=args.embedding),settings=credentials(path=args.client_file))
        elif cmd == 'forget':
            result = request(cmd,body=dict(id=args.id))
        elif cmd == 'ensure':
            result = ensure_virtual(args)
        elif cmd == 'start':
            result = start(args)
        else:
            result = request(args.scene if cmd=='simulate' else cmd,settings=credentials(path=args.client_file))
        print(json.dumps(result,allow_nan=False,ensure_ascii=cmd!='view'))
    except KeyboardInterrupt:
        sys.exit(130)
    except (subprocess.CalledProcessError,ImportError,OSError,ValueError,RuntimeError,WebSocketException,http.client.HTTPException) as e:
        print(json.dumps(dict(abstain=True,decision='stop',reason='unavailable',detail=str(e)),ensure_ascii=False))
        sys.exit(2)
