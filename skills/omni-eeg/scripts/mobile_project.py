"""Export Android / iOS source projects for an offline mobile HTML application."""
from pathlib import Path
import argparse
import re
import shutil

ROOT=Path(__file__).resolve().parent/'mobile'

def export(html,dest,name,app_id,project=None):
    import json,eeg_input
    spec_path=(project or html.parent)/'eeg-input.json'
    spec=eeg_input.load(spec_path) if project or spec_path.exists() else eeg_input.DEFAULT
    declaration=json.dumps(spec,ensure_ascii=True).replace('<',r'\u003c').replace('@',r'\u0040')
    if not re.fullmatch(r'[\w·-][\w ·-]{0,47}',name) or not re.fullmatch(r'[a-z][a-z0-9]*(?:\.[a-z][a-z0-9]*){2,}',app_id):
        raise ValueError('请检查应用名称和包名')
    source=html.read_text(encoding='utf8')
    if 'onOmniSamples' not in source or 'id="settings"' not in source or '</body>' not in source:
        raise ValueError('移动应用必须提供 settings 按钮和 onOmniSamples 数据回调')
    dest.mkdir(parents=True,exist_ok=False)
    def write(file,text):
        path=dest/file
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(text.replace('@NAME@',name).replace('@ID@',app_id),encoding='utf8')
    (dest/'eeg-input.json').write_text(declaration,encoding='utf8')
    scripts='<script>window.omniInputSpec='+declaration+';</script>'
    scripts+=''.join('<script>'+ (ROOT/f).read_text(encoding='utf8')+'</script>' for f in ('mobile-runtime.js','mobile-input.js','mobile-settings.js'))
    page=source.replace('</body>',scripts+'</body>')
    write('iOS/index.html',page)
    write('iOS/OmniApp.xcodeproj/project.pbxproj',(ROOT/'project.pbxproj').read_text(encoding='utf8'))
    shutil.copyfile(ROOT/'App.swift',dest/'iOS/App.swift')
    folder='Android/app/src/main/'
    write(folder+'assets/index.html',page)
    manifest=(ROOT/'AndroidManifest.xml').read_text(encoding='utf8').replace('com.omni.nightlocal',app_id).replace('夜里有人在',name)
    write('Android/standalone/AndroidManifest.xml',manifest)
    write(folder+'AndroidManifest.xml',manifest.replace(' package="'+app_id+'"',''))
    write(folder+'java/'+app_id.replace('.','/')+'/MainActivity.java',(ROOT/'MainActivity.java').read_text(encoding='utf8').replace('com.omni.nightlocal',app_id))
    write('Android/settings.gradle',"""pluginManagement {repositories {google(); mavenCentral(); gradlePluginPortal()}}
rootProject.name='OmniApp'
include ':app'
""")
    write('Android/app/build.gradle',"""plugins { id 'com.android.application' version '8.7.3' }
android {
    namespace '@ID@'
    compileSdk 35
    defaultConfig { applicationId '@ID@'; minSdk 31; targetSdk 35; versionCode 1; versionName '1.0' }
}
""")
    write('README.md',"""# @NAME@ · 移动端测试工程

在 Android Studio 用 JDK 17、Gradle 8.9 和 SDK 35 打开 Android 目录构建。Android 12 及以上，需要允许附近设备。standalone 清单只用于手动 aapt2 构建。

使用完整 Xcode 打开 iOS/OmniApp.xcodeproj，选择签名团队和可用的唯一标识，在 iOS 16 以上真机测试。分发前需配置正式签名、图标、隐私说明及对应分发渠道。此目录是开发源码。

先用虚拟设备免授权检查八通道数据和断开清空。真机点「连接并采集」，验证重开及停止。真机使用 OmniBCI-8CH 蓝牙，要求设备能返回已验证的八导配置。对照桌面实采核对采样率、增益、断流与恢复。当前不提供手机 USB 或后台采集。切入后台请回到设置重新连接。""")

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--html',type=Path,default=ROOT/'mobile.html')
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--project',type=Path)
    p.add_argument('--name')
    p.add_argument('--id')
    a=p.parse_args()
    import sys
    sys.path.insert(0,str(ROOT.parent))
    from app_profile import profile
    if a.project:
        a.name,a.id=profile(a.project,a.name,app_id=a.id)
    elif not (a.name and a.id):
        p.error('请用 --project 指向应用项目，或指定 --name 和 --id')
    export(a.html,a.out,a.name,a.id,a.project)
