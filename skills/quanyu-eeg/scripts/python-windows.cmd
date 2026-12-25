@echo off
setlocal DisableDelayedExpansion
set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "DEST=%LOCALAPPDATA%\OmniSkill\python-3.13.17-x64"
set "BUNDLE=python-3.13.17-embed-amd64.zip"
set "SHA=9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"
set "MEDIA=%~dp0%BUNDLE%"
if not defined LOCALAPPDATA exit /b 2
if /i "%~1"=="check" goto probe
if /i "%~1"=="install-confirmed" goto probe
echo Usage: python-windows.cmd check ^| install-confirmed
exit /b 2
:probe
rem Search executable paths without launching Store aliases or auto-installing via py.
"%PS%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $env:PYLAUNCHER_ALLOW_INSTALL=$null; $env:PYLAUNCHER_ALWAYS_INSTALL=$null; $paths=@($env:OMNI_PYTHON,($env:DEST+'\python.exe')); $paths+=@(Get-ChildItem -LiteralPath ($env:LOCALAPPDATA+'\Programs\Python') -Directory -ErrorAction SilentlyContinue | Where-Object {$_.Name -match '^Python3[0-9]{1,2}$'} | Sort-Object {[int]$_.Name.Substring(6)} -Descending | ForEach-Object {Join-Path $_.FullName 'python.exe'}); foreach($n in 'python.exe','python3.exe','py.exe'){ $paths+=@(Get-Command $n -CommandType Application -All -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source) }; foreach($p in $paths){ if(!$p -or ![IO.Path]::IsPathRooted($p) -or $p -match '\\WindowsApps\\' -or !(Test-Path -LiteralPath $p -PathType Leaf) -or (Split-Path $p -Parent) -eq $PWD.Path){continue}; $a=@('-IB','-X','utf8','-c','import sys,sqlite3;sys.exit(1) if sys.version_info[:2] < (3,9) or sys.version_info.major != 3 else print(sys.executable)'); if((Split-Path $p -Leaf) -eq 'py.exe'){$a=@('-3')+$a}; $result= & $p @a; if($LASTEXITCODE -eq 0 -and $result -and (Test-Path -LiteralPath $result -PathType Leaf)){Write-Output $result; exit 0} }; exit 3"
if not errorlevel 1 exit /b 0
if not "%errorlevel%"=="3" exit /b 2
if /i "%~1"=="check" (
  echo awaiting_consent: Python 3.9+ required. Offer local Python 3.13.17 from python.org in "%DEST%" before suggesting browser-only mode.
  exit /b 3
)
"%PS%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if(($env:PROCESSOR_ARCHITEW6432 -ne 'AMD64') -and ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64')){throw 'Requires Windows x64. Use the matching Python installer from python.org.'}; $dest=$env:DEST; if(Test-Path -LiteralPath $dest){throw 'Incomplete installation. Preserve it for repair.'}; $tmp=Join-Path (Split-Path $dest) ([guid]::NewGuid().ToString()); [void][IO.Directory]::CreateDirectory($tmp); try { $zip=Join-Path $tmp 'python.zip'; if(Test-Path -LiteralPath $env:MEDIA){Copy-Item -LiteralPath $env:MEDIA -Destination $zip}else{ $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri ('https://www.python.org/ftp/python/3.13.17/'+$env:BUNDLE) -OutFile $zip -TimeoutSec 120 }; if((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $env:SHA){throw 'Python archive checksum mismatch'}; $stage=Join-Path $tmp 'stage'; Expand-Archive -LiteralPath $zip -DestinationPath $stage; & (Join-Path $stage 'python.exe') -IB -X utf8 -c 'import sys,sqlite3,ssl;sys.exit(sys.version_info[:3]!=(3,13,17))'; if($LASTEXITCODE -ne 0){throw 'Python self-test failed'}; [IO.Directory]::Move($stage,$dest); Write-Output (Join-Path $dest 'python.exe') } finally {Remove-Item -LiteralPath $tmp -Recurse -Force}"
if errorlevel 1 exit /b 2
exit /b 0
