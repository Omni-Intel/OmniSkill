"""Download an explicitly approved Runtime archive into caller-owned staging."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import sys
import tempfile
import time

from urllib.parse import urlsplit
_HOST = 'github.com'
_VERSION = json.loads(Path(__file__).with_name('runtime-lock.json').read_bytes())['version']
if not re.fullmatch(r'[0-9]+(?:[.][0-9]+){3}', _VERSION):
    raise ValueError('版本错误')
_PREFIX = '/Omni-Intel/OmniRuntime/releases/download/v'+_VERSION+'/'

_PINS = json.loads(Path(__file__).with_name('runtime-lock.json').read_bytes())['platforms']
_ATTEMPTS = 3
_TIMEOUT = 15
_TOTAL = 600


class _Retry(Exception):
    pass


def _report(text):
    print(text, file=sys.stderr, flush=True)


def _download(pin, out, ctx, deadline, redirected=None):
    expected = pin['size']
    received = 0
    previous = -1
    digest = hashlib.sha256()
    conn = http.client.HTTPSConnection(_HOST if redirected is None else 'release-assets.githubusercontent.com', 443, timeout=_TIMEOUT, context=ctx)
    try:
        prefix = _PREFIX
        conn.request('GET', prefix + pin['name'] if redirected is None else redirected, headers={'Accept-Encoding': 'identity'})
        with conn.getresponse() as response:
            if response.status in (301,302,303,307,308) and redirected is None:
                loc = response.getheader('Location', '')
                u = urlsplit(loc)
                if (u.scheme != 'https' or u.netloc != 'release-assets.githubusercontent.com'
                        or not u.path.startswith('/github-production-release-asset/')
                        or not u.query or u.fragment or not loc.isascii()
                        or any(ord(c) <= 32 or ord(c) >= 127 for c in loc)):
                    raise ValueError('下载重定向不受信任')
                conn.close()
                return _download(pin, out, ctx, deadline, u.path+'?'+u.query)
            if response.status in (408, 500, 502, 503, 504):
                raise _Retry()
            if response.status != 200:
                raise ValueError('设备组件不可用（HTTP %d），请确认 OmniRuntime 固定发行版是否已发布。' % response.status)
            if response.getheader('Content-Encoding', 'identity').lower() != 'identity':
                raise ValueError('设备组件传输格式不符。')
            size = response.getheader('Content-Length')
            if size is not None and (size != str(expected) or response.getheader('Transfer-Encoding')):
                raise ValueError('设备组件下载大小不符，已停止。')
            while True:
                if time.monotonic() >= deadline:
                    raise _Retry()
                chunk = response.read1(min(65536, expected - received + 1))
                if not chunk:
                    break
                received += len(chunk)
                if received > expected:
                    raise ValueError('设备组件超过预期大小，已停止。')
                out.write(chunk)
                digest.update(chunk)
                percent = 100 * received // expected
                if percent >= previous + 2 or received == expected:
                    _report('正在下载设备组件 %d%%（%d / %d 字节）' % (percent, received, expected))
                    previous = percent
    except ssl.SSLCertVerificationError as exc:
        raise ValueError('下载站证书不受信任，已停止。') from exc
    except (http.client.IncompleteRead, ConnectionError, socket.timeout, socket.gaierror, TimeoutError, ssl.SSLEOFError) as exc:
        raise _Retry() from exc
    finally:
        conn.close()
    if received != expected:
        raise _Retry()
    _report('正在校验设备组件…')
    if digest.hexdigest() != pin['sha256']:
        raise ValueError('设备组件校验失败，已停止安装。')


def fetch(pin, directory):
    """Return a verified ZIP Path. Caller owns the private temporary directory."""
    pin = dict(pin)
    if (pin not in _PINS.values() or pin['name'] != 'OmniRuntime-'+_VERSION+'.zip'
            or pin['tag']!='v'+_VERSION or pin['url']!='https://'+_HOST+_PREFIX+pin['name']):
        raise ValueError('未认可的设备组件版本。')
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('临时目录不可用。')
    if any(k in os.environ for k in ('OMNI_QA_CA', 'SSL_CERT_FILE', 'SSL_CERT_DIR',
                                     'SSLKEYLOGFILE', 'REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE')):
        raise ValueError('下载须使用系统信任证书，不能设置自定义证书或密钥日志。')
    ctx = ssl.create_default_context()
    if sys.platform=='darwin' and os.path.isfile('/etc/ssl/cert.pem'):
        ctx.load_verify_locations('/etc/ssl/cert.pem')
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if not ctx.check_hostname or ctx.verify_mode != ssl.CERT_REQUIRED:
        raise ValueError('证书验证不可用。')
    deadline = time.monotonic() + _TOTAL
    _report('准备下载 %s（%d 字节），按 Ctrl+C 可取消。' % (pin['name'], pin['size']))
    for attempt in range(1, _ATTEMPTS + 1):
        if time.monotonic() >= deadline:
            break
        archive = None
        try:
            with tempfile.NamedTemporaryFile(dir=directory, suffix='.zip', delete=False) as out:
                archive = Path(out.name)
                _download(pin, out, ctx, deadline)
            return archive
        except BaseException as error:
            if archive is not None:
                archive.unlink(missing_ok=True)
            if not isinstance(error, _Retry):
                raise
            if attempt < _ATTEMPTS and time.monotonic() + attempt < deadline:
                _report('下载中断，重新下载（第 %d/%d 次）…' % (attempt + 1, _ATTEMPTS))
                time.sleep(attempt)
    raise OSError('下载中断或超时，请检查网络后重试。')


# Begin shared provisioning helper. Source SHA-256 349a38581ac45a910cc52d1049e28a3f8278cf7a8aab01ae35365ff1f843af1b
"""In-process macOS and Windows Runtime provisioning, no UI or interpreter installation.

