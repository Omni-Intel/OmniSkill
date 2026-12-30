"""Creation and streaming distribution of local Web projects. No author code runs here."""
import base64
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile
import zlib

import app_v3 as codec

HERE = Path(__file__).with_name('v3')
ARRAY = 'FP1 FP2 C3 C4 P3 P4 O1 O2 F3 F4 FZ CZ PZ T7 T8 OZ'.split()


def arguments(cmd):
    cmd.add_argument('--format', choices=('v3',), default='v3', help='普通 Wave 作品格式')
    cmd.add_argument('--sites', help='普通跨设备作品：有序标准电极位置，不是硬件CH编号')
    cmd.add_argument('--min-hz', type=int, help='最低采样率，正整数')
    cmd.add_argument('--license', help='作品许可，默认 MIT，请先确认权属')
    cmd.add_argument('--version',help='v3 作品版本，默认 1.0.0')
    cmd.add_argument('--description',help='普通 Wave 详情中的操作与玩法说明')
    cmd.add_argument('--cover',help='已有工程内封面相对路径')
    cmd.add_argument('--models',type=Path,help='已有工程的模型清单 JSON 数组，各资源路径相对工程根目录')
    cmd.add_argument('--player-inputs',type=Path,help='多人网页工程的角色输入 JSON 数组，首项为主输入')
    cmd.add_argument('--example', choices=('reef', 'weather'), help='可选的 v3 演示，省略时生成可重写的互动工程')
    cmd.add_argument('--entry', help='为已有网页工程新建 v3 清单，填写相对入口路径')
    cmd.add_argument('--channels', help='显式设备专用工程，不能跨硬件自动等价映射；宿主兼容性需核验')
    cmd.add_argument('--batch-ms', type=int, help='v3 每批毫秒数，默认 100')
    cmd.add_argument('--reference', help='v3 设备参考，默认 device')
    cmd.add_argument('--no-input', action='store_true', help='v3 不申请脑电权限')


def _texture(path, sea):
    # Original full-resolution dithered gradient texture for the water/sky, no external media.
    w,h = 720,420
    palette = ((6,34,62),(11,94,114),(22,51,77)) if sea else ((29,22,61),(97,64,122),(240,152,106))
    def block(name,data):
        return struct.pack('>I',len(data))+name+data+struct.pack('>I',zlib.crc32(name+data))
    raw = bytearray()
    seed = 97
    for y in range(h):
        a = y * 2 // h
        ratio = (y * 2 % h) / h
        tone = [round(x+(z-x)*ratio) for x,z in zip(palette[a],palette[a+1])]
        raw.append(0)
        for x in range(w):
            seed = (seed*1664525+1013904223) & 0xffffffff
            noise = (seed >> 28)-7
            raw.extend((max(0,tone[0]+noise),tone[1]+noise,tone[2]+noise))
    head = struct.pack('>IIBBBBB',w,h,8,2,0,0,0)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+block(b'IHDR',head)+block(b'IDAT',zlib.compress(raw,6))+block(b'IEND',b''))


