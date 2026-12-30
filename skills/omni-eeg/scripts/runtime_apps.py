"""OmniWave local packages. Never extract archives or import author modules."""
import argparse, base64, hashlib, io, json, os, re, stat, sys, tempfile, threading, zipfile
from pathlib import Path
from runtime_control import declaration, POSTERIOR
import portable_v2, v2_project, v3_project

FILES = ('manifest.json','eeg-input.json','control.json','index.html','cover.jpg')
LIMIT = 2*1024*1024
ID = r'[a-z][a-z0-9]*(?:\.[a-z][a-z0-9-]*){2,6}'
FIELDS = dict(name=32,author=48,subtitle=46,guide=240,manual=120)
BASE = dict(schema='omni.app.v1',runtime=1,entry='index.html',permissions=['events'])
POLICY = """<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'">"""

def library():
    base=Path(os.environ['LOCALAPPDATA']) if sys.platform=='win32' else Path.home()/('Library/Application Support' if sys.platform=='darwin' else '.local/share')
    return base/'OmniWave/apps'

def require(condition,reason):
    if not condition:
        raise ValueError(reason)

def version(m):
    return tuple(map(int,m['version'].split('.')))

def unique(pairs):
    require(len(dict(pairs))==len(pairs),'重复字段')
    return dict(pairs)

def check(data):
    require(len(data)<=LIMIT,'包超过 2 MiB')
    if portable_v2.is_v2(data):return portable_v2.check(data)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(sorted(z.namelist())==sorted(FILES),'包内文件错误，禁止额外文件或路径')
            require(sum(i.file_size for i in z.infolist())<=LIMIT,'解压后超过 2 MiB')
            for i in z.infolist():
                require(i.compress_type in (0,8) and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and i.orig_filename==i.filename,'非法包条目')
            f={k:z.read(k) for k in FILES}
        m,e,c=[json.loads(f[k].decode(),object_pairs_hook=unique) for k in FILES[:3]]
        require(isinstance(m,dict) and set(m)==set(BASE)|set(FIELDS)|{'id','version'} and all(m[k]==v for k,v in BASE.items()) and type(m['runtime']) is int,'清单、权限或 Runtime 版本不兼容')
        require(len(m['id'])<=75 and re.fullmatch(ID,m['id']) and re.fullmatch(r'(0|[1-9]\d{0,4})(\.(0|[1-9]\d{0,4})){2}',m['version'],re.ASCII),'应用 ID 或版本错误')
        for k,size in FIELDS.items():
            v=m[k]
            require(isinstance(v,str) and 0<len(v)<=size and v.strip() and not re.search(r'[<>@"&\x00-\x1f]',v),'请检查 '+k)
        require(e==POSTERIOR and c==declaration(c['kind']),'脑区或控制声明不匹配')
        html=f['index.html'].decode()
        require('omni.frame.v1' in html and 'omni.ready.v1' in html and not re.search(r'<\s*(?:meta|base|form|iframe|embed|object|link)\b|\b(?:fetch|WebSocket|XMLHttpRequest|sendBeacon|eval|location|navigator|open)\s*[.(=]|(?:src|href)\s*=',html,re.I),'需要离线单页及 ready/frame 接口')
        cover=f['cover.jpg']
        require(cover.startswith(b'\xff\xd8\xff') and cover.endswith(b'\xff\xd9') and len(cover)<512*1024,'封面应为 512 KiB 以内 JPEG')
        # Preserve historical favorites; all new IDs have stable keys across upgrades.
        key={'cn.omni.tower':8,'cn.omni.glide':0,'cn.omni.merge':10}.get(m['id'],int(hashlib.sha256(m['id'].encode()).hexdigest()[:12],16))
        return dict(m,key=key,control=c,cover='data:image/jpeg;base64,'+base64.b64encode(cover).decode(),html='<!doctype html>'+POLICY+html,digest=hashlib.sha256(data).hexdigest())
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError('损坏或不兼容的应用包') from exc

def read(path):
    require(not path.is_symlink() and path.is_file() and path.stat().st_size<=LIMIT,'无效文件 '+path.name)
    with path.open('rb') as stream:
        return stream.read(LIMIT+1)

def pack(project):
    if (project/'scene.json').exists() or (project/'scene.json').is_symlink():
        return v2_project.pack(project)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name in FILES:
            z.writestr(zipfile.ZipInfo(name),read(project/name))
    data=out.getvalue()
    check(data)
    return data