Load as part of Wave's verified host after interpreter validation. The host
owns network I/O, keeps its initial-download lock, pins the installed tree
through launch and validates the shared service. No adapter runs on install.
"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time
import zipfile

VERSION = '2026.12.29.7'
PROTOCOL = 'omni.device-hub/2'
PAYLOAD_SIZE = 1614360
PAYLOAD_SHA = 'c50996f7a3c29d342ecd14bc6201e0e7d7963658043341ec6a6b70d6483f8e47'
MANIFEST = {'Mac312': 'a54e8ed47f2afd8884049a3ebb5b0a9c495682c29b39ca0a0d49bccc46270544', '312': '157400c03bf2ebd0e47d7615057c0e4b64e5c6c3ccdf73ef64cd00388d6bda14', '313': 'f13d1c6a83f5d5dff078883f70e5c441f086cdf0793d34ca74856b1f0e194172'}
FILE_COUNTS = {'Mac312': 956, '312': 975, '313': 975}
_LIMIT = 160000000
# Identical preflight embedded in each independently distributed entry point.
# Release identity comes only from the reviewed lock, never directory metadata.
_GUARD_ERRORS = {
    'CONFLICT': '已有较新版本或无法核对的设备组件。请检查应用更新后重试，原安装已保留。',
    'ACTIVE': '另一版设备服务正在使用中。请等原应用结束连接后重试，当前采集不会中断。',
    'UNSAFE': '无法核对设备组件目录或使用状态。请检查当前账户的访问权限后重试。',
}


class _GuardError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(_GUARD_ERRORS[code])