def create(a):
    codec.require(a.sites is None or a.channels is None, 'v3 用 --models 引用作者模型清单，点位或通道名二选一')
    codec.require(a.entry or not (a.cover or a.models or a.player_inputs),'自备封面、模型或多人输入请使用已有工程的 --entry')
    codec.require(not a.kind or not (a.entry or a.example or a.no_input),'已有入口、示例或无输入工程由作者代码决定玩法，请省略 --kind')
    codec.require(not a.player_inputs or not a.no_input,'多人输入与无输入声明冲突')
    def array(path):
        with codec._open(path) as f: data=f.read((4<<20)+1)
        codec.require(len(data)<=4<<20,'声明超出清单预算')
        values=json.loads(data.decode('utf8'),object_pairs_hook=codec._unique)
        codec.require(type(values) is list,'需要 JSON 数组')
        return values
    codec.require(not a.example or not any((a.entry,a.no_input,a.channels,a.sites,a.reference,a.min_hz is not None,a.batch_ms is not None)),
                  '演示使用配套输入。自定义请省略 --example，或创建后修改清单与代码')
    codec.require(not a.no_input or all(x is None for x in (a.sites,a.channels,a.min_hz,a.batch_ms,a.reference)),
                  '无输入工程不声明通道条件')
    codec.require(a.example or a.no_input or a.player_inputs or a.sites is not None or a.channels is not None,
                  '请根据作品真实需求显式声明 --sites 标准电极位置；无脑电输入用 --no-input，设备专用才用 --channels。不要猜测或默认 O1/O2。')
    weather = a.example == 'weather'
    names = ([s.strip() for s in (a.sites if a.sites is not None else a.channels).split(',')]
             if a.sites is not None or a.channels is not None else ARRAY if weather else ['O1','O2'] if a.example=='reef' else [])
    if a.sites is not None:
        names=[s.upper() for s in names]
        codec.require(not any(re.fullmatch(r'CH[0-9]+',s) for s in names),'--sites 是标准电极位置，CH 编号属于设备专用通道；请核对真实位置')
    spec = dict(kind='channels' if a.channels is not None else 'sites', names=names,
                minHz=a.min_hz if a.min_hz is not None else 1250 if weather else 250,
                batchMs=a.batch_ms if a.batch_ms is not None else 100, unit='uV',
                reference=a.reference if a.reference is not None else 'device', quality='valid')
    if a.channels is not None:
        codec.require(a.entry,'设备专用 --channels 必须是已有明确设备依赖的工程；普通 Wave 跨设备作品请使用 --sites。')
        print('设备专用输入不能跨硬件自动映射为同一位置；须明确选择设备、核验映射和宿主能力，打包成功不代表能试玩。')
    roles=array(a.player_inputs) if a.player_inputs else None
    if roles is not None:
        codec.require(2<=len(roles)<=8 and type(roles[0]) is dict and 'input' in roles[0],'需要 2–8 个独立角色')
        codec.require(all(v is None for v in (a.sites,a.channels,a.min_hz,a.batch_ms,a.reference)),'主输入取第一角色，不重复指定')
        for role in roles:
            if isinstance(role,dict) and isinstance(role.get('input'),dict):
                i=role['input']
                if i.get('kind')=='sites':codec.require(not any(isinstance(n,str) and re.fullmatch(r'CH[0-9]+',n,re.I) for n in i.get('names',[])),'角色点位不能是硬件 CH 编号')
                if i.get('kind')=='channels':print('设备专用角色须明确选择设备并核验实际映射及宿主能力，不保证跨设备兼容。')
        spec=roles[0]['input']
    doc = dict(schema='omni.app.v3', id=a.id, name=a.name, author=a.author, version=a.version or '1.0.0',
               license=a.license or 'MIT', entry=a.entry or 'main.html', host='web.sandbox.v1',
               permissions=[] if a.no_input else ['channels.local'],input=None if a.no_input else spec,models=[])
    if a.cover:doc['cover']=a.cover
    if a.models:doc['models']=array(a.models)
    if not a.entry:doc['cover']='assets/texture.png'
    if a.example or not (a.entry or a.no_input):
        doc['models']=[dict(path='model/weights.js',format='text/javascript',license=doc['license'],loader='model/predict.js')]
    schema=dict(codec.SCHEMA, required=[n for n in codec.SCHEMA['required'] if n!='files'])
    codec._validate(doc,schema)
    codec._safe(doc['entry'])
    if spec and spec['kind']=='sites':
        codec.require(all(re.fullmatch('[A-Z][A-Z0-9]*',s) for s in spec['names']),'点位须为大写编号')
    how=('点击水面或按上下键调整潜艇深度，信号频带比改变拾光范围。收集八枚光珠。' if a.example=='reef' else
         '点击天空移动光源，切换色调，观察各路信号与山脊纹理的变化。' if weather else
         '请按作品内说明操作。' if a.entry else
         '点击画面切换光色。无需连接设备。' if a.no_input else
         '信号振幅控制光环大小。光环亮起时点击画面收集光点，集齐六枚后可重新开始。' if a.kind=='trigger' else
         '信号振幅控制光环大小。点击画面移动光源。')
    details=dict(schema='omni.app.details.v1',description=a.description if a.description is not None else how,
                 players=len(roles) if roles else 1)
    if roles is not None:details['playerInputs']=roles
    codec.details(details,doc['input'])
    root=a.path
    if a.entry is not None:
        codec.require(not root.is_symlink() and root.is_dir() and a.entry==doc['entry'] and
                      a.entry.lower().endswith(('.html','.htm')) and (root/a.entry).is_file()
                      and (root/a.entry).resolve().is_relative_to(root.resolve()),'请指定已有工程内的 HTML 入口')
        for asset in ([a.cover] if a.cover else [])+[m[k] for m in doc['models'] for k in ('path','loader')]:
            codec._safe(asset)
            codec.require((root/asset).resolve().is_relative_to(root.resolve()),'资源必须位于工程目录内')
            codec._plain(root/asset)
    else:
        root.mkdir(parents=True)
    codec.require(not os.path.lexists(root/'manifest.json'),'已有作品清单，不覆盖')
    card=root/'wave-details.json'
    if card.exists() or card.is_symlink():
        codec.require(not a.description and not roles,'已有详情文件，请直接修改原文件')
        codec.require(codec._plain(card).st_size<=16384,'详情文件超出 16 KiB')
        with codec._open(card) as f:codec.details(codec._parse(f.read(16384)),doc['input'])
    else:
        with card.open('x',encoding='utf8') as f:json.dump(details,f,ensure_ascii=False,indent=2)
    with (root/'manifest.json').open('x',encoding='utf8') as f:
        json.dump(doc,f,ensure_ascii=False,indent=2)
        f.write('\n')
    if not a.entry:
        (root/'assets').mkdir()
        _texture(root/'assets/texture.png',not weather)
        title=html.escape(a.name)
        if a.no_input:
            page='<!doctype html><meta charset="utf-8"><title>'+title+'</title><link rel="stylesheet" href="style.css"><button>'+title+' · 点击切换光色</button><script src="main.js"></script>'
            (root/'main.js').write_text("document.querySelector('button').onclick=()=>document.body.classList.toggle('warm');",encoding='utf8')
            (root/'style.css').write_text("body{height:100vh;display:grid;place-items:center;margin:0;background:#124 url(assets/texture.png) center/cover}.warm{filter:hue-rotate(130deg)}button{font:22px system-ui;padding:1em;border:0;background:#d8f9ec;border-radius:30px}")
        else:
            (root/'model').mkdir()
            page=(HERE/'main.html').read_text(encoding='utf8').replace('光的练习',title)
            for name in ('style.css','stream.js'):shutil.copyfile(HERE/name,root/name)
            source=a.example or 'starter'
            shutil.copyfile(HERE/(source+'-app.js'),root/'app.js')
            shutil.copyfile(HERE/(source+'-predict.js'),root/'model/predict.js')
            if a.example:shutil.copyfile(HERE/(source+'-weights.js'),root/'model/weights.js')
            else:
                params=dict(spec,scale=10,threshold=0.48,mode=a.kind or 'continuous')
                (root/'model/weights.js').write_text('const weights = '+json.dumps(params)+';\n',encoding='utf8')
        (root/doc['entry']).write_text(page,encoding='utf8')
    print(root,'v3',doc['entry'],'请核对工程中的所有文件和许可，打包会包含整个目录树。')


