"""Discover a registered or verified private Windows x64 interpreter without PATH fallback."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys

_PROBE=r"""$ErrorActionPreference='Stop'
[Console]::OutputEncoding=New-Object Text.UTF8Encoding($false)
$env:PSModulePath=[IO.Path]::Combine($PSHOME,'Modules')
$env:PATH=[Environment]::SystemDirectory
$env:SystemRoot=[IO.Directory]::GetParent([Environment]::SystemDirectory).FullName
function Confirm-Protected($item) {
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'link'}
    $acl=$item.GetAccessControl()
    $owners=@('S-1-5-18','S-1-5-32-544','S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464')
    if ($permitUser) {$owners+=$userSid}
    if ($owners -notcontains $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value) {throw 'owner'}
    foreach ($rule in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])) {
        if ($rule.AccessControlType -eq 'Allow' -and ($rule.FileSystemRights -band 0xD0156) -and
            !($rule.PropagationFlags -band [Security.AccessControl.PropagationFlags]::InheritOnly) -and
            $owners -notcontains $rule.IdentityReference.Value) {throw 'writable'}
    }
}
function Confirm-Library($dir) {
    Confirm-Protected $dir
    foreach ($item in $dir.EnumerateFileSystemInfos()) {
        if ($item.Name -in @('site-packages','__pycache__')) {continue}
        if ($item -is [IO.DirectoryInfo]) {Confirm-Library $item}
        else {Confirm-Protected $item}
    }
}
function Test-OmniRoot([string]$p) {
    return ($p -match '^[a-zA-Z]:\\' -and
        [string]::Equals([IO.Path]::GetFullPath($p),$p,[StringComparison]::OrdinalIgnoreCase))
}
# Application-private interpreters use the unmodified PSF archive. No registry or PATH registration.
$script:EmbedLocks=@()
function Get-OmniEmbedPin($abi) {
    if ($abi -ceq '313') {
        return @{release='3.13.17';count=34;size=11441267;
            archive='9E35319BFFEDAB8B36AD44D8F377CB4F1733BCEC257A0B6D04D94F01486DDB38';
            tree='20FDA1D8B6FEDCADABCC8048539E7CF0F74E7059492FCCBCD903D0536B606D09'}
    }
    if ($abi -ceq '312') {
        return @{release='3.12.10';count=35;size=11133606;
            archive='4ACBED6DD1C744B0376E3B1CF57CE906F9DC9E95E68824584C8099A63025A3C3';
            tree='7D071FCB40E36EF6245F1DB1928BACC74AEF10EB5CB6B57A0A74EBEF4D8BD97E'}
    }
    throw 'Unsupported private interpreter ABI.'
}
function Find-OmniEmbedFolder([string]$base,[string]$child) {
    $parent=[IO.DirectoryInfo]$base
    Confirm-Protected $parent
    $entries=$parent.GetFileSystemInfos($child)
    if (!$entries.Length) {return $null}
    if ($entries.Length -ne 1 -or $entries[0] -isnot [IO.DirectoryInfo]) {throw 'Invalid private folder.'}
    $folder=$entries[0]
    Confirm-Protected $folder
    return $folder.FullName
}
function Confirm-OmniEmbed([string]$dir,[string]$abi,$pin) {
    $folder=[IO.DirectoryInfo]$dir
    Confirm-Protected $folder
    $list=$folder.GetFileSystemInfos()
    if ($list.Length -ne $pin['count']) {throw 'Incomplete private interpreter.'}
    $lines=@()
    foreach ($item in $list) {
        if ($item -isnot [IO.FileInfo] -or $item.Name -cnotmatch '^[A-Za-z0-9_.-]+$' -or $item.Length -gt 25000000) {throw 'Unexpected interpreter file.'}
        Confirm-Protected $item
        $stream=[IO.File]::Open($item.FullName,'Open','Read','Read')
        $script:EmbedLocks+=$stream
        $lines+=$item.Name+':'+(Get-FileHash -InputStream $stream -Algorithm SHA256).Hash
    }
    [Array]::Sort($lines,[StringComparer]::Ordinal)
    $tree=[Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::ASCII.GetBytes(($lines -join '|')))
    if ([BitConverter]::ToString($tree).Replace('-','') -cne $pin.tree) {throw 'Private interpreter digest mismatch.'}
    foreach ($item in @('python.exe',('python'+$abi+'.dll'),'python3.dll')) {
        $sig=Get-AuthenticodeSignature -LiteralPath ($dir+'\'+$item)
        if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.GetNameInfo('SimpleName',$false) -cne 'Python Software Foundation') {throw 'Invalid PSF signature.'}
    }
}
function Find-OmniEmbed([string]$abi) {
    if ($elevated -or !$local -or !(Test-OmniRoot $local)) {throw 'Use a standard account.'}
    $permitUser=$true
    $pin=Get-OmniEmbedPin $abi
    $base=$local
    foreach ($child in @('OmniRuntime','hosts',('psf-'+$pin.release+'-win-x64'))) {
        $base=Find-OmniEmbedFolder $base $child
        if (!$base) {return $null}
    }
    $dir=Find-OmniEmbedFolder $base ('Python'+$abi)
    if (!$dir) {return $null}
    Confirm-OmniEmbed $dir $abi $pin
    $exe=$dir+'\python.exe'
    $version=$pin.release.Replace('.',',')
    $probe='import sys,ssl,sqlite3,ctypes,zipfile,sysconfig;sys.exit(0 if sys.version_info[:3]==('+$version+') and sys.implementation.name==''cpython'' and sys.maxsize>2**32 and not sysconfig.get_config_var(''Py_GIL_DISABLED'') and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and sys.prefix==sys.base_prefix else 1)'
    & $exe -ISB -X utf8 -c $probe
    if ($LASTEXITCODE -ne 0) {throw 'Private interpreter self-test failed.'}
    $script:SelectedAbi=$abi
    return $exe
}
function Find-OmniReleaseHost([string]$abi) {
    if ($abi -cne '312' -or $elevated -or !$local) {return $null}
    $permitUser=$true
    $base=Find-OmniEmbedFolder $local 'OmniRuntime'
    if (!$base) {return $null}
    $dir=Find-OmniEmbedFolder $base 'host-cpython-3.12.10-windows-x64-4acbed6dd1c7'
    if (!$dir) {return $null}
    Confirm-OmniEmbed $dir $abi (Get-OmniEmbedPin $abi)
    $exe=$dir+'\python.exe'
    & $exe -ISB -X utf8 -c 'import sys,ssl,sqlite3,ctypes;sys.exit(0 if sys.version_info[:3]==(3,12,10) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode else 1)'
    if ($LASTEXITCODE -ne 0) {throw 'Runtime bundled interpreter unavailable.'}
    $script:SelectedAbi=$abi
    return $exe
}
function Find-OmniPython {
    if (![Environment]::Is64BitProcess) {exit 21}
    $hint=$env:OMNI_WAVE_INTERPRETER
    $wanted=$env:OMNI_WAVE_ABI
    if ($hint -or $wanted) {
        if (!$hint -or $wanted -notin @('312','313')) {exit 30}
        try {
            if (!(Test-OmniRoot $hint) -or [IO.Path]::GetFileName($hint) -ine 'python.exe') {exit 30}
        } catch {exit 30}
    }
    $found=20
    $best=0
    $env:windir=$env:SystemRoot
    $env:SystemDrive=[IO.Path]::GetPathRoot($env:SystemRoot).TrimEnd('\')
    try {
        $local=[Environment]::GetFolderPath('LocalApplicationData','DoNotVerify')
        if (!(Test-OmniRoot $local) -or ![IO.Directory]::Exists($local)) {exit 36}
        $env:LOCALAPPDATA=$local
    } catch {exit 36}
    $programs=$null
    try {
        $cv=[Microsoft.Win32.Registry]::LocalMachine.OpenSubKey('SOFTWARE\Microsoft\Windows\CurrentVersion')
        try {$machine=[string]$cv.GetValue('ProgramFilesDir')} finally {if ($cv) {$cv.Close()}}
        $known=[Environment]::GetFolderPath('ProgramFiles','DoNotVerify')
        if ((Test-OmniRoot $machine) -and (!$known -or [string]::Equals($known,$machine,[StringComparison]::OrdinalIgnoreCase))) {
            $programs=$machine
            $env:ProgramFiles=$programs
            $env:ProgramW6432=$programs
        }
    } catch {$programs=$null}
    $me=[Security.Principal.WindowsIdentity]::GetCurrent()
    $userSid=$me.User.Value
    $principal=New-Object Security.Principal.WindowsPrincipal($me)
    $elevated=$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    $order=@('313','312')
    if ($env:OMNI_SIGNED_ABI -in @('312','313')) {$order=@($env:OMNI_SIGNED_ABI)}
    if (!$hint -and $env:OMNI_SIGNED_ABI -eq '312') {
        $bundled=Find-OmniReleaseHost '312'
        if ($bundled) {return $bundled}
        if ((Get-Content -LiteralPath (Join-Path $local 'OmniRuntime\api-1.json') -Raw | ConvertFrom-Json).schema -ceq 'omni.runtime.binding/2') {throw 'Missing official bundled interpreter.'}
    }
    if ($hint) {
        if ($wanted -notin $order) {exit 28}
        $order=@($wanted)
    }
    foreach ($abi in $order) {
        $minor=$abi.Substring(1)
        foreach ($hive in @('LocalMachine','CurrentUser')) {
            $registry=$null
            $core=$null
            try {
                $registry=[Microsoft.Win32.RegistryKey]::OpenBaseKey($hive,'Registry64')
                $core=$registry.OpenSubKey('SOFTWARE\Python\PythonCore')
                if (!$core) {continue}
                $keys=$core.GetSubKeyNames()
                foreach ($tag in $keys) {
                    if ($tag -notin @(('3.'+$minor),('3.'+$minor+'-64'))) {
                        if ($found -eq 20 -and $tag -match '^3[.]([0-9]+)') {
                            if ([int]$Matches[1] -lt 12) {$found=22} else {$found=21}
                        }
                        continue
                    }
                    $k=$null
                    $stage=1
                    $failCode=32
                    try {
                        $k=$core.OpenSubKey(($tag+'\InstallPath'))
                        if (!$k) {throw 'key'}
                        $value=$k.GetValue('')
                        if ($value -isnot [string] -or !$value) {throw 'directory'}
                        $dir=$value.TrimEnd('\')
                        $exe=$dir+'\python.exe'
                        $stage=2
                        $failCode=39
                        if ($hint -and ![string]::Equals($hint,$exe,[StringComparison]::OrdinalIgnoreCase)) {throw 'hint'}
                        $stage=3
                        $failCode=33
                        $declared=$k.GetValue('ExecutablePath',$exe)
                        if ($declared -isnot [string] -or ![string]::Equals($declared,$exe,[StringComparison]::OrdinalIgnoreCase)) {throw 'exe'}
                        $permitUser=($hive -eq 'CurrentUser')
                        if ($permitUser) {
                            $failCode=35
                            if (!$local -or $elevated) {throw 'privilege'}
                            $parent=$local+'\Programs\Python'
                        } else {
                            $failCode=37
                            if (!$programs) {throw 'system'}
                            $parent=$programs
                        }
                        $failCode=38
                        $expected=$parent+'\Python'+$abi
                        if (![string]::Equals($dir,$expected,[StringComparison]::OrdinalIgnoreCase) -and
                            ![string]::Equals($dir,($expected+'-64'),[StringComparison]::OrdinalIgnoreCase)) {throw 'path'}
                        $stage=4
                        $failCode=34
                        if (![IO.File]::Exists($exe)) {throw 'missing'}
                        $stage=5
                        $failCode=26
                        if ($permitUser) {
                            foreach ($ancestor in @($local,($local+'\Programs'),$parent)) {Confirm-Protected ([IO.DirectoryInfo]$ancestor)}
                        }
                        Confirm-Protected ([IO.DirectoryInfo]$dir)
                        foreach ($item in ([IO.DirectoryInfo]$dir).EnumerateFiles()) {
                            if ($item.Name -match '[.]_pth$|^pyvenv[.]cfg$|[.]zip$|[.]pyc?$|[.]pyd$') {throw 'override'}
                            Confirm-Protected $item
                        }
                        if ([IO.File]::Exists($parent+'\pyvenv.cfg')) {throw 'venv'}
                        $stage=6
                        $failCode=27
                        foreach ($part in @('python.exe',('python'+$abi+'.dll'),'python3.dll')) {
                            $path=$dir+'\'+$part
                            $sig=Get-AuthenticodeSignature -LiteralPath $path
                            if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.GetNameInfo('SimpleName',$false) -cne 'Python Software Foundation') {throw 'signer'}
                            $reader=New-Object IO.BinaryReader([IO.File]::OpenRead($path))
                            try {
                                $reader.BaseStream.Position=60
                                $reader.BaseStream.Position=$reader.ReadUInt32()
                                if ($reader.ReadUInt32() -ne 17744 -or $reader.ReadUInt16() -ne 34404) {$failCode=21;throw 'architecture'}
                            } finally {$reader.Dispose()}
                        }
                        $failCode=26
                        Confirm-Library ([IO.DirectoryInfo]($dir+'\DLLs'))
                        Confirm-Library ([IO.DirectoryInfo]($dir+'\Lib'))
                        $stage=7
                        $failCode=29
                        $cache=New-Item -ItemType Directory -Path ([IO.Path]::Combine([IO.Path]::GetTempPath(),[guid]::NewGuid().ToString()))
                        try {
                            $probe='import sys,ssl,struct,json,ctypes,hashlib,zipfile,sysconfig;sys.exit(0 if sys.implementation.name==''cpython'' and sys.version_info[:2]==(3,'+$minor+') and sys.maxsize>2**32 and not sysconfig.get_config_var(''Py_GIL_DISABLED'') and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and sys.pycache_prefix and sys.prefix==sys.base_prefix else 1)'
                            & $exe -ISB -X ('pycache_prefix='+$cache.FullName) -c $probe
                            if ($LASTEXITCODE -ne 0) {throw 'probe'}
                            $script:SelectedAbi=$abi
                            return $exe
                        } finally {[IO.Directory]::Delete($cache.FullName)}
                    } catch {
                        if ($stage -gt $best) {$found=$failCode; $best=$stage}
                    }
                    finally {if ($k) {$k.Close()}}
                }
            } catch {if ($found -le 22) {$found=23}}
            finally {if ($core) {$core.Close()}; if ($registry) {$registry.Close()}}
        }
    }
    if ($hint -and !$best -and $found -in @(20,21,22)) {$found=31}
    # Never substitute an interpreter for an invalid registration, ACL or signer.
    if (!$hint -and !$best -and $found -in @(20,21,22) -and !$elevated) {
        foreach ($abi in $order) {
            $privateExe=Find-OmniEmbed $abi
            if ($privateExe) {return $privateExe}
        }
    }
    exit $found
}

[Console]::WriteLine((Find-OmniPython))
"""
_ERRORS={20: '未找到可信解释器。确认准备组件后可自动获取私有环境。', 21: 'Python 版本或架构不兼容。此版支持 Windows x64 的 Python 3.12 和 3.13。', 22: '已有 Python 版本较低，请将它升级至 64 位 3.12 或 3.13。', 23: '无法读取 Python 安装信息。请从普通用户账户重试。', 25: '未找到匹配的 Python 程序。请确认使用当前账户，且安装路径未变更。', 26: 'Python 目录权限或文件布局异常，已保留现有安装。', 27: '无法确认 Python 官方发行者或文件完整性。请检查现有安装。', 28: '已安装的设备组件版本不匹配或已损坏。已保留原有文件。', 29: 'Python 自检失败。请检查现有安装能否加载标准库。', 30: '启动方提供的 Python 路径与版本不完整。请重新打开应用。', 31: '未找到应用当前使用的 Python 登记。请在同一 Windows 账户重试。', 32: '未能读取已登记的 Python 安装目录。请核对当前账户和安装记录。', 33: '登记的 Python 启动程序与安装目录不一致。请检查现有安装。', 34: '已登记的 Python 程序无法访问。请核对文件和当前账户权限。', 35: '请使用普通权限打开应用。请勿以管理员身份启动。', 36: '无法确认当前账户的应用目录。请在同一 Windows 账户重试。', 37: '无法确认当前系统的程序目录。请检查 Windows 目录权限。', 38: 'Python 安装目录不符合当前账户和版本的要求。请核对现有安装。', 39: '应用使用的 Python 与登记路径不一致。请重新打开应用后再试。'}
def _system_directory():
    if sys.platform!='win32':raise RuntimeError(_ERRORS[21])
    path=ctypes.create_unicode_buffer(32768)
    if not 0<ctypes.windll.kernel32.GetSystemDirectoryW(path,len(path))<len(path):
        raise RuntimeError(_ERRORS[23])
    return Path(path.value)

def windows_environment(system,interpreter=None):
    # Keep Windows known-folder expansion consistent with Explorer. Never
    # forward PATH search entries, Python variables, proxy credentials or PS modules.
    names=('LOCALAPPDATA','APPDATA','USERPROFILE','TEMP','TMP','PROGRAMDATA',
           'PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','PUBLIC',
           'HOMEDRIVE','HOMEPATH','ALLUSERSPROFILE','COMMONPROGRAMFILES',
           'COMMONPROGRAMFILES(X86)','COMMONPROGRAMW6432','USERNAME','USERDOMAIN',
           'COMPUTERNAME','USERDOMAIN_ROAMINGPROFILE','OS','PROCESSOR_ARCHITECTURE',
           'PROCESSOR_IDENTIFIER','NUMBER_OF_PROCESSORS','LOGONSERVER')
    env={key:os.environ[key] for key in names if key in os.environ}
    env.update(SystemRoot=str(system.parent),WINDIR=str(system.parent),
               SystemDrive=system.drive,PATH=str(system),PATHEXT='.COM;.EXE;.BAT;.CMD',
               ComSpec=str(system/'cmd.exe'),PSModulePath=str(system/'WindowsPowerShell/v1.0/Modules'))
    if interpreter is not None:
        exe=Path(interpreter)
        abi=exe.parent.name.lower().removesuffix('-64')
        if abi=='host-cpython-3.12.10-windows-x64-4acbed6dd1c7':abi='python312'
        if (not exe.is_absolute() or exe.name.lower()!='python.exe' or
            abi not in ('python312','python313') or not exe.is_file()):
            raise RuntimeError(_ERRORS[30])
        if exe.parent.name.lower().startswith('host-cpython-'):env['OMNI_SIGNED_ABI']='312'
        else:env.update(OMNI_WAVE_INTERPRETER=str(exe),OMNI_WAVE_ABI=abi[6:])
    return env

def discover_python(abi=None):
    system=_system_directory()
    ps=system/'WindowsPowerShell/v1.0/powershell.exe'
    env=windows_environment(system)
    if abi is not None:
        if abi not in ('312','313'):raise ValueError('设备组件 ABI 无效')
        env['OMNI_SIGNED_ABI']=abi
    try:
        p=subprocess.run([str(ps),'-NoLogo','-NoProfile','-NonInteractive','-Command',_PROBE],
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),cwd=system,env=env,
            capture_output=True,timeout=90)
        if p.returncode:raise RuntimeError(_ERRORS.get(p.returncode,_ERRORS[23]))
        items=p.stdout.decode('utf-8-sig').splitlines()
        if len(items)!=1:raise RuntimeError(_ERRORS[23])
        exe=Path(items[0])
        if not exe.is_absolute() or exe.name.lower()!='python.exe' or exe.parent.name.lower() not in {'python312','python312-64','python313','python313-64','host-cpython-3.12.10-windows-x64-4acbed6dd1c7'} or not exe.is_file():
            raise RuntimeError(_ERRORS[23])
        return exe
    except (OSError,subprocess.SubprocessError,UnicodeError) as exc:
        raise RuntimeError('无法完成系统 Python 验证，请检查访问权限或稍后重试。') from exc

def isolated_args(exe,cache):
    exe,cache=Path(exe),Path(cache)
    if (not exe.is_absolute() or not cache.is_absolute() or cache.is_symlink() or
        getattr(cache.lstat(),'st_file_attributes',0)&0x400 or not cache.is_dir() or any(cache.iterdir())):
        raise ValueError('需要空白的安全缓存目录。')
    return [str(exe),'-ISB','-X','pycache_prefix='+str(cache)]