def _upgrade_guard(base, version, abi, installed, hold=None):
    """Inspect only known service locks. Never create, truncate or delete them."""
    import errno, re
    from pathlib import Path
    from contextlib import ExitStack

    def info(path, folder=False):
        try:
            st = path.lstat()
        except FileNotFoundError:
            return None
        if (getattr(st, 'st_file_attributes', 0) & 0x400 or
                (os.name != 'nt' and (st.st_uid != os.getuid() or st.st_mode & 0o022)) or
                not (stat.S_ISDIR(st.st_mode) if folder else
                     stat.S_ISREG(st.st_mode) and st.st_nlink == 1)):
            raise _GuardError('UNSAFE')
        return st

    def checked(path, st, stack):
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) |
                     getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
        stack.callback(os.close, fd)
        if not os.path.samestat(st, os.fstat(fd)) or not os.path.samestat(st, path.lstat()):
            raise _GuardError('UNSAFE')
        return fd

    def busy(folder, stack):
        if not info(folder, True):
            return False
        path = folder/'owner.lock'
        st = info(path)
        if not st:
            return False
        fd = checked(path, st, stack)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError as e:
            if e.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                return True
            raise
        return False

    def same_service(folder, stack):
        # Only the existing connector may authenticate a peer or start a session.
        record = folder/'shared-v1.json'
        st = info(record)
        if not st or not 0 < st.st_size < 1024 or (os.name != 'nt' and st.st_mode & 0o077):
            return False
        data = json.loads(os.read(checked(record, st, stack), 1024))
        link = ('158377553350832f218d52ca03c245bdf0d4caf0d3af71e45c859aa565ea13cb' if abi == '313'
                else 'bd0f9f220d2016f691bc287dca6abbf907ce47775ba81cc09562050816425f99')
        return (isinstance(data, dict) and data.get('version') == version and
                data.get('digest') == link and type(data.get('pid')) is int and data['pid'] > 1)

    def inspect(root, standard, stack):
        if not info(root, True):
            return False
        serving = busy(root/'service', stack)
        if serving and not (standard and installed and same_service(root/'service', stack)):
            raise _GuardError('ACTIVE')
        for p in root.iterdir():
            if re.fullmatch(r'internal-[0-9]+(?:\.[0-9]+){3}', p.name):
                if info(p, True) and (busy(p/'service', stack) or busy(p/'runtime', stack)):
                    raise _GuardError('ACTIVE')
            elif not installed and re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}', p.name):
                if not info(p, True):
                    raise _GuardError('UNSAFE')
                parts = tuple(map(int, p.name.split('.')))
                if parts > target or (standard and parts == target):
                    raise _GuardError('CONFLICT')
                if busy(p/'service', stack):
                    raise _GuardError('ACTIVE')
        return serving

    try:
        target = tuple(map(int, version.split('.')))
        with ExitStack() as stack:
            serving = inspect(base, True, stack)
            legacy = base.parent/'WaveTrial19768'
            if info(legacy, True):
                inspect(legacy/'OmniRuntime', False, stack)
            old = Path.home()/'.quanyu-eeg'
            if not serving and info(old, True) and busy(old/'runtime', stack):
                raise _GuardError('ACTIVE')
            if hold is not None:
                hold.enter_context(stack.pop_all())
    except _GuardError:
        raise
    except (OSError, ValueError, RecursionError):
        raise _GuardError('UNSAFE') from None

_MESSAGES = {
    **_GUARD_ERRORS,
    'ABI': '请从已核验的 Mac 或 Windows 应用重新打开设备组件。',
    'LOCATION': '无法确认本机设备组件目录。请使用当前账户重新打开应用。',
    'EXISTING': '已安装的设备组件不完整或版本不匹配。原有文件已保留。',
    'BUSY': '其他应用正在准备设备组件，稍后可重试。',
    'PAYLOAD': '设备组件安装资料不完整，请重新获取。',
    'DEPENDENCY': '依赖文件缺失或不匹配，请重新下载后重试。',
    'FILES': '设备组件校验失败，未替换原有安装。',
    'CANCELLED': '已取消准备，可以重新连接。',
    'STORAGE': '未能保存设备组件，请检查本机存储空间和访问权限后重试。',
}


class PreparationError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(_MESSAGES[code])


def _require(value, code):
    if not value:
        raise PreparationError(code)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _checkpoint(cancel):
    if cancel is not None and cancel.is_set():
        raise PreparationError('CANCELLED')


def _safe(path, directory, code):
    info = path.lstat()
    if os.name == 'posix':
        _require(info.st_uid in (0, os.getuid()) and
                 (not info.st_mode & 0o022 or info.st_uid == 0 and directory
                  and bool(info.st_mode & stat.S_ISVTX)), code)
    _require(not getattr(info, 'st_file_attributes', 0) & 0x400 and
             (stat.S_ISDIR(info.st_mode) if directory else
              stat.S_ISREG(info.st_mode) and info.st_nlink == 1), code)
    return info


def _directory(path, code):
    _require(path.is_absolute() and '..' not in path.parts, code)
    for ancestor in reversed(path.parents):
        _safe(ancestor, True, code)
    _safe(path, True, code)