def is_v3(path):
    if path.is_symlink():
        raise ValueError('拒绝链接工程或作品包')
    try:
        if path.is_dir():
            file = path / codec.ROOT
            codec._plain(file)
            with codec._open(file) as f:
                raw=f.read(codec.DEFAULTS['max_manifest_bytes']+1)
        else:
            with codec._open(path) as f:
                header=f.read(30)
                if len(header)!=30 or header[:4]!=b'PK\x03\x04' or f.read(13)!=b'manifest.json':
                    return False
                size,=struct.unpack_from('<I',header,18)
                if size>codec.DEFAULTS['max_manifest_bytes']:
                    return False
                raw=f.read(size)
        doc=json.loads(raw)
        return isinstance(doc,dict) and doc.get('schema')=='omni.app.v3'
    except (ValueError,RecursionError):
        return False


def show(doc, path):
    print('v3',doc['entry'],doc['license'],len(doc['files']),'files',path.stat().st_size,'bytes')
    print(doc['id'],doc['version'],codec.sha256(path))


def command(a, library):
    p=a.path
    if a.action=='pack':
        codec.require(p.is_dir() and a.out.suffix=='.omniapp','请指定工程和新的 .omniapp 输出路径')
        show(codec.build(p,a.out),a.out)
    elif a.action=='check' and p.is_dir():
        with tempfile.TemporaryDirectory(dir=p.resolve().parent) as tmp:
            path=Path(tmp)/'project.omniapp'
            show(codec.build(p,path),path)
    elif a.action=='check':
        show(codec.verify(p),p)
    else:
        codec.require(not p.is_dir(),'请先打包后再保存')
        doc=codec.verify(p)
        target=library.parent/'apps-v3'
        target.mkdir(parents=True,exist_ok=True)
        codec.require(not target.is_symlink())
        digest=codec.sha256(p)
        out=target/(doc['id']+'-'+doc['version']+'-'+digest+'.omniapp')
        if not out.exists():
            with tempfile.TemporaryDirectory(dir=target) as tmp:
                staged=Path(tmp)/'package'
                with codec._open(p) as source, staged.open('xb') as dest:
                    shutil.copyfileobj(source,dest,codec.BLOCK)
                codec.require(codec.verify(staged)==doc and codec.sha256(staged)==digest)
                os.link(staged,out)
        codec.require(codec.sha256(out)==digest)
        print('已保存在本机，未上传',out)


