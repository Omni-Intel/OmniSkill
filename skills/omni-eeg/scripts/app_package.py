"""Build local application artifacts from an explicit project file list."""
from pathlib import Path
import argparse, ast, json, os, plistlib, re, shutil, subprocess, tempfile, zipfile

ROOT=Path(__file__).parent.resolve()


def app_files(a,dest):
    from preview_host import ASSETS
    dest.mkdir(parents=True)
    if a.entry.lower() in ASSETS or a.html.lower() in ASSETS:
        raise ValueError('文件名与共享适配器冲突')
    if a.entry.lower() in {'python_host.py','runtime_client.py','runtime_home.py','eeg_input.py','runtime_latest.py','runtime_loader.py','runtime_fetch.py','runtime_probe.py','runtime_link.py','runtime_link.pyc'}:
        raise ValueError('入口文件与受信适配器同名，请使用其他名称')
    for name in [a.entry,a.html]:
        source=a.project/name
        if not source.is_file() or source.is_symlink() or source.parent.resolve()!=a.project.resolve():
            raise ValueError('只接受项目根目录内的入口文件')
        shutil.copyfile(source,dest/name)
    builtin=a.project/'builtin'
    if builtin.is_dir() and not builtin.is_symlink():
        import app_v3
        (dest/'builtin').mkdir()
        for path in builtin.glob('*.omniapp'):
            doc=app_v3.verify(path)
            digest=app_v3.sha256(path)
            target=dest/'builtin'/path.name
            with app_v3._open(path) as source,target.open('xb') as out:
                shutil.copyfileobj(source,out,app_v3.BLOCK)
            if app_v3.verify(target)!=doc or app_v3.sha256(target)!=digest:
                raise ValueError('内置作品已变更，请重新核验。')
    import eeg_input
    spec=a.project/'eeg-input.json'
    if spec.exists() or spec.is_symlink() or 'eeg_input' in (a.project/a.entry).read_text(encoding='utf8'):
        eeg_input.load(spec)
        shutil.copyfile(spec,dest/spec.name)
    for name in ['runtime_client.py','runtime_home.py','eeg_input.py','shared_device.py','linked_view.py']:
        shutil.copyfile(ROOT/name,dest/name)
    if (a.project/'control.json').exists() or 'runtime_control import' in (a.project/a.entry).read_text(encoding='utf8'):
        from runtime_control import declaration
        path=a.project/'control.json'
        if not path.is_file() or path.is_symlink():
            raise ValueError('缺少控制声明')
        controls=json.loads(path.read_text(encoding='utf8'))
        if not controls or any(declaration(v['kind'])!=v for v in controls.values()):
            raise ValueError('控制声明无效')
        shutil.copyfile(path,dest/'control.json')
        from preview_host import ENTRY
        if ((a.entry,a.html)!=('runtime_app.py','runtime_app.html')
                or (dest/a.entry).read_text(encoding='utf-8')!=ENTRY):
            raise ValueError('控制工程必须使用共享 API 的标准入口')
        for asset in ASSETS:shutil.copyfile(ROOT/asset,dest/asset)
    (dest/'app-id.txt').write_text(a.app_id,encoding='ascii')
    (dest/'app-name.txt').write_text(a.name,encoding='utf8')
    for name in ('runtime_loader.py','runtime_latest.py','runtime_fetch.py','runtime_probe.py','python_host.py'):
        shutil.copyfile(ROOT/name,dest/name)
    # Isolate verification from project modules and never provision during launch.
    (dest.parent/'Start.py').write_text("""import sys
if (sys.implementation.name!='cpython' or sys.version_info[:2] not in ([(3,12),(3,13)] if sys.platform=="win32" else [(3,12)]) or
    not sys.flags.isolated or not sys.flags.no_site or not sys.dont_write_bytecode or not sys.pycache_prefix):
    raise SystemExit(21)
from pathlib import Path
import runpy
app=Path(__file__).resolve().parent/'app'
sys.path.append(str(app))
try:
    import runtime_loader
    shared,_=runtime_loader.ensure(install=False)
    if sys.version_info[:2]!=runtime_loader.expected_abi(shared):raise SystemExit(21)
except (OSError,ValueError,RuntimeError,ImportError) as exc:
    print(str(exc),file=sys.stderr)
    raise SystemExit(24)
sys.path.insert(0,str(app))
sys.path.append(str(shared))
runpy.run_path(str(app/"""+repr(a.entry)+"""),run_name='__main__')
""",encoding='utf8')