def _host(base):
    """The host authenticates the interpreter image, not a path supplied by a caller."""
    if sys.platform == 'darwin':
        import platform
        _require(os.name == 'posix' and platform.machine() == 'arm64'
                 and sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 12)
                 and sys.maxsize > 2**32 and sys.flags.isolated and sys.flags.no_site
                 and sys.dont_write_bytecode and sys.prefix == sys.base_prefix, 'ABI')
        _require(base == Path.home()/'Library/Application Support/OmniRuntime', 'LOCATION')
        _directory(base.parent, 'LOCATION')
        return 'Mac312'
    _require(os.name == 'nt' and sys.platform == 'win32' and sys.implementation.name == 'cpython'
             and sys.version_info[:2] in ((3, 12), (3, 13)) and sys.maxsize > 2**32
             and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
             and sys.prefix == sys.base_prefix, 'ABI')
    import ctypes
    import sysconfig
    _require(not sysconfig.get_config_var('Py_GIL_DISABLED') and
             sysconfig.get_platform().lower() == 'win-amd64', 'ABI')
    local = ctypes.create_unicode_buffer(32768)
    # CSIDL_LOCAL_APPDATA for the current account. Never use an untrusted
    # LOCALAPPDATA to decide where to write the shared installation.
    _require(ctypes.windll.shell32.SHGetFolderPathW(None, 0x1c, None, 0, local) == 0
             and local.value and base == Path(local.value) / 'OmniRuntime'
             and re.fullmatch('[a-zA-Z]:', base.drive), 'LOCATION')
    _directory(base.parent, 'LOCATION')
    return '3' + str(sys.version_info.minor)


def _valid_path(name):
    if not name or len(name) > 512 or any(ch in name for ch in '\\:*?"<>|'):
        return False
    for part in name.split('/'):
        if (not part or part in ('.', '..') or part.endswith((' ', '.')) or
                any(ord(ch) < 32 for ch in part) or
                re.fullmatch(r'(?i)(CON|AUX|PRN|NUL|COM[0-9¹²³]|LPT[0-9¹²³])', part.split('.')[0].strip())):
            return False
    return True


def _read(path, code, limit, exact=None):
    info = _safe(path, False, code)
    _require(info.st_size <= limit and (exact is None or info.st_size == exact), code)
    with path.open('rb') as f:
        opened = os.fstat(f.fileno())
        _require(os.path.samestat(info, opened) and opened.st_nlink == 1, code)
        data = f.read(limit + 1)
    _require(len(data) == info.st_size, code)
    return data


def _members(z, code):
    seen = set()
    total = 0
    for info in z.infolist():
        total += info.file_size
        name = info.filename[:-1] if info.is_dir() else info.filename
        kind = stat.S_IFMT(info.external_attr >> 16)
        _require(info.filename == info.orig_filename and _valid_path(name)
                 and name.casefold() not in seen and not info.flag_bits & 1
                 and kind in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG)
                 and total <= _LIMIT and len(seen) < 4096, code)
        seen.add(name.casefold())
        if not info.is_dir():
            yield info


def _check_manifest(blob, abi, code):
    _require(_digest(blob) == MANIFEST[abi], code)
    obj = json.loads(blob)
    _require((obj['version'], obj['protocol'], obj['scope']) ==
             (VERSION, PROTOCOL, 'device-adapters'), code)
    entries = obj['files']
    _require(len(entries) == FILE_COUNTS[abi] and all(_valid_path(k) for k in entries)
             and len({k.casefold() for k in entries}) == len(entries)
             and {'broker.pyc', 'device_adapter.pyc', 'musmet/manifest.json', 'models/全域智能/relative-alpha-v1.json', 'devices/全域智能/OmniBCI-8CH.v1.json'} <= entries.keys(), code)
    return entries


