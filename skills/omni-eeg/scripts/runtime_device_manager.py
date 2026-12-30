"""Open the Runtime-owned native manager only after authenticated discovery.

No HTTP server, device operations, hardware SDK, or Wave dependency here.
"""
import argparse
import json
import os
import plistlib
import queue
import threading
import time
import re
import subprocess
import sys
from pathlib import Path

import runtime_loader as loader

IDENTITY = 'runtime-ui-identity.json'
MAC_SCHEMA = 'omni.runtime-device-ui/1'
WINDOWS_SCHEMA = 'omni.runtime-device-ui/2'
SCHEMA = MAC_SCHEMA
BUNDLE_ID = 'cn.omni.runtime.devices'
MAC_ENTRY = 'Applications/OmniRuntime.app'
REQUEST_SCHEMA = 'omni.runtime.device-requirements/1'


class ManagerUnavailable(RuntimeError):
    pass


class SharedSourceUnavailable(RuntimeError):
    """The chosen source is not currently verifiable through shared metrics."""
    pass


SHARING_HINT = ('当前所选设备未出现在本机指标共享的活动来源中。请在 OmniRuntime 管理器核对设备仍已连接，'
                '由本人开启本机指标共享；不会替你开始采集或开启原始脑电共享。')


def require(condition):
    if not condition:
        raise ValueError('Runtime 设备管理入口身份或完整性异常，已停止。')


def read_identity(root, signed):
    # A missing entry in an otherwise verified inventory is capability absence,
    # never a reason to try an unchecked file already present in Applications.
    loader.check(root, signed)
    raw_manifest = loader._binding_bytes(root / 'runtime.json', 8388608)
    require(loader.sha(raw_manifest) == signed['manifest'])
    manifest = json.loads(raw_manifest)
    if IDENTITY not in manifest['files']:
        raise ManagerUnavailable('INCOMPATIBLE · 本机 Runtime 不含独立设备管理界面；需获取支持该能力的正式发行版本。')
    raw = loader._binding_bytes(root / IDENTITY, 4096)
    require(loader.sha(raw) == manifest['files'][IDENTITY])
    from runtime_probe import _unique
    record = json.loads(raw, object_pairs_hook=_unique)
    require(type(record) is dict and record.get('schema') in (MAC_SCHEMA, WINDOWS_SCHEMA))
    return record


def verify_mac(record):
    require(record.get('schema') == MAC_SCHEMA and set(record) == {'schema', 'bundle_id', 'entry', 'image_sha256', 'cdhash'}
            and record['bundle_id'] == BUNDLE_ID and record['entry'] == MAC_ENTRY
            and type(record['image_sha256']) is str and re.fullmatch('[0-9a-f]{64}', record['image_sha256'])
            and type(record['cdhash']) is str and re.fullmatch('[0-9a-f]{40}', record['cdhash']))
    home = Path.home().resolve()
    app = home / MAC_ENTRY
    for p in (app.parent, app, app / 'Contents', app / 'Contents/MacOS'):
        loader.safe(p)
        require(p.is_dir() and p.resolve() == p)
    plist = plistlib.loads(loader._binding_bytes(app / 'Contents/Info.plist', 65536))
    require(plist.get('CFBundleIdentifier') == BUNDLE_ID and plist.get('CFBundleExecutable') == 'OmniRuntime')
    executable = app / 'Contents/MacOS/OmniRuntime'
    require(loader.sha(loader._binding_bytes(executable, 134217728)) == record['image_sha256']
            and os.access(executable, os.X_OK))
    # Ad-hoc code signatures are not publisher identity: the verified installed engine
    # inventory above authenticates the exact image and cdhash. OS checks stay enabled.
    verify = subprocess.run(['/usr/bin/codesign', '--verify', '--strict', '--all-architectures', str(app)],
                            capture_output=True, timeout=30, check=False)
    require(verify.returncode == 0)
    detail = subprocess.run(['/usr/bin/codesign', '--display', '--verbose=4', str(app)],
                            capture_output=True, timeout=10, check=False)
    out = detail.stdout + detail.stderr
    require(detail.returncode == 0 and
            re.findall(rb'^CDHash=([0-9a-f]{40})$', out, re.M) == [record['cdhash'].encode()] and
            re.findall(rb'^Identifier=([^\r\n]+)$', out, re.M) == [BUNDLE_ID.encode()])
    return app


