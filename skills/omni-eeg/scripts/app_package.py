"""Build local application artifacts from an explicit project file list."""
from pathlib import Path
import argparse, hashlib, json, os, plistlib, re, shutil, subprocess, tempfile, zipfile

WIN={
'python-3.12.10-embed-amd64.zip':'4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3',
'numpy-2.5.5-cp312-cp312-win_amd64.whl':'919eb420662b0b4ba34889df503f3d5329775b0c1d5f7e5f5af4fba8315b1e30',
'omnibci-0.3.6-cp311-abi3-win_amd64.whl':'4eecbf673046766f8b85a4bcfccee5c297ab1e00e2619e6e70a511a322739c56'}
RUNTIME="""runtime_direct.py runtime_view.py runtime_control.py eeg_input.py runtime_signal.py runtime_links.py runtime_view.html runtime_panel.py
runtime_live.html runtime_core.py runtime_transport.py runtime_sources.py emotion_studio.py emotion_archive.py emotion_plan.py runtime_policy.py
runtime_decoder.py brain_reference.py signal_io.py omni_device.py layout_protocol.py runtime_apps.py neural_state.py neural_memory.py starter.py
vendor/websockets-15.0.1-py3-none-any.whl vendor/websockets-LICENSE.txt""".split()
ROOT=Path(__file__).parent.resolve()


def app_files(a,dest):
    dest.mkdir(parents=True)
    for name in [a.entry,a.html]:
        source=a.project/name
        if not source.is_file() or source.is_symlink() or source.parent.resolve()!=a.project.resolve():
            raise ValueError('只接受项目根目录内的入口文件')
        shutil.copyfile(source,dest/name)
    builtin=a.project/'builtin'
    if builtin.is_dir() and not builtin.is_symlink():
        from runtime_apps import check,read
        (dest/'builtin').mkdir()
        for path in builtin.glob('*.omniapp'):
            data=read(path)
            check(data)
            (dest/'builtin'/path.name).write_bytes(data)
    import eeg_input
    spec=a.project/'eeg-input.json'
    if spec.exists() or spec.is_symlink() or 'eeg_input' in (a.project/a.entry).read_text(encoding='utf8'):
        eeg_input.load(spec)
        shutil.copyfile(spec,dest/spec.name)
    for name in ['runtime_client.py','runtime_home.py','eeg_input.py']:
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
    (dest/'app-id.txt').write_text(a.app_id,encoding='ascii')
    (dest/'app-name.txt').write_text(a.name,encoding='utf8')
    extra=['omni-ble-address','vendor/corebluetooth-address-LICENSE.txt'] if a.target=='mac' else []
    for name in RUNTIME+extra:
        target=dest/'runtime'/name
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copy2(ROOT/name,target)


def windows(a,tmp):
    root=tmp/'payload'
    app_files(a,root/'app')
    exe=root/'engine'
    for name,digest in WIN.items():
        f=next((p for p in [a.kit/name,a.kit/'win-wheels'/name,a.kit/'win-runtime'/name] if p.exists()),None)
        if f is None or hashlib.sha256(f.read_bytes()).hexdigest()!=digest:
            raise ValueError('缺少或校验失败 '+name)
        with zipfile.ZipFile(f) as z:
            for item in z.namelist():
                if '/tests/' not in item and 'Scripts/' not in item:
                    z.extract(item,exe)
    (exe/'python312._pth').write_text('python312.zip\n.\n',encoding='ascii')
    if a.portable:
        if a.entry!='runtime_app.py':
            raise ValueError('便携版使用标准入口 runtime_app.py')
        (root/'Start.cmd').write_text('@echo off\ncd /d "%~dp0"\n"engine\\python.exe" -IB -X utf8 "app\\runtime_app.py"\n',encoding='ascii')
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
!define MUI_WELCOMEPAGE_TEXT "将为当前用户安装 @NAME@、Omni Runtime 和八导设备驱动接口。无需单独安装开发工具。$\r$\n$\r$\n启动后点击设置，核对设备后点击「连接并采集」。请在设备页核对应用并允许本次读取。"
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
 CreateShortcut "$DESKTOP\@NAME@.lnk" "$INSTDIR\engine\pythonw.exe" '-IB -X utf8 "$INSTDIR\app\@ENTRY@"'
 CreateShortcut "$SMPROGRAMS\@NAME@.lnk" "$INSTDIR\engine\pythonw.exe" '-IB -X utf8 "$INSTDIR\app\@ENTRY@"'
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
    py=res/'engine'
    (py/'bin').mkdir(parents=True)
    shutil.copy2(a.python/'bin/python3.12',py/'bin/python3.12')
    lib=py/'lib/python3.12'
    shutil.copytree(a.python/'lib/python3.12',lib,ignore=shutil.ignore_patterns('site-packages','__pycache__','test','tests','idlelib','tkinter','ensurepip','_tkinter*','.DS_Store'))
    for key in ['numpy','omnibci']:
        for path in [a.site/key,*a.site.glob(key+'-*.dist-info')]:
            shutil.copytree(path,lib/'site-packages'/path.name,ignore=shutil.ignore_patterns('__pycache__','tests','RECORD','direct_url.json','.DS_Store'))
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
    if a.out.exists() or (a.target=='windows' and not a.kit) or (a.target=='mac' and not (a.python and a.site)):
        p.error('请使用新输出文件，Windows 需要 --kit，Mac 需要 --python 和 --site')
    import sys
    sys.path.insert(0,str(ROOT))
    from app_profile import profile
    a.name,a.app_id=profile(a.project,a.name)
    with tempfile.TemporaryDirectory() as d:
        (windows if a.target=='windows' else mac)(a,Path(d))


if __name__=='__main__':
    main()