def _payload(path, abi):
    _require(path is not None, 'PAYLOAD')
    path = Path(path)
    try:
        _directory(path.parent, 'PAYLOAD')
        data = _read(path, 'PAYLOAD', PAYLOAD_SIZE, PAYLOAD_SIZE)
        _require(_digest(data) == PAYLOAD_SHA, 'PAYLOAD')
        prefix = 'cp313/' if abi == '313' else ''
        dist = prefix + 'dist/'
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            body = {info.filename[len(dist):]: z.read(info) for info in _members(z, 'PAYLOAD')
                    if info.filename.startswith(dist)}
            deps = json.loads(z.read('Mac.json' if abi == 'Mac312' else prefix + 'Windows.json'))
        wheels = deps['wheels']
        _require(len(wheels) == 4 and not body.keys() & deps['files'].keys(), 'PAYLOAD')
        for name, pin in wheels.items():
            _require(_valid_path(name) and '/' not in name and name.endswith('.whl')
                     and 0 < pin['size'] <= 32000000 and re.fullmatch('[0-9a-f]{64}', pin['sha256'])
                     and re.fullmatch(r'https://files[.]pythonhosted[.]org/packages/[0-9a-f/]+/' +
                                      re.escape(name), pin['url']), 'PAYLOAD')
        hashes = {k: _digest(v) for k, v in body.items()}
        hashes.update(deps['files'])
        body['runtime.json'] = json.dumps(dict(version=VERSION, protocol=PROTOCOL, files=hashes,
                                                scope='device-adapters'), sort_keys=True).encode()
        expected = _check_manifest(body['runtime.json'], abi, 'PAYLOAD')
        return body, wheels, expected
    except (KeyError, ValueError, OSError, zipfile.BadZipFile, RuntimeError):
        raise PreparationError('PAYLOAD') from None


def _verify(root, abi, cancel, code):
    try:
        info = _safe(root, True, code)
        if os.name == 'posix':
            _require(info.st_uid == os.getuid(), code)
        files = _check_manifest(_read(root / 'runtime.json', code, 256000), abi, code)
        expected = {k for k in files}
        dirs = {str(p.as_posix()) for name in files for p in Path(name).parents}
        def fail(exc):
            raise exc
        total = 0
        for where, subdirs, names in os.walk(root, onerror=fail, followlinks=False):
            folder = Path(where)
            for name in subdirs:
                p = folder / name
                _safe(p, True, code)
                _require(p.relative_to(root).as_posix() in dirs, code)
            for name in names:
                _checkpoint(cancel)
                p = folder / name
                key = p.relative_to(root).as_posix()
                if key == 'runtime.json':
                    continue
                _require(key in expected, code)
                blob = _read(p, code, min(_LIMIT - total, 64000000))
                total += len(blob)
                _require(_digest(blob) == files[key], code)
                expected.remove(key)
        _require(not expected and _digest(_read(root/'runtime.json', code, 256000)) == MANIFEST[abi], code)
        _checkpoint(cancel)
    except OSError:
        raise PreparationError(code) from None


def _guard(base, abi, installed, hold=None):
    try:
        _upgrade_guard(base, VERSION, abi, installed, hold)
    except _GuardError as e:
        raise PreparationError(e.code) from None


def _existing(base, abi, cancel):
    _checkpoint(cancel)
    if not os.path.lexists(base):
        _guard(base, abi, False)
        return None
    info = _safe(base, True, 'LOCATION')
    if os.name == 'posix':
        _require(info.st_uid == os.getuid(), 'LOCATION')
    dest = base / VERSION
    if os.path.lexists(dest):
        # A compatible installation is independent of other scoped SDK versions.
        _verify(dest, abi, cancel, 'EXISTING')
        _guard(base, abi, True)
        return dest
    _guard(base, abi, False)
    return None


def _lock_file(base):
    name = base/('.wave-setup.lock' if os.name != 'nt' else 'install.lock')
    if os.path.lexists(name):
        _safe(name, False, 'LOCATION')
    flags = os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    return os.fdopen(os.open(name, flags, 0o600), 'r+b')


@contextlib.contextmanager
def _locked(base, cancel, notify, timeout=30):
    with _lock_file(base) as f:
        path = base/('.wave-setup.lock' if os.name != 'nt' else 'install.lock')
        def check():
            _require(os.path.samestat(os.fstat(f.fileno()), _safe(path, False, 'LOCATION')), 'LOCATION')
        check()
        deadline = time.monotonic() + timeout
        first = True
        while True:
            _checkpoint(cancel)
            try:
                if os.name == 'nt':
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if first:
                    notify('正在等待其他应用准备设备组件…')
                    first = False
                _require(time.monotonic() < deadline, 'BUSY')
                time.sleep(.1)
        check()
        _checkpoint(cancel)
        yield check


def _write(stage, name, body, remaining, code):
    _require(name in remaining and _valid_path(name) and _digest(body) == remaining[name], code)
    path = stage/name
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open('xb') as f:
        f.write(body)
    del remaining[name]