def verify_windows(root, record):
    require(set(record) == {'schema','platform','bundle_id','entry','image_sha256'} and
            record['schema']==WINDOWS_SCHEMA and record['platform']=='Windows' and
            record['bundle_id']==BUNDLE_ID and record['entry']=='device-manager/OmniRuntime.exe' and
            type(record['image_sha256']) is str and re.fullmatch('[a-f0-9]{64}',record['image_sha256']))
    base=root.parent
    require(base == loader.target()[0])
    exe=base/'device-manager'/'OmniRuntime.exe'
    for directory in (base,exe.parent):
        loader.safe(directory)
        require(directory.is_dir() and directory.resolve()==directory)
    require(exe.resolve()==exe and loader.sha(loader._binding_bytes(exe,134217728))==record['image_sha256'])
    # The official installer owns the local protected tree and exact image.
    # No custom thumbprint, app registration or anti-OS bypass.
    return exe


def verified_entry(root, signed):
    record = read_identity(root, signed)
    if sys.platform == 'darwin':
        return verify_mac(record)
    if sys.platform=='win32':return verify_windows(root,record)
    raise ManagerUnavailable('UNSUPPORTED · 当前平台尚无适用的 Runtime 原生设备管理入口。')


def read_requirements(path):
    """Reject missing or ambiguous confirmed input; this document has no commands."""
    path = Path(path)
    if path.suffix != '.omnirequirements':
        raise ValueError('请先确认第02步要求并保存为 .omnirequirements 文档。')
    from runtime_probe import _unique
    raw = loader._binding_bytes(path, 4096)
    req = json.loads(raw, object_pairs_hook=_unique)
    if (type(req) is not dict or set(req) != {'schema','sites','minHz'} or
            req['schema'] != REQUEST_SCHEMA or type(req['minHz']) is not int or
            not 0 < req['minHz'] <= 2**53-1 or type(req['sites']) is not list or not 1 <= len(req['sites']) <= 128):
        raise ValueError('需求未确认或格式不正确；不能以空需求判定设备就绪。')
    names = set()
    for row in req['sites']:
        if (type(row) is not dict or set(row) != {'site','required'} or
                type(row['required']) is not bool or type(row['site']) is not str or
                not re.fullmatch(r'[A-Z][A-Z0-9]{0,11}', row['site']) or
                re.fullmatch(r'CH[0-9]+', row['site']) or row['site'] in
                {'UNKNOWN','NONE','NA','NULL','REF','GND','REFERENCE','UNSPECIFIED'} or row['site'] in names):
            raise ValueError('电极位置须是互不重复的规范位置，而非硬件通道号。')
        names.add(row['site'])
    return req, loader.sha(raw)


def open_manager(root, signed, request_path):
    request_path = Path(request_path).absolute()
    req, digest = read_requirements(request_path)
    app = verified_entry(root, signed)
    require(loader.discover(root.parent) == signed)
    require(read_requirements(request_path) == (req, digest))
    if sys.platform=='win32':
        # Normal OS launch, no elevation or signature bypass. Do not wait for manager lifetime.
        subprocess.Popen([str(app),str(request_path)],cwd=app.parent,stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,close_fds=True)
    else:
        result=subprocess.run(['/usr/bin/open','-a',str(app),str(request_path)],capture_output=True,timeout=30,check=False)
        if result.returncode:raise RuntimeError('系统未能打开 Runtime，请检查系统提示，不要绕过保护。')
    return {'launch_requested': True, 'connected': None, 'runtime_version': signed['version'], 'requirements_sha256': digest,
            'note': '已请求打开 OmniRuntime 设备管理器；请本人确认窗口、选择设备并开始采集。尚未验证窗口或连接。'}


