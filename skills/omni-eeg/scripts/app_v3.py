"""Streaming canonical STORE archive. Verification never imports or extracts author files."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import unicodedata
import zlib

SCHEMA = json.loads(Path(__file__).with_name('omni.app.v3.schema.json').read_bytes())
DEFAULTS = dict(max_bytes=512 << 20, max_entries=8192, max_manifest_bytes=4 << 20)
ROOT = 'manifest.json'
BLOCK = 128 * 1024


def require(ok, message='无效的 omni.app.v3 清单或规范容器'):
    if not ok:
        raise ValueError(message)


def _limits(options):
    require(options.keys() <= DEFAULTS.keys(), '未知预算项')
    d = dict(DEFAULTS, **options)
    require(all(type(x) is int and x > 0 for x in d.values()), '预算须为正整数')
    return min(d['max_bytes'], 0xffffffff), min(d['max_entries'], 65534), d['max_manifest_bytes']


def _plain(path, folder=False):
    s = path.lstat()
    require(not getattr(s, 'st_file_attributes', 0) & 1024 and
            (stat.S_ISDIR if folder else stat.S_ISREG)(s.st_mode), '拒绝链接、重解析点或非常规文件')
    return s


def _open(path):
    before = _plain(path)
    flags = getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    f = open(path, 'rb', opener=lambda p, mode: os.open(p, mode | flags))
    if not os.path.samestat(before, os.fstat(f.fileno())):
        f.close()
        raise ValueError('打包期间文件已改变')
    return f


def _copy(f, size, target=None):
    digest, crc = hashlib.sha256(), 0
    while size:
        block = f.read(min(size, BLOCK))
        require(block, '文件长度不符')
        size -= len(block)
        digest.update(block)
        crc = zlib.crc32(block, crc)
        if target is not None:
            target.write(block)
    return digest.hexdigest(), crc


def sha256(path):
    with _open(Path(path)) as f:
        value, _ = _copy(f, os.fstat(f.fileno()).st_size)
        require(not f.read(1))
        return value


def _safe(name):
    require(type(name) is str and 0 < len(name.encode('utf8')) <= 1024 and
            unicodedata.normalize('NFC', name) == name and
            not re.search(r'[\\:*?"<>|%#\x00-\x1f\x7f]', name), '不安全的文件路径')
    for part in name.split('/'):
        require(part and not part.startswith('.') and part.strip() == part and not part.endswith('.')
                and len(part.encode('utf8')) <= 255 and part.isprintable()
                and not re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]', part.split('.')[0], re.I),
                '文件路径含隐藏、保留或不明确的名称')


def _paths(names):
    files, dirs = set(), {}
    for name in [ROOT, *names]:
        _safe(name)
        parts = name.split('/')
        for i in range(1, len(parts)):
            directory = '/'.join(parts[:i])
            key = directory.casefold()
            require(key not in files and dirs.setdefault(key, directory) == directory, '目录名称冲突')
        key = name.casefold()
        require(key not in files and key not in dirs, '文件名称冲突')
        files.add(key)


def _validate(obj, schema):
    if 'enum' in schema:
        require(obj in schema['enum'])
        return
    if 'oneOf' in schema:
        return _validate(obj, schema['oneOf'][int(obj is not None)])
    kind = schema['type']
    if kind == 'object':
        require(type(obj) is dict)
        if 'properties' in schema:
            require(set(schema['required']) <= obj.keys() <= schema['properties'].keys())
            for k,v in obj.items():
                _validate(v, schema['properties'][k])
        else:
            require(len(obj) >= schema['minProperties'])
            for v in obj.values():
                _validate(v, schema['additionalProperties'])
    elif kind == 'array':
        require(type(obj) is list and len(obj) >= schema.get('minItems', 0))
        for v in obj:
            _validate(v, schema['items'])
        if schema.get('uniqueItems'):
            require(len(set(obj)) == len(obj))
    elif kind == 'string':
        require(type(obj) is str and obj.strip() == obj and obj.isprintable() and
                len(obj) <= schema['maxLength'] and re.fullmatch(schema['pattern'], obj))
    elif kind == 'integer':
        require(type(obj) is int and obj >= schema['minimum'])
    else:
        require(kind == 'null' and obj is None)


def details(value,spec):
    require(type(value) is dict and value.get('schema')=='omni.app.details.v1'
            and type(value.get('description')) is str and value['description'].strip()
            and len(value['description'].encode('utf8'))<=2400
            and type(value.get('players')) is int and 1<=value['players']<=8,'Wave 详情或人数无效')
    if 'playerInputs' not in value:
        require(value['players']==1,'多人作品需要 playerInputs')
        return
    roles=value['playerInputs']
    require(type(roles) is list and len(roles)==value['players'] and spec,'角色与人数或主输入不符')
    seen=set()
    for role in roles:
        require(type(role) is dict and set(role)=={'roleId','input'} and type(role['roleId']) is str
                and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}',role['roleId'])
                and role['roleId'] not in seen,'角色标识无效或重复')
        seen.add(role['roleId'])
        item=role['input']
        _validate(item,SCHEMA['properties']['input']['oneOf'][1])
        if item['kind']=='sites':require(all(re.fullmatch('[A-Z][A-Z0-9]*',s) and not re.fullmatch('CH[0-9]+',s) for s in item['names']),'角色点位无效')
    require(roles[0]['input']==spec,'第一角色与主输入不一致')


def _manifest(doc):
    _validate(doc, SCHEMA)
    files = doc['files']
    _paths(files)
    spec = doc['input']
    require(doc['permissions'] == (['channels.local'] if spec else []), '输入与权限不匹配')
    if spec and spec['kind'] == 'sites':
        require(all(re.fullmatch('[A-Z][A-Z0-9]*', s) and not re.fullmatch('CH[0-9]+',s) for s in spec['names']), '点位应为大写字母和数字')
    require(doc['entry'] in files and doc['entry'].lower().endswith(('.html', '.htm')), '缺少网页入口')
    if 'cover' in doc:
        require(doc['cover'] in files, '封面路径无效')
    for m in doc['models']:
        require(m['path'] in files and m['loader'] in files, '缺少模型资源或加载器')
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), '清单包含重复字段')
    return result


def _parse(raw):
    doc = json.loads(raw.decode('utf8'), object_pairs_hook=_unique)
    require(type(doc) is dict)
    return doc


# A single ZIP32 encoding shared by writer and verifier. No central-directory
# allocation from untrusted counts, no decompression and no local-name ambiguity.
def _headers(name, size, crc, offset):
    path = name.encode('utf8')
    flags = 0 if path.isascii() else 0x800
    common = struct.pack('<5H3I2H', 20, flags, 0, 0, 33, crc, size, size, len(path), 0)
    local = b'PK\x03\x04' + common + path
    central = b'PK\x01\x02\x14\x03' + common + struct.pack('<3H2I', 0, 0, 0, 0o100644 << 16, offset) + path
    return local, central


def _end(central, offset):
    count = len(central)
    return struct.pack('<4s4H2IH', b'PK\x05\x06', 0, 0, count, count, sum(map(len, central)), offset, 0)


def _verify(path, budget, entries, manifest_limit):
    with _open(path) as f:
        total = os.fstat(f.fileno()).st_size
        require(0 < total <= budget, '作品超出存储预算')
        header = f.read(30 + len(ROOT))
        require(len(header) == 30 + len(ROOT))
        length, = struct.unpack_from('<I', header, 18)
        require(0 < length <= min(manifest_limit, total), '清单超出预算')
        raw = f.read(length)
        local, cd = _headers(ROOT, length, zlib.crc32(raw), 0)
        require(header == local and len(raw) == length, '首个条目必须是规范 manifest.json')
        doc = _parse(raw)
        require(type(doc.get('files')) is dict and len(doc['files']) < entries, '文件数量超出预算')
        require(_manifest(doc) == raw, '清单不是规范 JSON')
        central = [cd]
        for name, info in sorted(doc['files'].items()):
            size = info['bytes']
            offset = f.tell()
            require(size <= total - offset)
            header = f.read(30 + len(name.encode()))
            if name=='wave-details.json':
                require(size<=16384,'详情文件超出 16 KiB')
                data=f.read(size)
                digest,crc=hashlib.sha256(data).hexdigest(),zlib.crc32(data)
                details(_parse(data),doc['input'])
            else:
                digest, crc = _copy(f, size)
            local, cd = _headers(name, size, crc, offset)
            require(header == local and digest == info['sha256'], '文件长度、摘要或容器不匹配')
            central.append(cd)
        end = _end(central, f.tell())
        for cd in central:
            require(f.read(len(cd)) == cd)
        require(f.read(len(end)) == end and not f.read(1), '目录或尾部数据不符')
        return doc


def verify(path, **limits):
    try:
        return _verify(Path(path), *_limits(limits))
    except (OSError, RecursionError, OverflowError, struct.error) as exc:
        raise ValueError('无法核验 v3 作品') from exc


def _build(folder, destination, budget, entries, manifest_limit):
    _plain(folder, True)
    require(folder.resolve() not in destination.resolve().parents, '请将产物写到工程目录之外')
    with _open(folder / ROOT) as f:
        raw = f.read(min(manifest_limit, budget) + 1)
    require(len(raw) <= manifest_limit)
    doc = _parse(raw)
    require('files' not in doc, '文件摘要由打包器生成')
    files, pending = {}, [folder]
    size = 0
    while pending:
        for p in pending.pop().iterdir():
            name = unicodedata.normalize('NFC', p.relative_to(folder).as_posix())
            if name == ROOT:
                continue
            _safe(name)
            if p.is_dir():
                _plain(p, True)
                pending.append(p)
                continue
            size += _plain(p).st_size
            require(size <= budget and len(files) + 1 < entries, '工程超出字节或文件预算')
            require(name not in files, '重名文件')
            files[name] = p
    _paths(files)
    doc['files'] = {}
    crcs = {}
    for name, path in sorted(files.items()):
        with _open(path) as f:
            length = os.fstat(f.fileno()).st_size
            require(length <= budget)
            digest, crcs[name] = _copy(f, length)
            require(not f.read(1))
        doc['files'][name] = dict(bytes=length, sha256=digest)
    raw = _manifest(doc)
    require(len(raw) <= manifest_limit, '清单超出预算')
    total = len(raw) + sum(x['bytes'] for x in doc['files'].values()) + 22
    total += sum(76 + 2*len(n.encode()) for n in [ROOT, *files])
    require(total <= budget, '作品超出存储预算')
    with destination.open('xb') as target:
        try:
            local, cd = _headers(ROOT, len(raw), zlib.crc32(raw), 0)
            target.write(local)
            target.write(raw)
            central = [cd]
            for name, info in doc['files'].items():
                local, cd = _headers(name, info['bytes'], crcs[name], target.tell())
                target.write(local)
                with _open(files[name]) as f:
                    digest, _ = _copy(f, info['bytes'], target)
                    require(not f.read(1) and digest == info['sha256'], '打包期间文件已改变')
                central.append(cd)
            end = _end(central, target.tell())
            for cd in central:
                target.write(cd)
            target.write(end)
            target.close()
            return _verify(destination, budget, entries, manifest_limit)
        except BaseException:
            target.close()
            destination.unlink(missing_ok=True)
            raise


def build(folder, destination, **limits):
    try:
        return _build(Path(folder), Path(destination), *_limits(limits))
    except (OSError, RecursionError, OverflowError, struct.error) as exc:
        raise ValueError('无法构建作品，请使用新路径并检查工程') from exc