def _install_wheel(name, raw, stage, remaining, cancel):
    if name.startswith('websockets-'):
        # Runtime's loader consumes the original pure-Python wheel, as in setup4.
        _write(stage, 'vendor/' + name, raw, remaining, 'DEPENDENCY')
        return
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for info in _members(z, 'DEPENDENCY'):
            _checkpoint(cancel)
            _require(info.filename in remaining, 'DEPENDENCY')
            _write(stage, info.filename, z.read(info), remaining, 'DEPENDENCY')


def _commit(stage, dest):
    # Windows os.rename never replaces an existing destination. This also
    # keeps a second authorized installer from being overwritten at commit.
    _require(not os.path.lexists(dest), 'CONFLICT')
    try:
        if os.name == 'nt':
            os.rename(stage, dest)
        else:
            import ctypes
            # Darwin RENAME_EXCL, including the empty-directory race.
            _require(sys.platform == 'darwin' and
                     ctypes.CDLL(None).renamex_np(os.fsencode(stage), os.fsencode(dest), 4)==0, 'CONFLICT')
    except FileExistsError:
        raise PreparationError('CONFLICT') from None


def _provision(base, payload, wheel_dir, cancel, notify, abi):
    _checkpoint(cancel)
    base.mkdir(mode=0o700, exist_ok=True)
    _safe(base, True, 'LOCATION')
    with _locked(base, cancel, notify) as owns_lock:
        current = _existing(base, abi, cancel)
        if current is not None:
            notify('已复用本机设备组件。')
            return current
        notify('正在核对设备组件版本…')
        parts, spec, expected = _payload(payload, abi)
        _require(wheel_dir is not None, 'DEPENDENCY')
        wheel_dir = Path(wheel_dir)
        try:
            _directory(wheel_dir, 'DEPENDENCY')
        except OSError:
            raise PreparationError('DEPENDENCY') from None
        remaining = dict(expected)
        remaining['runtime.json'] = MANIFEST[abi]
        dest = base / VERSION
        with tempfile.TemporaryDirectory(prefix='.wave-stage-', dir=base) as tmp:
            stage = Path(tmp)/'payload'
            stage.mkdir(mode=0o700)
            for name, blob in parts.items():
                _checkpoint(cancel)
                _write(stage, name, blob, remaining, 'PAYLOAD')
            for i, (name, pin) in enumerate(sorted(spec.items()), 1):
                notify('正在准备设备依赖（%d/%d）…' % (i,len(spec)))
                _checkpoint(cancel)
                try:
                    raw = _read(wheel_dir/name, 'DEPENDENCY', pin['size'], pin['size'])
                    _require(_digest(raw) == pin['sha256'], 'DEPENDENCY')
                    _install_wheel(name, raw, stage, remaining, cancel)
                except (FileNotFoundError, zipfile.BadZipFile, RuntimeError):
                    raise PreparationError('DEPENDENCY') from None
            _require(not remaining, 'FILES')
            notify('正在校验设备组件…')
            _verify(stage, abi, cancel, 'FILES')
            _safe(base, True, 'LOCATION')
            owns_lock()
            _checkpoint(cancel)
            with contextlib.ExitStack() as leases:
                _guard(base, abi, False, leases)
                _checkpoint(cancel)
                _commit(stage, dest)
        # Installation is committed. Later cancellation or a service failure
        # must never remove a verified installation already shared by another app.
        return dest


def required(base, payload, cancel=None):
    """Return the four pinned wheel descriptors for this ABI or {} when installed."""
    try:
        base = Path(base)
        abi = _host(base)
        if _existing(base, abi, cancel):
            return {}
        return _payload(payload, abi)[1]
    except OSError:
        raise PreparationError('STORAGE') from None


def prepare(base, payload, wheels, cancel, notify):
    """Verify and atomically commit, or verify and reuse. Does not start a device."""
    try:
        base = Path(base)
        abi = _host(base)
        return _provision(base, payload, wheels, cancel, notify, abi)
    except OSError:
        raise PreparationError('STORAGE') from None

