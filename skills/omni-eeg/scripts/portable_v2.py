"""Offline package codec. Never extract files or evaluate package content."""
import base64, hashlib, io, json, math, re, zipfile
from pathlib import Path

ROOT = Path(__file__).parent
SCHEMA = json.loads((ROOT/'omni.app.v2.schema.json').read_bytes())
LIMIT = 96*1024
COVER = (ROOT/'cover.jpg').read_bytes()


def require(ok, reason='作品声明不符合 omni.app.v2'):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()


def validate(x, s):
    """Interpret only the closed vocabulary in our bundled schema."""
    if 'enum' in s:
        require(any(type(x) is type(v) and x == v for v in s['enum']))
        return
    t = s['type']
    if t == 'object':
        require(type(x) is dict and set(s['required']) <= x.keys() <= s['properties'].keys())
        for k,v in x.items():
            validate(v, s['properties'][k])
    elif t == 'array':
        require(type(x) is list and s['minItems'] <= len(x) <= s['maxItems'])
        for v in x:
            validate(v, s['items'])
        if s.get('uniqueItems'):
            require(len(set(x)) == len(x))
    elif t == 'string':
        require(type(x) is str and x.strip() and len(x) <= s['maxLength'] and re.fullmatch(s['pattern'], x))
    else:
        require(type(x) is int or t == 'number' and type(x) is float)
        require(s['minimum'] <= x <= s['maximum'] and math.isfinite(x))


def pack(manifest, scene, model=None):
    require(type(manifest) is dict and 'files' not in manifest)
    validate(scene, SCHEMA['$defs']['scene'])
    states = scene.get('states', [])
    for state in states:
        require(state['min'] <= state['max'] and max(state['hit'], state['miss']) < len(states),
                '状态区间或跳转目标无效')
    parts = {'scene.json': canonical(scene), 'cover.jpg': COVER}
    if model is not None:
        validate(model, SCHEMA['$defs']['model'])
        parts['model.json'] = canonical(model)
    doc = dict(manifest, files={n:sha(b) for n,b in parts.items()})
    validate(doc, SCHEMA)
    if model is not None:
        require(all(f['site'] in doc['input']['sites'] for f in model['features']), '模型引用了未声明的点位')
    out = io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name,data in {'manifest.json':canonical(doc), **parts}.items():
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    require(len(out.getvalue()) <= LIMIT)
    return out.getvalue()


def is_v2(raw):
    if len(raw) > LIMIT:
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            return 'scene.json' in z.namelist()
    except Exception:
        return False


def check(raw):
    try:
        require(0 < len(raw) <= LIMIT)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = ['manifest.json','scene.json','cover.jpg']
            if 'model.json' in z.namelist():
                names.append('model.json')
            require(z.namelist() == names and not z.comment)
            require(all(i.compress_type == 0 and not i.flag_bits and i.file_size == i.compress_size
                        and i.file_size <= LIMIT and i.orig_filename == i.filename for i in z.infolist()))
            doc = json.loads(z.read('manifest.json'))
            validate(doc, SCHEMA)
            scene = json.loads(z.read('scene.json'))
            model = json.loads(z.read('model.json')) if 'model.json' in names else None
        # Byte equality rejects duplicate JSON fields, tampered hashes, symlinks,
        # extras, alternative headers, noncanonical values and appended bytes.
        doc.pop('files')
        require(pack(doc, scene, model) == raw, '文件摘要或规范容器不匹配')
        return dict(doc, files=names, digest=sha(raw), key=int(sha(doc['id'].encode())[:12],16),
                    cover='data:image/jpeg;base64,' + base64.b64encode(COVER).decode(),
                    control={'kind':'continuous'}, board=dict(schema='omni.play.v2', input=doc['input'],
                                                             scene=scene, model=model))
    except Exception as exc:
        raise ValueError('无效的 v2 作品包') from exc


def metadata(info, channel):
    spec = info['input']
    return dict(intro=info['subtitle'], rights='投稿人声明许可 '+info['license'],
                purpose='仅在本机按授权处理声明通道，不上传原始脑电',
                device='/'.join(spec['sites'])+' ≥'+str(spec['minHz'])+'Hz',
                scope='真机待核验', audience=channel)