def upload(request,sid,csrf,path,info):
    """A repeated start resumes this account's server-confirmed offset."""
    # Recheck a private copy after pairing. A change in the source package must
    # not replace any chunk of the package whose digest was confirmed.
    with tempfile.TemporaryDirectory() as tmp:
        staged=Path(tmp)/'package'
        with codec._open(path) as source, staged.open('xb') as dest:
            remaining=codec.DEFAULTS['max_bytes']
            while data:=source.read(codec.BLOCK):
                remaining-=len(data)
                codec.require(remaining>=0,'作品大小已改变，请重新核对')
                dest.write(data)
        codec.require(dict(codec.verify(staged),digest=codec.sha256(staged))==info,'作品已变更，请重新确认')
        try:
            _send(request,sid,csrf,staged,info)
        except (KeyError,TypeError,AttributeError) as exc:
            raise ValueError('无法确认服务器上传回执，请核对记录后使用原包重试') from exc


def _send(request,sid,csrf,path,info):
    size=path.stat().st_size
    result=request(sid,'uploadV3Start',csrf,app=info['id'],version=info['version'],
                   digest=info['digest'],bytes=size,confirm=True,confirmPublic=True,audience='beta')['data']
    token=result['upload']
    codec.require(type(token) is str and re.fullmatch('[0-9a-f]{32}',token),'无效上传回执')
    print('上传编号',token,'中断后可用 platform pilot status --v3-upload 查询',flush=True)
    def offset(data):
        n=data.get('offset')
        codec.require(data.get('upload')==token and type(n) is int and 0<=n<=size,'上传偏移异常')
        return n
    status=request(sid,'uploadV3Status',csrf,upload=token)['data']
    n=offset(status)
    chunk_size=status['chunkBytes']
    codec.require(type(chunk_size) is int and 0<chunk_size<=98304,'分段上限异常')
    with codec._open(path) as f:
        f.seek(n)
        while n<size:
            piece=f.read(min(size-n,chunk_size))
            codec.require(piece,'作品已改变，请重新核对')
            packet=request(sid,'uploadV3Append',csrf,upload=token,offset=n,
                           chunk=base64.b64encode(piece).decode(),sha256=hashlib.sha256(piece).hexdigest())
            n+=len(piece)
            codec.require(offset(packet['data'])==n,'服务器未确认数据段，请用原包重试')
    row=request(sid,'uploadV3Finish',csrf,upload=token)['data']
    codec.require((row.get('app'),row.get('version'),row.get('digest')) ==
                  (info['id'],info['version'],info['digest']),'回执与原包不一致')
    codec.require(row.get('build')==token and row.get('state') in ('manual','approved','rejected','listed','delisted')
                  and row.get('channels')==(['beta'] if row.get('state')=='listed' else []),'回执状态不符')
    print(json.dumps({k:row.get(k) for k in ('app','version','digest','build','state','channels')},ensure_ascii=False))
    if row['state']=='manual': print('等待人工复核，尚未上架。')