OFFICIAL_WHEELS = {'numpy-2.2.6-cp312-cp312-macosx_11_0_arm64.whl': {'sha256': 'de749064336d37e340f640b05f24e9e3dd678c57318c7289d222a8a2f543e90c', 'size': 14119362, 'url': 'https://files.pythonhosted.org/packages/66/ee/560deadcdde6c2f90200450d5938f63a34b37e27ebff162810f716f6a230/numpy-2.2.6-cp312-cp312-macosx_11_0_arm64.whl'}, 'omnibci-0.4.0-py3-none-any.whl': {'sha256': 'baba32506aec2b863b456036fa409b7eca95278d428d844f51019a8fd10e5d6c', 'size': 45809, 'url': 'https://files.pythonhosted.org/packages/a5/f8/217500d1a08ce9034403f2d408a3c6b584e6bac5f51a0a7985914adad79c/omnibci-0.4.0-py3-none-any.whl'}, 'omnibci_eeg8-0.4.0-cp311-abi3-macosx_11_0_arm64.whl': {'sha256': '37a4eb0cf2221599a7f79da57c772703e0ca9fe20aabdcf991dffbbd8e6eb21f', 'size': 1433650, 'url': 'https://files.pythonhosted.org/packages/e3/d7/a0257121ee297257b7f4200da972aa90ba5c708ec0b1d47e6574ec8cde65/omnibci_eeg8-0.4.0-cp311-abi3-macosx_11_0_arm64.whl'}, 'websockets-15.0.1-py3-none-any.whl': {'sha256': 'f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f', 'size': 169743, 'url': 'https://files.pythonhosted.org/packages/fa/a8/5b41e0da817d64113292ab1f8247140aac61cbf6cfd085d6a0fa77f4984f/websockets-15.0.1-py3-none-any.whl'}, 'numpy-2.2.6-cp312-cp312-win_amd64.whl': {'sha256': 'c1f9540be57940698ed329904db803cf7a402f3fc200bfe599334c9bd84a40b2', 'size': 12614190, 'url': 'https://files.pythonhosted.org/packages/36/fa/8c9210162ca1b88529ab76b41ba02d433fd54fecaf6feb70ef9f124683f1/numpy-2.2.6-cp312-cp312-win_amd64.whl'}, 'omnibci_eeg8-0.4.0-cp311-abi3-win_amd64.whl': {'sha256': 'cf3bb0fe18bdc7941643644869e571205d0734d57d937748213828ef13966ae8', 'size': 1282564, 'url': 'https://files.pythonhosted.org/packages/78/f8/25194f26f9a3070a1475ff64f9f1a694fd503c43ba04dfb9b9653c4094ef/omnibci_eeg8-0.4.0-cp311-abi3-win_amd64.whl'}, 'numpy-2.2.6-cp313-cp313-win_amd64.whl': {'sha256': 'b0544343a702fa80c95ad5d3d608ea3599dd54d4632df855e4c8d24eb6ecfa1c', 'size': 12610885, 'url': 'https://files.pythonhosted.org/packages/cb/3b/d58c12eafcb298d4e6d0d40216866ab15f59e55d148a5658bb3132311fcf/numpy-2.2.6-cp313-cp313-win_amd64.whl'}}
"""Wave-owned transport. Only the four pinned wheels needed by this ABI."""
import hashlib, http.client, queue, re, ssl, threading, time, urllib.parse

class FetchError(Exception):pass

