"""Strict installation verification and service ownership checks. No downloads."""
import hashlib, json, os, re, stat, sys
from pathlib import Path
PROTOCOL='omni.device-hub/2'
_LIMIT=160000000
_GUARD_ERRORS = {
    'CONFLICT': '已有较新版本或无法核对的设备组件。请检查应用更新后重试，原安装已保留。',
    'ACTIVE': '另一版设备服务正在使用中。请等原应用结束连接后重试，当前采集不会中断。',
    'UNSAFE': '无法核对设备组件目录或使用状态。请检查当前账户的访问权限后重试。',
}


class _GuardError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(_GUARD_ERRORS[code])


def _upgrade_guard(base, version, abi, installed, hold=None, *, relay=None):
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
        link = relay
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
                if version and (parts > target or (standard and parts == target)):
                    raise _GuardError('CONFLICT')
                if busy(p/'service', stack):
                    raise _GuardError('ACTIVE')
        return serving

    try:
        target = tuple(map(int, version.split('.'))) if version else None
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


def _check_manifest(blob, abi, code, binding):
    digest,version,count=binding['manifest'],binding['version'],binding['inventory']
    _require(_digest(blob) == digest, code)
    obj = json.loads(blob)
    _require((obj['version'], obj['protocol'], obj['scope']) ==
             (version, PROTOCOL, 'device-adapters'), code)
    entries = obj['files']
    _require(len(entries) == count and all(_valid_path(k) for k in entries)
             and len({k.casefold() for k in entries}) == len(entries)
             and {'broker.pyc', 'device_adapter.pyc', 'musmet/manifest.json', 'models/全域智能/relative-alpha-v1.json', 'devices/全域智能/OmniBCI-8CH.v1.json'} <= entries.keys(), code)
    return entries


def _verify(root, abi, cancel, code, binding):
    try:
        info = _safe(root, True, code)
        if os.name == 'posix':
            _require(info.st_uid == os.getuid(), code)
        files = _check_manifest(_read(root / 'runtime.json', code, 256000), abi, code, binding)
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
        _require(not expected and _digest(_read(root/'runtime.json', code, 256000)) == binding['manifest'], code)
        _checkpoint(cancel)
    except OSError:
        raise PreparationError(code) from None


def reuse_signed(base, binding):
    # The caller authenticates the binding. Apply the same installation and
    # busy-service checks as bootstrap, without writing or fetching anything.
    try:
        abi = _host(base)
        _require(abi == ('Mac' if sys.platform=='darwin' else '') + binding['abi'], 'ABI')
        _verify(base/binding['version'], abi, None, 'EXISTING', binding)
        _upgrade_guard(base, binding['version'], abi, True, relay=binding['relay'])
        return 'reused'
    except PreparationError as exc:
        raise ValueError(str(exc)) from None