def current(confirmed=False):
    root, _ = loader.ensure()
    signed = loader.discover(root.parent)
    require(signed and root.name == signed['version'])
    try:
        verified_entry(root, signed)
    except ManagerUnavailable:
        if not confirmed:
            raise
        if sys.platform not in ('darwin','win32'):raise
        # Capability upgrade, not a forced reinstall. Existing verified service
        # must be idle under the same install guard; never terminate another owner.
        loader.acquire(incompatible=signed)
        root, _ = loader.ensure()
        signed = loader.discover(root.parent)
        require(signed and root.name == signed['version'])
        verified_entry(root, signed)
    return root, signed


STATE_SCHEMA = 'omni.runtime-device-manager-state/1'


def check_process_alive(pid):
    # The receipt is an observational hint only. In particular, os.kill(pid, 0)
    # is a POSIX liveness probe, NOT a safe Windows process query.
    if os.name != 'nt':
        os.kill(pid,0)
        return
    import ctypes as c
    from ctypes import wintypes as w
    require(1<pid<=0xffffffff)
    k=c.WinDLL('kernel32.dll',use_last_error=True,winmode=0x800)
    k.OpenProcess.argtypes=(w.DWORD,w.BOOL,w.DWORD);k.OpenProcess.restype=w.HANDLE
    k.WaitForSingleObject.argtypes=(w.HANDLE,w.DWORD);k.WaitForSingleObject.restype=w.DWORD
    k.CloseHandle.argtypes=(w.HANDLE,);k.CloseHandle.restype=w.BOOL
    handle=k.OpenProcess(0x00100000,False,pid)  # SYNCHRONIZE only; no termination rights
    require(bool(handle))
    try:require(k.WaitForSingleObject(handle,0)==258)  # WAIT_TIMEOUT means still running
    finally:k.CloseHandle(handle)


def state_receipt(root, req):
    """Only a fresh selection hint, not a grant or readiness proof."""
    from runtime_probe import _unique
    raw = loader._binding_bytes(root.parent / 'device-manager-state.json', 16384)
    value = json.loads(raw, object_pairs_hook=_unique)
    now = time.time()
    require(type(value) is dict and value.get('schema') == STATE_SCHEMA and
            set(value) == {'schema','pid','updatedAt','requirement','selected'} and
            type(value['pid']) is int and value['pid'] > 1 and
            type(value['updatedAt']) in (int,float) and 0 <= now-value['updatedAt'] <= 5 and
            value['requirement'] == req)
    check_process_alive(value['pid'])  # liveness only; receipt does not authorize a connection
    selected = value['selected']
    require(selected is None or (type(selected) is dict and set(selected)=={'id','source','epoch'} and
            type(selected['id']) is str and 0<len(selected['id'])<=256 and selected['id'].isprintable() and
            type(selected['source']) is str and bool(re.fullmatch('[A-Za-z][A-Za-z0-9_.-]{0,63}',selected['source'])) and
            (type(selected['epoch']) is int or type(selected['epoch']) is str and 0<len(selected['epoch'])<=128)))
    return value