def windows(a,tmp):
    root=tmp/'payload'
    app_files(a,root/'app')
    # Generate an ordinary script file subject to Windows execution policy.
    # Keep the discovery implementation identical to the verified Skill host.
    module=ast.parse((ROOT/'python_host.py').read_text(encoding='utf8'))
    probe=next(ast.literal_eval(x.value) for x in module.body if isinstance(x,ast.Assign)
               and any(isinstance(t,ast.Name) and t.id=='_PROBE' for t in x.targets))
    body,marker,_=probe.partition('[Console]::WriteLine((Find-OmniPython))')
    if not marker or 'function Find-OmniPython' not in body:
        raise ValueError('缺少受信的 Windows Python 检查')
    (root/'Launch.ps1').write_text(body+r"""
$exe=Find-OmniPython
$cache=New-Item -ItemType Directory -Path ([IO.Path]::Combine([IO.Path]::GetTempPath(),[guid]::NewGuid().ToString()))
try {
    & $exe -ISB -X utf8 -X ('pycache_prefix='+$cache.FullName) (Join-Path $PSScriptRoot 'Start.py')
    exit $LASTEXITCODE
} finally {[IO.Directory]::Delete($cache.FullName)}
""",encoding='utf-8-sig')
    (root/'Start.cmd').write_bytes(('@echo off\r\nsetlocal\r\ncd /d "%~dp0" || exit /b 1\r\n'
        '"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -NonInteractive -File "%~dp0Launch.ps1"\r\n'
        'set "result=%errorlevel%"\r\nif "%result%"=="0" exit /b 0\r\n'
        'if "%result%"=="20" echo Registered Python not found. This build needs Windows x64 Python 3.12 or 3.13.\r\n'
        'if "%result%"=="21" echo Incompatible Python version or architecture. Requires Windows x64 Python 3.12 or 3.13.\r\n'
        'if "%result%"=="22" echo Upgrade your existing Python to Windows x64 Python 3.12 or 3.13.\r\n'
        'if "%result%"=="23" echo Check Python permissions and the official system installation signature.\r\n'
        'if "%result%"=="24" echo Verify the shared OmniRuntime installation before opening this app.\r\n'
        'if "%result%"=="25" echo Python registration or directory is incomplete.\r\n'
        'if "%result%"=="26" echo Unsupported file layout or permissions.\r\n'
        'if "%result%"=="27" echo Cannot verify the Python publisher.\r\n'
        'if "%result%"=="28" echo Installed component has a different manifest.\r\n'
        'if "%result%"=="29" echo Python standard library check failed.\r\n'
        'pause\r\nexit /b %result%\r\n').encode('ascii'))
    if a.portable:
        if a.entry!='runtime_app.py':
            raise ValueError('便携版使用标准入口 runtime_app.py')
        with zipfile.ZipFile(a.out,'x',zipfile.ZIP_DEFLATED) as z:
            for item in root.rglob('*'):
                if item.is_file():z.write(item,item.relative_to(root).as_posix())
        return
    n=a.name
    script=r'''Unicode True
!include "MUI2.nsh"
!include "x64.nsh"
Name "@NAME@"
OutFile "OmniAppLocal.exe"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\OmniApps\@ID@"
SetCompressor /SOLID lzma
!define MUI_WELCOMEPAGE_TEXT "仅为当前用户安装 @NAME@。需要已有的受信 Python 3.12 或 3.13 和共享设备组件。$\r$\n$\r$\n启动后点击设置，核对设备后点击「连接并采集」。请在设备页核对应用并允许本次读取。"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
Function .onInit
 ${IfNot} ${RunningX64}
  MessageBox MB_OK "需要 Windows x64 系统。"
  Abort
 ${EndIf}
FunctionEnd
Function LaunchApp
 ExecShell "open" "$DESKTOP\@NAME@.lnk"
FunctionEnd
Section
 SetOutPath "$INSTDIR"
 File /r "payload\*"
 WriteUninstaller "$INSTDIR\Uninstall.exe"
 CreateShortcut "$DESKTOP\@NAME@.lnk" "$INSTDIR\Start.cmd"
 CreateShortcut "$SMPROGRAMS\@NAME@.lnk" "$INSTDIR\Start.cmd"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Omni-@ID@" "DisplayName" "@NAME@"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Omni-@ID@" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
 Delete "$DESKTOP\@NAME@.lnk"
 Delete "$SMPROGRAMS\@NAME@.lnk"
 DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Omni-@ID@"
@REMOVE@
 Delete "$INSTDIR\Uninstall.exe"
 RMDir "$INSTDIR"
SectionEnd
'''
    remove=[]
    for f in sorted(root.rglob('*'),key=lambda x:len(x.parts),reverse=True):
        path=str(f.relative_to(root)).replace('/','\\')
        remove.append((' RMDir ' if f.is_dir() else ' Delete ')+'"$INSTDIR\\'+path+'"')
    (tmp/'install.nsi').write_text(script.replace('@ID@',a.app_id).replace('@NAME@',n).replace('@ENTRY@',a.entry).replace('@REMOVE@','\n'.join(remove)),encoding='utf-8-sig')
    subprocess.run([a.makensis,'-V2','install.nsi'],cwd=tmp,check=True)
    shutil.copyfile(tmp/'OmniAppLocal.exe',a.out)