class Catalog:
    def __init__(self,builtin=None,root=None):
        self.root=root or library()
        self.builtin=builtin
        self.lock=threading.RLock()
        self.cache={}
        self.items={}

    def refresh(self):
        items,cache,errors={}, {}, []
        for folder in (self.builtin,self.root):
            if not folder: continue
            for path in sorted(folder.glob('*.omniapp')):
                try:
                    s=path.lstat()
                    key=(path,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
                    item=cache[key]=self.cache.get(key) or check(read(path))
                    uid=item['id']
                    old=items.get(uid)
                    if old:
                        if old['digest']==item['digest']: continue
                        require(old['author']==item['author'] and version(old)!=version(item),'同 ID 冲突')
                        if version(item)<version(old): continue
                    items[uid]=item
                except (OSError,ValueError) as exc:
                    errors.append(path.name+' '+str(exc))
        self.cache,self.items=cache,items
        self.errors=errors

    def get(self,path):
        with self.lock:
            self.refresh()
            if path.startswith('/app/'):
                item=self.items.get(path[5:])
                if item and item['schema']=='omni.app.v2':
                    return dict(board=item['board'],digest=item['digest'])
                return dict(html=item['html'],digest=item['digest']) if item else dict(error='应用已移除')
            rev=hashlib.sha256(json.dumps([[i['digest'] for i in self.items.values()],self.errors]).encode()).hexdigest()
            if path=='/catalog/'+rev: return {}
            return dict(rev=rev,errors=self.errors,apps=[{k:v for k,v in item.items() if k not in ('html','board')} for item in self.items.values()])

    def publish(self,data):
        item=check(data)
        with self.lock:
            self.root.mkdir(parents=True,exist_ok=True)
            self.refresh()
            uid=item['id']
            old=self.items.get(uid)
            if old:
                if old['digest']==item['digest']: return '已经安装 '+item['name']
                require(old['author']==item['author'] and version(item)>version(old),'作者不一致或版本未递增')
            dest=self.root/(uid+'-'+item['version']+'.omniapp')
            with tempfile.NamedTemporaryFile(dir=self.root,delete=False) as f:
                tmp=Path(f.name)
                f.write(data)
            try:
                os.link(tmp,dest)
            finally:
                tmp.unlink(missing_ok=True)
            return '已在本机上架 '+item['name']+' '+item['version']

def main(args):
    parser=argparse.ArgumentParser(prog='brain platform')
    sub=parser.add_subparsers(dest='action',required=True)
    for op in ('create','check','pack','publish','list'):
        cmd=sub.add_parser(op)
        if op not in ('list','remote'): cmd.add_argument('path',type=Path)
        if op=='create':
            for k in ('id','name','author'): cmd.add_argument('--'+k,required=True)
            cmd.add_argument('--kind',help='v1 控制类型')
            v2_project.arguments(cmd)
            v3_project.arguments(cmd)
        if op=='pack': cmd.add_argument('--out',type=Path,required=True)
    a=parser.parse_args(args)
    try:
        if a.action=='list':
            result=Catalog().get('/catalog')
            print(library(),[(i['id'],i['version']) for i in result['apps']],result['errors'])
            for path in sorted((library().parent/'apps-v3').glob('*.omniapp')):
                try:
                    v3_project.show(v3_project.codec.verify(path),path)
                except (ValueError,OSError) as exc:
                    print(path,exc)
            return
        p=a.path
        if a.action=='create':
            if a.format=='v3':
                return v3_project.create(a)
            require(not a.no_input and all(v is None for v in (a.example,a.entry,a.channels,a.batch_ms,a.reference)),
                    '这些选项需要指定 --format v3')
            if a.format=='v2':
                return v2_project.create(a)
            require(a.kind and all(v is None for v in (a.sites,a.min_hz,a.model,a.license)),
                    'v1 需要 --kind，使用自定义通道或模型请指定 --format v2')
            control=declaration(a.kind)
            require(re.fullmatch(ID,a.id),'请使用反向域名 ID')
            p.mkdir(parents=True)
            meta=dict(BASE,id=a.id,name=a.name,author=a.author,version='1.0.0',subtitle='体验信号',guide='观察信号变化',manual='在本机 Runtime 中选择信号源并授权控制事件')
            for name,value in zip(FILES,(meta,POSTERIOR,control)):
                (p/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
            import scene
            source=Path(__file__).resolve().parents[1]/'references/example.html'
            plan=scene.compile_scene(source.read_text(encoding='utf8'))
            (p/'index.html').write_text(json.dumps(plan,ensure_ascii=False),encoding='utf8')
            (p/'cover.jpg').write_bytes(Path(__file__).with_name('cover.jpg').read_bytes())
            print(p,'请按创意编辑场景、说明和封面')
            return
        if v3_project.is_v3(p):
            return v3_project.command(a,library())
        if a.action=='publish':
            import recipe
            raw=read(p)
            recipe.verify(raw)
            print(Catalog().publish(raw))
            return
        data=pack(p) if p.is_dir() else read(p)
        item=check(data)
        if a.action in ('check','pack'):
            import recipe
            recipe.verify(data)
        if a.action=='pack':
            require(a.out.suffix=='.omniapp','请用 .omniapp 扩展名')
            with a.out.open('xb') as out: out.write(data)
        if item['schema']=='omni.app.v2':
            spec=item['input']
            model=item['board']['model']
            print('v2', '/'.join(spec['sites']), '≥'+str(spec['minHz'])+'Hz',
                  model['schema']+' '+model['version'] if model else '首点 RMS / 100',
                  item['license'], 'channels.local')
        print(item['id'],item['version'],item['digest'])
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