def download_one(name,pin,cancel,report,transport=http.client.HTTPSConnection,limit=150):
    expected=OFFICIAL_WHEELS.get(name)
    if expected is None or pin!=expected: raise FetchError('组件版本不一致，请重新打开应用。')
    url=urllib.parse.urlsplit(pin['url'])
    if url.scheme!='https' or url.netloc!='files.pythonhosted.org' or url.query or url.fragment or not re.fullmatch(r'/packages/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{60}/'+re.escape(name),url.path):
        raise FetchError('组件来源不匹配，已停止。')
    out=queue.Queue(maxsize=1024)
    stop=threading.Event()
    def stream():
        conn=None
        try:
            ctx=ssl.create_default_context()
            if sys.platform == 'darwin' and os.path.isfile('/etc/ssl/cert.pem'):
                ctx.load_verify_locations('/etc/ssl/cert.pem')
            ctx.minimum_version=ssl.TLSVersion.TLSv1_2
            conn=transport(url.netloc,443,context=ctx,timeout=12)
            if stop.is_set():return
            conn.request('GET',url.path,headers={'Accept-Encoding':'identity','User-Agent':'Wave/1.0'})
            with conn.getresponse() as r:
                if r.status!=200 or r.headers.get_all('Content-Length')!=[str(pin['size'])] or r.getheader('Transfer-Encoding') or r.getheader('Content-Encoding','identity')!='identity':
                    raise FetchError('组件大小或下载地址不符，请重试。')
                buf=bytearray()
                while len(buf)<pin['size'] and not stop.is_set():
                    b=r.read(min(65536,pin['size']-len(buf)))
                    if not b:raise FetchError('下载中断，请检查网络后重试。')
                    buf.extend(b)
                    out.put(('bytes',len(buf)))
                if stop.is_set():return
                if r.read(1) or hashlib.sha256(buf).hexdigest()!=pin['sha256']:
                    raise FetchError('组件完整性校验失败，未更改现有组件。')
                out.put(('done',bytes(buf)))
        except ssl.SSLError:out.put(('err','无法确认组件的下载来源，已停止。'))
        except FetchError as e:out.put(('err',str(e)))
        except Exception:out.put(('err','下载中断，请检查网络后重试。'))
        finally:
            if conn:conn.close()
    end=time.monotonic()+limit
    threading.Thread(target=stream,daemon=True).start()
    try:
        while not cancel.is_set():
            if time.monotonic()>=end:raise FetchError('网络等待超时，请重试。')
            try:k,v=out.get(timeout=.08)
            except queue.Empty:continue
            if k=='err':raise FetchError(v)
            if k=='bytes':report(v)
            elif k=='done' and not cancel.is_set():return v
        raise FetchError('已取消连接。')
    finally:stop.set()

def _dependencies(wheels,root,cancel,notify):
    total=sum(i['size'] for i in wheels.values())
    done=0
    start=time.monotonic()
    def progress(n):
        size=done+n
        seconds=time.monotonic()-start
        eta=('，约剩 %d 秒'%max(1,round((total-size)*seconds/size))) if seconds>1 and 0<size<total else ''
        notify('正在准备设备   %d%%   %.2f / %.2f MB%s'%(100*size//total,size/1048576,total/1048576,eta))
    for name,pin in sorted(wheels.items()):
        if cancel.is_set():raise FetchError('已取消连接。')
        data=download_one(name,pin,cancel,progress)
        if cancel.is_set():raise FetchError('已取消连接。')
        with (root/name).open('xb') as out:out.write(data)
        done+=len(data)


def download(wheels, root, cancel, notify):
    if not wheels:
        return
    _require(any(hashlib.sha256(json.dumps(wheels, sort_keys=True).encode()).hexdigest() == h
                 for h in LOCKED_SETS), 'DEPENDENCY')
    root = Path(root)
    _directory(root, 'DEPENDENCY')
    _require(not any(root.iterdir()), 'DEPENDENCY')
    _dependencies(wheels, root, cancel if cancel is not None else threading.Event(), notify)

LOCKED_SETS = ('5dcf9490cf7e5a4921d871060b0da88eb5167aa6d0ba465274047207db405592', '2ee62699579af4d46fc0aa9becbb02646b3ce646d1887e005503d2d79e9433f6', '9451e259111dbf5fcdb571dededa00e57d6a73f04bccd80f65570a65f3ddd037')

# End shared provisioning helper.

def provision(base, pin, approved):
    """Called only in the authenticated isolated interpreter."""
    cancel=threading.Event()
    try:
        try:
            needed=required(base,None,cancel)
        except PreparationError as exc:
            if exc.code!='PAYLOAD':raise
        else:
            if not needed:return 'reused'
        if not approved:
            raise ValueError('缺少设备组件，首次安装需确认下载设备组件和依赖。')
        with tempfile.TemporaryDirectory(prefix='omni-prep-') as t:
            work=Path(t).resolve(strict=True)
            wheels=work/'wheels'
            wheels.mkdir(mode=0o700)
            archive=fetch(pin,work)
            needed=required(base,archive,cancel)
            if not needed:return 'reused'
            download(needed,wheels,cancel,_report)
            _report('正在校验并安装设备组件…')
            installed=prepare(base,archive,wheels,cancel,_report)
            if installed != base/VERSION:
                raise ValueError('安装路径不符，未启动共享服务。')
            return 'installed'
    except KeyboardInterrupt:
        cancel.set()
        raise
    except (PreparationError,FetchError) as exc:
        raise ValueError(str(exc)) from None