def mac(a,tmp):
    app=tmp/(a.name+'.app')
    c=app/'Contents'
    res=c/'Resources'
    app_files(a,res/'app')
    (c/'MacOS').mkdir()
    (c/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleName=a.name,CFBundleDisplayName=a.name,
        CFBundleIdentifier=a.app_id,OmniEntry=a.entry,LSMinimumSystemVersion='12.0',
        NSAppTransportSecurity=dict(NSAllowsLocalNetworking=True),
        CFBundleExecutable='OmniLauncher',CFBundleVersion='1',CFBundleShortVersionString='1.0',
        CFBundlePackageType='APPL',NSBluetoothAlwaysUsageDescription='仅在选择蓝牙真机后，查找和连接你指定的八导设备。')))
    subprocess.run(['clang','-arch','arm64','-mmacosx-version-min=12.0','-fobjc-arc',
                    '-framework','Cocoa','-framework','WebKit',ROOT/'mac_webview.m',
                    '-o',c/'MacOS/OmniLauncher'],check=True)
    subprocess.run(['codesign','-fs','-','--deep',app],check=True)
    subprocess.run(['codesign','--verify','--deep','--strict',app],check=True)
    subprocess.run(['ditto','-c','-k','--keepParent',app,a.out],check=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('target',choices=['windows','mac'])
    p.add_argument('--project',type=Path,required=True)
    p.add_argument('--name')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--entry',default='runtime_app.py')
    p.add_argument('--html',default='runtime_app.html')
    p.add_argument('--portable',action='store_true')
    p.add_argument('--kit',type=Path)
    p.add_argument('--makensis',default='makensis')
    p.add_argument('--python',type=Path)
    p.add_argument('--site',type=Path)
    a=p.parse_args()
    if not re.fullmatch(r'[\w-]+\.py',a.entry) or not re.fullmatch(r'[\w-]+\.html',a.html):
        p.error('请检查应用名称与入口文件名')
    # Accept legacy flags without reading or bundling any interpreter or packages.
    if a.out.exists():p.error('请使用新输出文件')
    import sys
    sys.path.insert(0,str(ROOT))
    from app_profile import profile
    a.name,a.app_id=profile(a.project,a.name)
    with tempfile.TemporaryDirectory() as d:
        (windows if a.target=='windows' else mac)(a,Path(d))


if __name__=='__main__':
    main()