def status_match(req, selected, actual):
    """Independently compare actual reported input; connected is not compatible."""
    require(type(actual) is dict and actual.get('device_id') == selected['id'] and
            actual.get('provenance') == selected['source'] and actual.get('epoch') == selected['epoch'])
    connected = actual.get('connected') is True
    source = selected['source']
    hz = actual.get('hz')
    require(type(hz) is int and hz >= 0 and type(actual.get('channels')) is list)
    rows = actual['channels']
    by_site = {}
    seen_channels = set()
    unmapped_channels = []
    channel_map = []
    mapped = actual.get('mapping_confirmed') is True
    for row in rows:
        require(type(row) is dict and type(row.get('name')) is str and
                (row.get('site') is None or type(row.get('site')) is str))
        if row['name'] in seen_channels: mapped = False
        seen_channels.add(row['name'])
        site = (row.get('site') or '').upper()
        if (not re.fullmatch(r'[A-Z][A-Z0-9]{0,11}',site) or re.fullmatch(r'CH[0-9]+',site) or
                site in {'UNKNOWN','NONE','NA','NULL','REF','GND','REFERENCE','UNSPECIFIED'}):
            unmapped_channels.append(row['name']); continue
        if site in by_site: mapped = False
        channel_map.append([row['name'],site])
        by_site[site] = row.get('valid') is True and row.get('quality') in ('良好','一般')
    required = [r['site'] for r in req['sites'] if r['required']]
    optional = [r['site'] for r in req['sites'] if not r['required']]
    missing = [s for s in required if s not in by_site]
    invalid = [s for s in required if s in by_site and not by_site[s]]
    rate_ok = hz >= req['minHz']
    compatible = mapped and not missing and rate_ok
    ready = connected and compatible and not invalid and actual.get('connection_ready') is True
    return {'connected':connected, 'source':source, 'device_id':selected['id'], 'epoch':selected['epoch'],
            'mapping_confirmed':mapped, 'hz':hz, 'minHz':req['minHz'], 'sample_rate_ok':rate_ok,
            'required_sites':required, 'optional_sites':optional, 'actual_sites':list(by_site), 'channel_map':channel_map,
            'missing_required':missing, 'missing_optional':[s for s in optional if s not in by_site],
            'invalid_required':invalid, 'unmapped_channels':unmapped_channels, 'compatible':compatible, 'ready':ready,
            'connection_ready':actual.get('connection_ready') is True,
            'quality_ready':actual.get('quality_ready') if type(actual.get('quality_ready')) is bool else None,
            'metrics_shared_verified':True, 'raw_sharing_verified':False,
            'unit':actual.get('unit') if isinstance(actual.get('unit'),str) and actual['unit'] else None,
            'reference':actual.get('reference') if isinstance(actual.get('reference'),str) and actual['reference'] else None}


def shared_match(choices, selected):
    """Only Runtime-managed sharing, never legacy synthetic list exceptions."""
    require(type(choices) is list)
    matches=[r for r in choices if type(r) is dict and r.get('id')==selected['id'] and
             r.get('provenance')==selected['source'] and r.get('connected') is True and
             r.get('epoch')==selected['epoch']]
    if not matches:raise SharedSourceUnavailable(SHARING_HINT)
    require(len(matches)==1)
    share=matches[0].get('share')
    require(type(share) is dict and {'metrics','raw'}.issubset(share) and
            share['metrics'] is True and type(share['raw']) is bool)
    return share


