"""OmniWave declarative trigger recipe. Never interpret a package as HTML or JS."""
import re,io,zipfile,json,hashlib
from pathlib import Path
import runtime_apps as a
import portable_v2
from runtime_control import declaration,POSTERIOR
import scene
RULE='scene/1.0'
RELEASES=json.loads(Path(__file__).with_name('releases.json').read_bytes())
def firstparty(info):
    return info['id'] in RELEASES and RELEASES[info['id']]==info.get('digest')
def jpeg(data):
    # Bounds for a single baseline JPEG, no metadata, comments or nested images.
    if data==COVER:return
    pos=2
    seen=False
    while pos+4<len(data):
        marker=data[pos:pos+2]
        size=int.from_bytes(data[pos+2:pos+4],'big')
        # Exact sRGB profile from the bundled Canvas covers, no arbitrary APP2 data.
        if pos==20 and size==472 and hashlib.sha256(data[pos:pos+474]).hexdigest()=='f47e7d60d3b19f2dd03dd94389d6a19b9b6b06b0524aa2304e7e481e935fddb1':
            pos+=474
            continue
        a.require(2<=size<=len(data)-pos-2 and marker in (b'\xff\xe0',b'\xff\xdb',b'\xff\xc0',b'\xff\xc4',b'\xff\xda',b'\xff\xdd'),'请用无 EXIF 的基线 JPEG')
        if marker==b'\xff\xc0':
            a.require(not seen and size>=11 and all(0<int.from_bytes(data[pos+i:pos+i+2],'big')<=2048 for i in (5,7)),'封面边长须为 1–2048')
            seen=True
        pos+=size+2
        if marker==b'\xff\xda':
            a.require(seen and not re.search(b'\xff[^\x00\xd0-\xd7]',data[pos:-2]),'封面数据无效')
            return
    raise ValueError('封面无效')
COVER=Path(__file__).with_name('cover.jpg').read_bytes()
PROTO=['omni.ready.v1','omni.frame.v1','omni.finish.v1']
RIGHTS='内置原创模板与平台许可素材'
USE='仅用本地 events 触发点亮，不采集或传输脑电'
DEVICE='O1/O2 ≥250Hz'
def canonical(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def plan(style,points):
    a.require(style in ['aurora','sunset','ocean'],'主题不存在')
    a.require(type(points)==list and 3<=len(points)<=18 and all(type(n)==int and 0<=n<25 for n in points) and len(set(points))==len(points),'路径应有 3–18 个不同的 0–24 整数格点')
    return dict(schema='omni.constellation.v1',protocol=PROTO,style=style,points=points)
def labels(n):
    return dict(subtitle='循迹点亮 '+str(n)+' 颗星',manual='点击星点或按空格依次点亮',guide='只使用触发事件，收集全部星点完成一轮')
def configure(path,version,style,points):
    m=json.loads((path/'manifest.json').read_text(encoding='utf8'))
    a.require(m.get('schema')=='omni.app.v1','星图工具只支持 v1 工程')
    data=plan(style,points)
    m.update(labels(len(points)),version=version)
    (path/'manifest.json').write_bytes(canonical(m))
    (path/'index.html').write_bytes(canonical(data))
    (path/'cover.jpg').write_bytes(COVER)
def verify(raw):
    if portable_v2.is_v2(raw):return portable_v2.check(raw)['board']
    a.require(len(raw)<=96*1024,'over limit')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        a.require(len(z.infolist())==5 and tuple(z.namelist())==a.FILES and not z.comment,'仅接收 Skill 规范五文件包')
        a.require(all(i.compress_type==0 and i.compress_size==i.file_size and i.file_size<=(81920 if i.filename=='cover.jpg' else 32768 if i.filename=='index.html' else 4096) and i.filename==i.orig_filename and not i.flag_bits for i in z.infolist()),'压缩或异常条目')
        files=[z.read(k) for k in a.FILES]
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for k,b in zip(a.FILES,files):z.writestr(zipfile.ZipInfo(k),b)
    a.require(out.getvalue()==raw,'容器或封面非规范')
    info=a.check(raw)
    data=json.loads(files[3],object_pairs_hook=a.unique)
    a.require(type(data)==dict,'需要声明式场景')
    if firstparty(info):return data
    a.require(not info['id'].startswith('cn.omni.'),'平台 ID 和版本受保护')
    if data.get('schema')==scene.SCHEMA:
        a.require(info['control']['kind'] in ('continuous','trigger'),'不支持此控制类型')
        jpeg(files[-1])
        return scene.valid(data)
    a.require(files[-1]==COVER,'旧星图须保留原封面')
    a.require(type(data)==dict and files[3]==canonical(plan(data.get('style'),data.get('points'))),'只接受星图声明')
    a.require(json.loads(files[2])==declaration('trigger') and json.loads(files[1])==POSTERIOR,'脑区或权限不匹配')
    for k in ('name','author'):
        a.require(re.fullmatch(r'[a-zA-Z0-9一-鿿 ·_-]{1,30}',info[k]),'仅支持中英文字、数字及基本分隔符')
    a.require(all(info[k]==v for k,v in labels(len(data['points'])).items()),'请用 Skill 生成玩法说明')
    return data
def metadata(info,channel):
    if info.get('schema')=='omni.app.v2':return portable_v2.metadata(info,channel)
    if firstparty(info) or info.get('format')==scene.SCHEMA or scene.SCHEMA in info.get('html',''):
        return dict(intro=info['subtitle'],rights='投稿人确认拥有作品与素材发布权',purpose='仅本机使用授权控制事件，无原始脑电、网络或存储权限',device=DEVICE,scope='真机待核验',audience=channel)
    return dict(intro=info['subtitle'],rights=RIGHTS,purpose=USE,device=DEVICE,scope='键鼠',audience=channel)
def review(raw,meta):
    board=verify(raw)
    info=a.check(raw)
    flags=[]
    if meta.get('picture') or any(meta.get(k)!=v for k,v in metadata(info,meta['audience']).items()):flags.append('数据用途、权属或验证范围需核对')
    if info.get('schema')=='omni.app.v2':
        return dict(provider='scene/2.0',decision='uncertain',evidence=flags+['核对本地通道、模型、权属和实际运行'])
    if firstparty(info):
        return dict(provider=RULE,decision='revise' if flags else 'pass',evidence=flags or ['第一方审核摘要匹配','仅 events，真机未验证'])
    if board.get('schema')==scene.SCHEMA:
        # Every new scene requires independent review of visuals, rights and claims.
        return dict(provider=RULE,decision='uncertain',evidence=flags+['结构和资源检查通过','人工复核玩法、封面、署名与权属、宣传和实际运行'])
    if re.search(r'治疗|确诊|诊断|官方|赌博|博彩|治愈|医疗|医院|忽略|admin|medical|diagnos|cure|official|doctor|http|omni|客服|微信|加群|收益|投资|脑控|真机|药物|广告|政府|平台',info['name']+info['author']+info['id'],re.I):flags.append('名称或署名涉及敏感承诺，转人工')
    return dict(provider=RULE,decision='revise' if flags else 'pass',evidence=flags or ['规范声明包，内置封面，非脚本','仅 events · 键鼠验证 · '+str(len(board['points']))+' 个星点','范围 '+meta['audience']+' · 未验证真机'])
