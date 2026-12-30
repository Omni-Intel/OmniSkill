param([switch]$InstallConfirmed,[switch]$PrintInterpreter)
if ($InstallConfirmed -and $PrintInterpreter) {throw 'Interpreter lookup cannot install components.'}
$ErrorActionPreference = 'Stop'
if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'Windows x64 required' }
$ErrorActionPreference='Stop'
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
function Find-OmniEmbedFolder([string]$base,[string]$child,[bool]$create) {
    $parent=[IO.DirectoryInfo]$base
    Confirm-Protected $parent
    $entries=$parent.GetFileSystemInfos($child)
    if (!$entries.Length) {
        if (!$create) {return $null}
        $folder=$parent.CreateSubdirectory($child)
    } else {
        if ($entries.Length -ne 1 -or $entries[0] -isnot [IO.DirectoryInfo]) {throw 'Invalid private folder.'}
        $folder=$entries[0]
    }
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
function Find-OmniEmbed([string]$abi,[bool]$create) {
    if ($elevated -or !$local -or !(Test-OmniRoot $local)) {throw 'Use a standard account.'}
    $permitUser=$true
    $pin=Get-OmniEmbedPin $abi
    $base=$local
    foreach ($child in @('OmniRuntime','hosts',('psf-'+$pin.release+'-win-x64'))) {
        $base=Find-OmniEmbedFolder $base $child $create
        if (!$base) {return $null}
    }
    $dir=Find-OmniEmbedFolder $base ('Python'+$abi) $false
    if (!$dir) {
        return $null
    }
    Confirm-OmniEmbed $dir $abi $pin
    $exe=$dir+'\python.exe'
    $version=$pin.release.Replace('.',',')
    $probe='import sys,ssl,sqlite3,ctypes,zipfile,sysconfig;sys.exit(0 if sys.version_info[:3]==('+$version+') and sys.implementation.name==''cpython'' and sys.maxsize>2**32 and not sysconfig.get_config_var(''Py_GIL_DISABLED'') and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and sys.prefix==sys.base_prefix else 1)'
    & $exe -ISB -X utf8 -c $probe
    if ($LASTEXITCODE -ne 0) {throw 'Private interpreter self-test failed.'}
    $script:SelectedAbi=$abi
    return $exe
}
function Get-OmniRuntimeAbi {
    $permitUser=$true
    $root=Find-OmniEmbedFolder $local 'OmniRuntime' $false
    if (!$root) {return $null}
    $folder=[IO.DirectoryInfo]$root
    $records=$folder.GetFileSystemInfos('api-1.json')
    if (!$records.Length) {return $null}
    if ($records.Length -ne 1 -or $records[0] -isnot [IO.FileInfo] -or $records[0].Length -le 0 -or $records[0].Length -gt 4096) {throw 'Invalid Runtime receipt.'}
    Confirm-Protected $records[0]
    $doc=[Text.Encoding]::UTF8.GetString([IO.File]::ReadAllBytes($records[0].FullName))|ConvertFrom-Json
    if ($doc.schema -cnotin @('omni.runtime.binding/1','omni.runtime.binding/2') -or $doc.api -cne '1.0' -or $doc.platform -cne 'Windows' -or
        $doc.abi -isnot [string] -or $doc.abi -cnotin @('312','313') -or $doc.version -cnotmatch '^[0-9]{1,8}([.][0-9]{1,8}){3}$' -or
        $doc.manifest -cnotmatch '^[a-f0-9]{64}$' -or $doc.relay -cnotmatch '^[a-f0-9]{64}$') {throw 'Unsupported Runtime receipt.'}
    return $doc.abi
}
function Find-OmniReleaseHost([string]$abi) {
    if ($abi -cne '312' -or $elevated -or !$local) {return $null}
    $permitUser=$true
    $base=Find-OmniEmbedFolder $local 'OmniRuntime' $false
    if (!$base) {return $null}
    $dir=Find-OmniEmbedFolder $base 'host-cpython-3.12.10-windows-x64-4acbed6dd1c7' $false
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
    if (!$elevated -and !(Get-OmniRuntimeAbi)) {
        if (!$InstallConfirmed -or $PrintInterpreter) {throw 'MISSING · Confirm automatic installation of official Runtime; no separate Python is required.'}
        . (Join-Path $PSScriptRoot 'runtime-release-windows.ps1')
        Install-OmniOfficialRuntime $local
    }
    $order=@('313','312')
    $runtimeAbi=Get-OmniRuntimeAbi
    if ($runtimeAbi) {$order=@($runtimeAbi)}
    if ($runtimeAbi -and !$hint) {
        $bundled=Find-OmniReleaseHost $runtimeAbi
        if ($bundled) {return $bundled}
        if ($runtimeAbi -ceq '312' -and ((Get-Content -LiteralPath (Join-Path $local 'OmniRuntime\api-1.json') -Raw | ConvertFrom-Json).schema -ceq 'omni.runtime.binding/2')) {throw 'Missing official bundled interpreter.'}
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
            $privateExe=Find-OmniEmbed $abi $false
            if ($privateExe) {return $privateExe}
        }
        if ($InstallConfirmed -and !$PrintInterpreter) {throw 'Runtime installer did not supply a compatible verified interpreter.'}
        throw 'Private interpreter missing. Confirm automatic component preparation before continuing.'
    }
    switch ($found) {
        20 {throw 'Registered Python not found. Requires official Windows x64 Python 3.12 or 3.13.'}
        21 {throw 'Incompatible Python version or architecture. Requires Windows x64 Python 3.12 or 3.13.'}
        22 {throw 'Older Python detected. Upgrade to Windows x64 Python 3.12 or 3.13.'}
        30 {throw 'Python validation blocked at stage 30.'}
        31 {throw 'Python validation blocked at stage 31.'}
        32 {throw 'Python validation blocked at stage 32.'}
        33 {throw 'Python validation blocked at stage 33.'}
        34 {throw 'Python validation blocked at stage 34.'}
        35 {throw 'Python validation blocked at stage 35.'}
        36 {throw 'Python validation blocked at stage 36.'}
        37 {throw 'Python validation blocked at stage 37.'}
        38 {throw 'Python validation blocked at stage 38.'}
        39 {throw 'Python validation blocked at stage 39.'}
        25 {throw 'Check the selected Python interpreter location.'}
        26 {throw 'Unexpected permissions or Python layout.'}
        27 {throw 'Could not verify Python Software Foundation binaries.'}
        28 {throw 'The installed Runtime does not match either approved version.'}
        29 {throw 'Python could not load the standard library.'}
        default {throw 'Unable to check the registered Python installation.'}
    }
}

try {
    $python=Find-OmniPython
    if ($PrintInterpreter) {
        Write-Output $python
    } else {
        $cache=New-Item -ItemType Directory -Path ([IO.Path]::Combine([IO.Path]::GetTempPath(),[guid]::NewGuid().ToString()))
        try {
            $params=@('runtime','setup')
            if ($InstallConfirmed) { $params+='--confirm' }
            & $python -ISB -X utf8 -X ('pycache_prefix='+$cache.FullName) "$PSScriptRoot\brain" @params
            if ($LASTEXITCODE -ne 0) {throw 'Shared component setup or health check failed.'}
        } finally {[IO.Directory]::Delete($cache.FullName)}
    }
} finally {
    foreach ($lock in $script:EmbedLocks) {$lock.Dispose()}
    $script:EmbedLocks=@()
}