def reader_status(root, selected):
    """Bind only an existing confirmed source with the Runtime reader role."""
    from runtime_probe import relay_identity, link_args, link_env, request, response, health, capabilities, ApiError
    exe = loader.verify_host()
    link, expected = relay_identity(root)
    args = link_args(exe, root)
    require(Path(args[-3]) == link and args[-1] == 'skill')
    args[-1] = 'reader'
    with subprocess.Popen(args, cwd=root, env=link_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, close_fds=True,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as child:
        messages = queue.Queue(maxsize=2)
        def read():
            try:
                for row in iter(lambda:child.stdout.readline(65537), b''):
                    messages.put_nowait(row)
                    if len(row)>65536: break
            finally:
                try: messages.put_nowait(b'')
                except queue.Full: pass
        threading.Thread(target=read,daemon=True).start()
        serial=0
        def call(op,key=''):
            nonlocal serial
            serial += 1
            child.stdin.write(request(serial,op,key)); child.stdin.flush()
            return response(messages.get(timeout=10), serial)
        bound=False; sharing_phase=False
        try:
            call('hello')
            identity=health(call('health'),child.pid,expected=expected)
            caps=capabilities(call('capabilities'),'shared.list','connect','status','disconnect')
            policy=caps.get('source_sharing')
            if not isinstance(policy,dict) or policy.get('policy')!='manager-owner-epoch/2':
                raise ManagerUnavailable('INCOMPATIBLE · Runtime 未提供当前独立指标/原始共享契约，请核对发行版本。')
            require(policy.get('metrics_default') is False and policy.get('raw_default') is False and
                    policy.get('source_selection')=='user' and policy.get('attach_only') is True and
                    policy.get('consumer_extends_capture') is False)
            sharing_phase=True
            initial=shared_match(call('shared.list'),selected)
            call('connect',selected['id']); bound=True
            first=call('status')
            final=shared_match(call('shared.list'),selected)
            second=call('status')  # verifies same reader binding after sharing snapshot; off/on cannot reuse a revoked reader

            health(call('health'),child.pid,identity)
            return first,second,initial,final
        except ApiError as exc:
            if sharing_phase and exc.code in ('REVOKED','DISCONNECTED','NOT_AUTHORIZED'):
                raise SharedSourceUnavailable(SHARING_HINT) from exc
            raise
        except queue.Empty as exc:
            raise RuntimeError('Runtime 只读状态查询超时；本次设备未验证。') from exc
        finally:
            try:
                if bound: require(call('disconnect') is True)  # reader binding only, not collection owner
            finally:
                try: child.stdin.close()
                except OSError: pass
                try: child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill(); child.wait()
                    raise RuntimeError('只读连接未正常释放，不能确认本次状态。')
                require(child.returncode==0)


def manager_status(root, signed, request_path):
    req,digest=read_requirements(request_path)
    verified_entry(root,signed)
    result={'ready':False, 'connected':False, 'compatible':False, 'metrics_shared_verified':False,
            'raw_sharing_verified':False,'requirements_sha256':digest}
    try:before=state_receipt(root,req)
    except FileNotFoundError:return dict(result,connected=None,compatible=None,reason='尚未收到 Runtime 管理器的当前选择；请打开管理器，选择设备并共享本机指标后重试。')
    selected=before['selected']
    if selected is None:
        return dict(result,connected=None,compatible=None,reason='尚未选择本次应用的来源，请在 Runtime 管理器明确选择；其他活动连接可能仍在采集。')
    try:
        first,second,initial_share,final_share=reader_status(root,selected)
    except SharedSourceUnavailable:
        return dict(result, connected=None, compatible=None, metrics_shared_verified=False,
                    raw_sharing_verified=False, reason=SHARING_HINT)
    one,two=status_match(req,selected,first),status_match(req,selected,second)
    after=state_receipt(root,req)
    require(before['pid']==after['pid'] and before['selected']==after['selected'] and
            read_requirements(request_path)==(req,digest) and loader.discover(root.parent)==signed)
    # No continuity claim: two snapshots only establish stable identity and
    # matching status. If a required field changed or poor quality was seen, fail closed.
    # Global quality may change for unrelated channels without changing this task.
    # Only task-required quality and source/input binding determine readiness.
    require({k:v for k,v in one.items() if k!='quality_ready'}==
            {k:v for k,v in two.items() if k!='quality_ready'})
    require(initial_share['metrics'] is True and final_share['metrics'] is True)
    # The global raw switch is informational, not a lease or proof of raw access.
    return dict(two, requirements_sha256=digest, raw_share_enabled=final_share['raw'],
                reason='' if two['ready'] else '当前连接、点位、采样率或信号质量不满足本次要求。')


def main(argv):
    parser = argparse.ArgumentParser(prog='brain runtime manager', allow_abbrev=False)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--open', action='store_true')
    action.add_argument('--status', action='store_true')
    parser.add_argument('--requirements', type=Path, required=True)
    parser.add_argument('--confirm', action='store_true', help='仅本人确认升级设备组件时使用')
    args = parser.parse_args(argv)
    try:
        read_requirements(args.requirements)  # reject incomplete input before install or launch
        if args.confirm and not args.open:
            parser.error('--confirm 仅用于本人确认的打开/升级动作')
        root, signed = current(args.confirm)
        report = open_manager(root, signed, args.requirements) if args.open else manager_status(root,signed,args.requirements)
        print(json.dumps(report, ensure_ascii=False))
    except (ManagerUnavailable, ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(2, str(exc) + '\n')
