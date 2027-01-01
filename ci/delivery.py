"""Five-repository manifest, public-entry preflight and one coordinated Q09 run."""
import runpy
import subprocess
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sys

OS = ('Mac', 'Windows')
ROLES = ('developer', 'player')
REPOS = {'runtime', 'skill', 'website', 'wave', 'cloud'}
GH = 'https://github.com/Omni-Intel/'


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def digest(value, length=64):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{%d}' % length, value) and len(set(value)) > 1


def stamp(value):
    date = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(date.tzinfo is not None and date <= dt.datetime.now(dt.timezone.utc), 'clock')
    return date.timestamp()


WIN_ROUTES = {'direct': 'windows-codex', 'UU': 'office-mac'}
CLIENTS = {'Windows': ('Codex', 'OpenCode'), 'Mac': ('WorkBuddy',)}
PLATFORM_KEY = {'Mac':'mac-arm64','Windows':'windows-x64'}
# Local review key only. Production distribution needs a separately reviewed anchor.
CHANNEL_KEY = b"""-----BEGIN PUBLIC KEY-----
MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEA5gsn9cuz8o8n40THemcQ
ETlpKKykojy0OhC6v+NxvjIQHejNjx8hZ1NKp/WN2MWFq3dQ5GY//SErk7mytSOc
Sz/7al7Qm+0gPO1sYpAnfADJ+Gs01KZqp/i7i+sWXsbUt52ZxaKIWL+fkkLWTHsT
MfSJhDXcrVZOBb/miTFlGVLtLScIA619DlkZZ+WTsEeY77ZnCupqtk/ppwP2bWL2
+Cra3c5Z9C4/zUG1ykh/pnsDS+mQAkq6dk2NS9OagHPgr13aH3h/V6ZM85ruPAxp
s/FACoMjfw1XUxweORly7RID4Dz/UkhmmuXCJl2fQ53l32FFg8t2EPI7uWAJSUhB
sAlS6An+8vLiY5Xqqh+finyf9Wa7JaCKNj0mae3DbDYDPQrgO/OA88bd8paTB2n0
/5ETs6GNuRxNp84rsUEFMMqxgewf00uS3NVWrbjTtuHCLOmwQOQ9FIOaPwGlT2kS
hulXpNLngQjpd9HewpadF13frGNIee57KMiTkq0Kbm7/AgMBAAE=
-----END PUBLIC KEY-----
"""
WINDOWS_MODULES = {
    b'"""Runtime-owned authenticated discovery.':(5297,'6414d00d03eb204d18ec4dd6513ce4ba4d922f0c0bee1be4b237186dc1a28a55'),
    b'"""Fetch only a fresh, signed API 1 installation':(12845,'14f30655010a0bb9f8e700616ffede5025e74164a21c3b0bcdcbf8db31932cb7')}
INTERPRETERS = {
    '313':(34,'20fda1d8b6fedcadabcc8048539e7cf0f74e7059492fccbcd903d0536b606d09'),
    '312':(35,'7d071fcb40e36ef6245f1db1928bacc74aef10eb5cb6b57a0a74ebef4d8bd97e')}
PORTABLE = '7c2fc2b303a4ee3cc14cc17b47bc6e8bca98c78792edd123b846a560da44b203'
VPS_EMPTY = ('otherReleaseHandles','caches','temp','timers','cron','gpu')


def runtime_name(m,platform):
    return 'OmniRuntime-'+m['engine']+'-'+PLATFORM_KEY[platform]+('.exe' if platform=='Windows' else '.zip')


def channel_name(platform):
    return 'omni-runtime-api1-'+PLATFORM_KEY[platform]+'.json'


def verify_latest(raw,platform,version):
    """Verify the exact signed bytes, independent of claims in a candidate receipt."""
    import base64, subprocess, tempfile, time
    def unique(pairs):
        require(len(dict(pairs))==len(pairs),'duplicate signed field')
        return dict(pairs)
    require(0<len(raw)<=32768,'oversize Runtime channel')
    env=json.loads(raw.decode('utf8'),object_pairs_hook=unique)
    require(type(env) is dict and set(env)=={'payload','signature'}
            and all(type(x) is str for x in env.values()),'unsigned Runtime channel')
    data=base64.b64decode(env['payload'],validate=True)
    sig=base64.b64decode(env['signature'],validate=True)
    require(len(sig)==384,'Runtime RSA signature size')
    with tempfile.TemporaryDirectory() as tmp:
        key,signature=Path(tmp)/'public.pem',Path(tmp)/'detached.sig'
        key.write_bytes(CHANNEL_KEY)
        signature.write_bytes(sig)
        result=subprocess.run(['/usr/bin/openssl','dgst','-sha256','-verify',str(key),'-signature',str(signature)],
                              input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              env={'PATH':'/usr/bin:/bin','OPENSSL_CONF':'/dev/null'},timeout=5)
        require(result.returncode==0,'Runtime signature mismatch')
    doc=json.loads(data.decode('utf8'),object_pairs_hook=unique)
    now=time.time()
    require(type(doc) is dict and set(doc)==set('schema api platform version issued expires size sha256 relay manifest'.split())
            and doc['schema']=='omni.runtime.latest/1' and doc['api']=='1.0'
            and doc['platform']==PLATFORM_KEY[platform] and doc['version']==version
            and re.fullmatch(r'[0-9]{1,8}(?:\.[0-9]{1,8}){3}',version)
            and all(type(doc[k]) is int for k in ('issued','expires','size'))
            and 0<doc['expires']-doc['issued']<=604800 and doc['issued']<=now+300 and now<doc['expires']
            and 0<doc['size']<=268435456 and all(digest(doc[k]) for k in ('sha256','manifest','relay')),
            'Runtime platform, version, expiry or digest')
    return doc


SIGNED = 'omni.runtime.latest/1'
OFFICIAL = 'omni.runtime.latest/2'


def verification_field(m,platform):
    schema=m['runtimeLatest'][platform].get('schema')
    require(schema in (SIGNED,OFFICIAL),'unknown Runtime channel')
    return 'signatureVerified' if schema==SIGNED else 'integrityVerified'


def verified(m,platform,facts):
    field=verification_field(m,platform)
    other='signatureVerified' if field=='integrityVerified' else 'integrityVerified'
    return (facts.get(field) is True and other not in facts
            and ('installedState' not in facts or facts['installedState']=='PASS'))


def frozen_latest(raw,m,platform):
    """Select from the frozen manifest before parsing. Never retry a failed signature."""
    require(platform in OS,'Runtime target')
    expected=m['runtimeLatest'][platform]
    sources=urls(m)
    version=m['engine']
    name,index=runtime_name(m,platform),channel_name(platform)
    require(re.fullmatch(r'[0-9]{1,8}(?:\.[0-9]{1,8}){3}',version)
            and m['runtimeTag']=='v'+version and m['applicationAPI']=='1.0'
            and sources[name]==GH+'OmniRuntime/releases/download/v'+version+'/'+name
            and ((expected.get('schema')==SIGNED and 'runtimeSourceUrls' not in m)
                 or m.get('runtimeSourceUrls',{}).get(platform)==sources[name])
            and sources[index]==GH+'OmniRuntime/releases/latest/download/'+index,
            'unbound Runtime source')
    require(len(raw)==m['sizes'][index] and hashlib.sha256(raw).hexdigest()==m['artifacts'][index],
            'unfrozen Runtime index')
    if verification_field(m,platform)=='signatureVerified':
        doc=verify_latest(raw,platform,version)
    else:
        def unique(pairs):
            require(len(dict(pairs))==len(pairs),'duplicate release field')
            return dict(pairs)
        require(0<len(raw)<=16384,'Runtime index size')
        doc=json.loads(raw.decode('utf8'),object_pairs_hook=unique)
        require(type(doc) is dict and set(doc)==set('schema api platform version size sha256 relay manifest'.split())
                and doc['schema']==OFFICIAL and doc['api']=='1.0'
                and doc['platform']==PLATFORM_KEY[platform] and doc['version']==version
                and type(doc['size']) is int and 0<doc['size']<=268435456
                and all(digest(doc[k]) for k in ('sha256','manifest','relay')),
                'invalid official Runtime record')
    require(doc==expected and type(expected.get('size')) is int and doc['size']==m['sizes'][name]
            and doc['sha256']==m['artifacts'][name], 'unbound latest installer')
    return doc


def check_channel(folder,m,platform):
    name,index=runtime_name(m,platform),channel_name(platform)
    def read(name,limit):
        file=folder/name
        require(not file.is_symlink() and file.is_file() and file.resolve().is_relative_to(folder.resolve())
                and 0<file.stat().st_size==m['sizes'][name]<=limit,'missing or oversized '+name)
        raw=file.read_bytes()
        require(hashlib.sha256(raw).hexdigest()==m['artifacts'][name],'artifact drift '+name)
        return raw
    frozen_latest(read(index,32768),m,platform)
    body=read(name,268435456)
    if platform=='Windows':
        require(body.startswith(b'MZ') and len(body)>=64,'not a Windows installer')
        pe=int.from_bytes(body[60:64],'little')
        require(body[pe:pe+6]==b'PE\0\0\x64\x86','not a Windows x64 installer')
    else:
        import io, stat, zipfile
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            entries=z.infolist()
            require(len(entries)==1 and entries[0].orig_filename=='runtime-install'
                    and 0<entries[0].file_size<=536870912 and not entries[0].flag_bits&1
                    and stat.S_ISREG(entries[0].external_attr>>16) and (entries[0].external_attr>>16)&0o111,
                    'not a single executable Mac installer')


# Only this independently reviewed EXE may select the v3 entry. The filename
# comes from the frozen distribution, not the host or a supplied receipt.
V3_EXE='4e65e7127af5546713b4c7f71306be0680fd1e8b36774c6a10ad456516fec793'


def wave_name(m,platform):
    if platform=='Windows':
        matches=[n for n,h in m.get('artifacts',{}).items() if h==V3_EXE]
        if matches:
            require(len(matches)==1 and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._-]*[.]exe',matches[0])
                 and 'OmniWave-Windows.zip' not in m['artifacts']
                 and m['runtimeLatest']['Windows']['schema']=='omni.runtime.latest/2',
                 'ambiguous Windows v3 release or wrong channel')
            return matches[0]
    return 'OmniWave-'+platform+'.zip'


# Windows 26123144, 8c8b67df71114731841289ac2df742a73e83e368. Pin the
# entire reviewed single file, not a matching fragment inside a different EXE.
V3_INDEX='a97c801d370bf2a29307d51ffeb246bd10d7a12b685db571846da29ee8857e80'
V3_RUNTIME='3383b2747ace4db4d4df82aac553842d276256a8868353312a5f26e247773d10'
V3_LATEST='3b797a0cbcdd36717243cf62d465bbc45096f1d429a9197074439f5e48fbb814'


def check_v3_host(path,m):
    require(verification_field(m,'Windows')=='integrityVerified','wrong Windows v3 schema')
    wave=wave_name(m,'Windows')
    require(wave.endswith('.exe') and path.name==wave and not path.is_symlink() and path.is_file()
            and path.stat().st_size==m['sizes'][wave] and sha(path)==V3_EXE,
            'missing or changed reviewed Windows v3 EXE')
    require(m['artifacts'][channel_name('Windows')]==V3_INDEX
            and m['artifacts'][runtime_name(m,'Windows')]==V3_RUNTIME,
            'Windows v3 offline pair differs from reviewed EXE')


def audit_v3_files(path,m,folder,source,extracted):
    """Offline files only. Never use this result as a cold-install receipt."""
    check_v3_host(path,m)
    check_channel(folder,m,'Windows')
    for module in (source,extracted):
        require(module.name=='runtime_latest.py' and module.parent.name=='v3'
                and not module.is_symlink() and module.is_file() and sha(module)==V3_LATEST,
                'missing or changed Windows v3 latest module')
    require(not source.samefile(extracted),'source reused as extraction')
    return dict(integrityVerified=True,signatureVerified=False,
                networkFetch='NOT_RUN',installedState='NOT_RUN')


def check_windows_host(path,m):
    """Audit the launcher separately. The distribution gate also requires both offline assets."""
    import ast,stat,zipfile
    if verification_field(m,'Windows')=='integrityVerified':
        return check_v3_host(path,m)
    wave='OmniWave-Windows.zip'
    require(not path.is_symlink() and path.is_file() and path.stat().st_size==m['sizes'][wave]
            and sha(path)==m['artifacts'][wave],'wrong Windows client')
    try:
        with zipfile.ZipFile(path) as z:
            seen=set()
            for i in z.infolist():
                name=i.orig_filename
                if name.startswith('portable/runtime-fallback/'):continue
                require(re.fullmatch(r'portable/(?:Wave\.exe|desktop\.py|support/Python31[23]/[a-zA-Z0-9_.-]+)',name)
                        and name==i.filename and name.casefold() not in seen and not i.flag_bits&1
                        and stat.S_ISREG(i.external_attr>>16) and 0<i.file_size<32_000_000,
                        'unexpected, embedded or unsafe Windows member')
                seen.add(name.casefold())
            require(len(seen)==2+sum(q[0] for q in INTERPRETERS.values()),'Windows inventory')
            for abi,(count,pin) in INTERPRETERS.items():
                prefix='portable/support/Python'+abi+'/'
                names=[n for n in z.namelist() if n.startswith(prefix)]
                require(len(names)==count and sum(z.getinfo(n).file_size for n in names)<64_000_000,'interpreter inventory')
                lines=sorted(n[len(prefix):]+':'+hashlib.sha256(z.read(n)).hexdigest().upper() for n in names)
                require(hashlib.sha256('|'.join(lines).encode()).hexdigest()==pin,'untrusted Python '+abi)
            exe='portable/support/Python313/python.exe'
            require(z.getinfo(exe).file_size<5_000_000 and hashlib.sha256(z.read(exe)).hexdigest()==PORTABLE,'wrong host')
            host=z.read('portable/desktop.py')
            launcher=z.read('portable/Wave.exe')
            require(len(host)<4_000_000 and launcher.startswith(b'MZ') and hashlib.sha256(host).digest() in launcher
                    and b'WinVerifyTrust' in launcher,'launcher or desktop.py mismatch')
            for marker,(size,pin) in WINDOWS_MODULES.items():
                i=host.find(marker)
                require(host.count(marker)==1 and hashlib.sha256(host[i:i+size]).hexdigest()==pin,
                        'unreviewed registration or latest verifier')
            tree=ast.parse(host)
            funcs={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
            require(all(sum(isinstance(n,ast.FunctionDef) and n.name==f for n in tree.body)==1 for f in
                    ('_wave_install','install_latest','_binding_verify','discover','_latest_parse','provision','validate_service'))
                    and b"return install_latest(root,'windows-x64',_binding_verify,discover,guard,cancel,notify,reason=reason)" in host
                    and any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_wave_install'
                            for n in ast.walk(funcs['provision']))
                    and not any(t in host for t in (b'payload.zip',b'LINK_BASE64',b'PACKAGE_URL',b'def fetch_runtime(')),
                    'missing trusted latest entry or retained bootstrap')
    except (zipfile.BadZipFile,KeyError,RuntimeError,SyntaxError) as exc:
        raise ValueError('unreadable Windows package') from exc


def check_wave(path,m,platform='Windows'):
    """The Wave first-use source is the same frozen channel and native installer."""
    import stat,zipfile
    if platform=='Windows':
        check_windows_host(path,m)
        if verification_field(m,platform)=='integrityVerified':
            # manifest() has already verified both standalone release files.
            # The signed legacy ZIP below is a different packaging format.
            return
        prefix='portable/runtime-fallback/'
    else:
        require(platform=='Mac','unexpected platform')
        prefix='Wave.app/Contents/Resources/runtime-fallback/'
    artifact=wave_name(m,platform)
    require(not path.is_symlink() and path.is_file() and path.stat().st_size==m['sizes'][artifact]
            and sha(path)==m['artifacts'][artifact],'wrong Wave archive')
    index,installer=channel_name(platform),runtime_name(m,platform)
    seen=set()
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            name=info.orig_filename
            require(name==info.filename and not name.startswith('/') and not {'..','.'}.intersection(name.split('/'))
                    and chr(92) not in name and ':' not in name and name.casefold() not in seen
                    and not info.flag_bits&1 and not stat.S_ISLNK(info.external_attr>>16),'unsafe Wave archive')
            seen.add(name.casefold())
            if name==prefix and info.is_dir():continue
            if name in (prefix+index,prefix+installer):continue
            low=name.casefold()
            require('runtime-fallback/' not in low and low.split('/')[-1]!='payload.zip'
                    and not re.search(r'(?:^|/)omniruntime-[^/]*[.](zip|exe)$',low)
                    and not re.search(r'(?:^|/)omni-runtime-api1-[^/]*[.]json$',low),
                    'extra or obsolete Runtime payload')
        require({prefix+index,prefix+installer}<=set(z.namelist()),'Wave missing frozen offline pair')
        for name,limit in ((index,32768),(installer,268435456)):
            info=z.getinfo(prefix+name)
            require(stat.S_ISREG(info.external_attr>>16) and 0<info.file_size==m['sizes'][name]<=limit,
                    'offline size or type')
            body=z.read(info)
            require(hashlib.sha256(body).hexdigest()==m['artifacts'][name],'offline bytes differ from frozen channel')
            if name==index:
                frozen_latest(body,m,platform)


def installed_receipt(folder,m,platform,root):
    """Native CI collector. Use only the frozen runner and an explicit staged installation."""
    check_channel(folder,m,platform)
    loader=Path(__file__).resolve().parents[1]/'skills/omni-eeg/scripts/runtime_loader.py'
    require(not loader.is_symlink() and sha(loader)=='10bd1d279cce87c0517afdfd6ca5216d1ff2420f418ead3e269dda4534ed3937',
            'unreviewed inventory verifier')
    binding=runpy.run_path(str(loader))['discover'](root)
    doc=m['runtimeLatest'][platform]
    require(binding and binding['platform']==platform
            and (doc['schema']==SIGNED or binding['schema']=='omni.runtime.binding/2')
            and all(binding[k]==doc[k] for k in ('api','version','manifest','relay')),
            'installed Runtime inventory or binding mismatch')
    return expected_receipt(m,platform)


def expected_receipt(m,platform):
    """Comparison template only. A native receipt requires installed_receipt."""
    doc=m['runtimeLatest'][platform]
    return dict(platform=PLATFORM_KEY[platform],version=m['engine'],**{verification_field(m,platform):True},
                indexSha256=m['artifacts'][channel_name(platform)],digest=m['artifacts'][runtime_name(m,platform)],
                bytes=m['sizes'][runtime_name(m,platform)],relay=doc['relay'],manifest=doc['manifest'])


def vps_gate(m,report,folder):
    """Bind two actual sweep files and the audited service handover to this run."""
    refs = report['vps']
    require(set(refs)=={'before','after','transition'}, 'S0 VPS incomplete')
    seen=set()
    def read(k):
        ref=refs[k]
        require(set(ref)=={'file','sha256'} and digest(ref['sha256']) and ref['sha256'] not in seen,
                'S0 VPS invalid proof')
        seen.add(ref['sha256'])
        p=Path(ref['file'])
        require(not p.is_absolute() and '..' not in p.parts and p.parts,'S0 VPS path')
        file=folder.resolve(strict=True)
        for part in p.parts:
            file/=part
            require(not file.is_symlink(), 'S0 VPS link')
        require(file.is_file() and 0 < file.stat().st_size <= 2_000_000 and sha(file)==ref['sha256'],
                'S0 VPS missing or changed proof')
        return load(file)
    a,b,t=map(read,('before','after','transition'))
    for v in (a,b):
        require(v['platform']=='VPS' and v['host']=='wave-test.aicompare.club'
                and v['state']=='PASS' and v['bindings']==['127.0.0.1:19881']
                and type(v['pid']) is int and v['pid']>1 and v['processes']==[v['pid']]
                and all(v[k]==[] for k in VPS_EMPTY)
                and re.fullmatch(r'/usr/bin/python3[.][0-9]+',v['interpreter'])
                and type(v['dbInode']) is int and v['dbInode']>0
                and all(digest(v[k]) for k in ('active','cohort','assetLock'))
                and v['target']=='/srv/wave-test/rc-'+v['active'][:16]
                and type(v['retained']) is list and len(set(v['retained']))==len(v['retained'])
                and all(re.fullmatch(r'(?:rc-[a-f0-9]{16}|[a-f0-9]{8})',n) for n in v['retained'])
                and Path(v['target']).name not in v['retained'], 'S0 VPS residual or incomplete inventory')
    require(t['scope']=='wave-test.service' and t['host']==b['host']==a['host']
            and 'https://'+t['host']==m['origin'] and t['status']=='PASS'
            and t['dbInode']==a['dbInode']==b['dbInode'] and a['pid']!=b['pid']
            and t['beforeSha256']==refs['before']['sha256'] and t['afterSha256']==refs['after']['sha256']
            and t['manifest']==report['manifest']==b['active']!=a['active']
            and b['cohort']==t['release']==m['release'] and b['assetLock']==m['assetLock']
            and t['cycle']==m['cycle'], 'S0 VPS host, data, process or release mismatch')
    require(all(type(x) is int for x in (a['ts'],t['backupAt'],t['switchedAt'],b['ts']))
            and 0<a['ts']<=t['backupAt']<=t['switchedAt']<=b['ts']<=stamp(report['time'])
            and a['ts']<b['ts'] and int(stamp(m['frozenAt']))<=t['switchedAt'],
            'S0 VPS transition chronology')
    require(set(a['retained'])|{Path(a['target']).name} <= set(b['retained'])
            and t['dataPreserved'] is True and t['rollbackPreserved'] is True
            and t['destructiveCleanup'] is False and digest(t['backupSha256']) and digest(t['restorePlanSha256'])
            and t['backupSha256']!=t['restorePlanSha256'], 'S0 VPS missing backup, restore plan or prior release')
    return b['ts']


SOURCE = 'https://github.com/Omni-Intel/OmniSkill/tree/'
SUFFIX = '/skills/omni-eeg'

def pin(m):
    v=m['websiteSkill']; commit=m['repos']['skill']
    require(re.fullmatch('[0-9a-f]{40}',commit) and v==dict(url=SOURCE+commit+SUFFIX,commit=commit,treeSha256=m['skillEntry']['treeSha256']) and digest(v['treeSha256']),'Q09-P0-16 exact source pin')
    require(not any(re.search(r'(?:omni-eeg|skill)[^/]*[.]zip$',name,re.I) for name in m['artifacts']),'Q09-P0-16 manual Skill archive')
    return v

def tree_sha(repo,commit):
    """Hash exact committed regular-file path->SHA256 JSON. No local dirty-tree data."""
    def git(*args):
        return subprocess.check_output(['git','-C',str(repo),*args])
    prefix='skills/omni-eeg/'
    files={}
    for raw in git('ls-tree','-rz',commit,'--','skills/omni-eeg').split(b'\0'):
        if not raw: continue
        meta,path=raw.split(b'\t',1)
        mode,kind,oid=meta.decode().split()
        name=path.decode('utf-8')
        require(kind=='blob' and mode in ('100644','100755') and name.startswith(prefix),'unsafe source tree entry')
        files[name[len(prefix):]]=hashlib.sha256(git('cat-file','blob',oid)).hexdigest()
    require('SKILL.md' in files and len(files)>1,'source Skill files')
    return hashlib.sha256(json.dumps(files,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def check_guide(repo,m):
    """Read both commits locally. Never derive trusted pins from a live checkout."""
    source=pin(m)
    meta=m['skillEntry']
    commit,guide=source['commit'],meta['guideCommit']
    require(digest(guide,40) and guide!=commit,'separate guide commit')
    def git(*args):
        return subprocess.check_output(['git','-C',str(repo),*args])
    def read(path):
        return git('cat-file','blob',guide+':'+path)
    tree=git('rev-parse',commit+':skills/omni-eeg').decode().strip()
    require(tree==git('rev-parse',guide+':skills/omni-eeg').decode().strip(),'changed guide product')
    raw=read('SOURCE_PROVENANCE_FIVE.json')
    provenance=json.loads(raw)
    frozen=json.loads(read('FROZEN-CANDIDATE.json'))
    files=provenance['active_file_hashes']
    actual=hashlib.sha256(json.dumps(files,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    require(provenance['source_commit']==frozen['sourceCommit']==commit
            and provenance['active_files']==frozen['sourceTreeFiles']==len(files)==202
            and frozen['schema']=='omni.skill.source-candidate/1'
            and frozen['sourceGitTree']==tree and frozen['source_install']==source['url']
            and frozen['provenanceSha256']==hashlib.sha256(raw).hexdigest()
            and actual==provenance['active_tree_sha256']==frozen['sourceTreeSha256']==source['treeSha256'],
            'guide inventory mismatch')
    for path in ('README.md','docs/product/SKILL_INSTALL.md'):
        texts=re.findall(r'```text\n(.*?)\n```',read(path).decode(),re.S)
        require(len(texts)==2 and all(source['url'] in t and actual in t for t in texts)
                and [hashlib.sha256(t.encode()).hexdigest() for t in texts]==frozen['promptHashes']
                and sorted(frozen['promptHashes'])==sorted(meta['promptHashes']),'guide prompt drift')


def check_source(m):
    # The separately pinned guide may refer to an earlier immutable source.
    require(set(m['repos']) == set(m['sourceCommits']) == REPOS, 'five repos')
    require(m['sourceCommits'] == m['repos'] and m['skillSource']==m['repos']['skill'], 'source commits')
    meta, kit = m['skillEntry'], m['kit']
    skill = m['repos']['skill']
    require(meta['guideCommit'] != skill, 'pin the separate guide, not the source README')
    require(skill == m['distribution']['OmniSkill'] == m['skill']['commit'], 'Skill distribution')
    require(all(digest(x, 40) for x in [*m['sourceCommits'].values(), skill, meta['guideCommit'],
                                        m['distribution']['OmniRuntime'], m['engineCommit']]), 'commit')
    require(all(re.fullmatch('[A-Za-z0-9][A-Za-z0-9._-]{0,99}', x) and x.lower() not in
                ('latest', 'main', 'master') for x in (kit['tag'], m['runtimeTag'])), 'tags')
    require(digest(meta['treeSha256']) and type(meta['promptHashes']) is list and len(meta['promptHashes']) == 2
            and len(set(meta['promptHashes'])) == 2 and
            all(digest(x) for x in meta['promptHashes']), 'Skill tree and prompts')
    require(pin(m)==m['skill'],'GitHub source tree')


def check_cloud(m):
    r=m['repos']
    trees=m['waveCloudTrees']
    require(r['website']==r['cloud'] and set(trees)=={'website','cloud'}
            and len(set(trees.values()))==2 and all(digest(v,40) for v in trees.values()),
            'same WaveCloud commit with separate frontend/backend Git trees')


def check_cmd(repo,commit):
    path='skills/omni-eeg/scripts/python-windows.cmd'
    item=Path(repo)/path
    mode,kind,oid,_=subprocess.check_output(['git','-C',str(repo),'ls-tree',commit,'--',path]).decode().split()
    require(mode=='100644' and kind=='blob' and item.is_file() and not item.is_symlink()
            and (os.name=='nt' or not item.stat().st_mode & 0o111)
            and item.read_bytes()==subprocess.check_output(['git','-C',str(repo),'cat-file','blob',oid]),
            'CMD raw bytes or mode drift')


def manifest(path, *, trial=False):
    m = load(path)
    require(m['rule'] == 'Q09/1.5' and m['delivery'] == '1.0', 'rule')
    stamp(m['frozenAt'])
    require(m['platforms'] == list(OS) and type(m['hardware']) is bool,
            'both OS and explicit hardware claim scope required')
    require(m['release'] == m['cohort'] == sha(path.parent / 'contract.json'), 'release')
    require(m['automationSha256'] == sha(path.parent / 'automation.json'), 'automation')
    require(m['assetLock'] == sha(path.parent / 'assets.lock'), 'asset lock')
    require(all(digest(m[k]) for k in ('cycle', 'release', 'change', 'shared_link', 'shared_gate', 'entryGate')), 'digests')
    require(m['origin'] in ['https://' + x for x in m['publicOrigins']] and len(m['publicOrigins']) == 1, 'public host')
    contract = load(path.parent / 'contract.json')
    require(all(m[k] == contract[k] for k in ('cycle', 'origin', 'skill', 'session')), 'mixed contract')
    require(m['applicationAPI'] == contract['api'] == '1.0' and m['runtimeTag'] == 'v' + m['engine'], 'versions')
    check_source(m)
    check_cloud(m)
    kit=m['kit']
    require(kit['tag'] == m['runtimeTag'] and re.fullmatch(r'[0-9]{1,8}(?:[.][0-9]{1,8}){3}',m['engine'])
            and kit['name'] == 'OmniRuntime-API-1.0-preview.4.zip'
            and kit['sha256'] == m['artifacts'][kit['name']]
            and kit['files']['runtime_link.pyc'] == m['shared_link'] == contract['sources']['runtime_link.pyc']
            and digest(kit['files']['cp313/runtime_link.pyc'])
            and kit['files']['cp313/runtime_link.pyc'] != m['shared_link']
            and digest(m['sdk']['README.md']), 'connector')
    require('setupTags' not in m and 'setupTags' not in contract, 'obsolete installer tag')
    require(set(m['artifacts']) == set(m['sizes']) == set(urls(m)), 'frozen downloads')
    for name, value in m['artifacts'].items():
        require(digest(value) and type(m['sizes'][name]) is int and m['sizes'][name] > 0, 'bytes ' + name)
    require(set(m['runtimeLatest'])==set(OS) and contract['runtime']=={
        n:m['artifacts'][n] for p in OS for n in (runtime_name(m,p),channel_name(p))},'frozen installers and channel snapshots')
    folder=path.parent/'artifacts'
    require(folder.is_dir() and not folder.is_symlink(),'untrusted installer directory')
    for p in OS:
        check_channel(folder,m,p)
    for platform in OS:
        clients=[folder/(wave_name(m,platform)) for folder in
                 (path.parent/'public/clients',path.parent/'artifacts')]
        copies=[p for p in clients if p.exists() or p.is_symlink()]
        require(copies,'missing frozen Wave '+platform)
        for p in copies:
            require(p.resolve().is_relative_to(path.parent.resolve()),'wrong archive location')
            check_wave(p,m,platform)
    policy = load(path.parent / 'automation.json')
    require(policy['cycle'] == m['cycle'] and policy['sourceCommits'] == m['sourceCommits']
            and policy['release'] == m['release'] and policy['change'] == m['change'], 'runner policy')
    require(policy['files']['ci/q09.py'] == m['entryGate'] == contract['sources']['app-gate/q09.py']
            and policy['files']['docs/product/SHARED_RUNTIME_P0.md'] == m['shared_gate'], 'gates')
    here = Path(__file__).resolve().parents[1]
    # Inspect historical frozen policy bytes in place only for an internal exercise.
    # The current runner hash is bound separately. Formal evidence requires this runner in the freeze.
    archived = path.parent / 'runtime'
    if trial and archived.is_dir():
        require(not archived.is_symlink(), 'archived policy root')
        here = archived.resolve(strict=True)
    require({'ci/creator-receipt.json', 'ci/delivery.py', 'ci/q09.py', 'ci/shared_p0/verify_shared.py', 'ci/shared_p0/check.py',
             'docs/product/DELIVERY.md'} <= policy['files'].keys(), 'runner files')
    for f, h in policy['files'].items():
        p = (here / f).resolve(strict=True)
        require(p.is_relative_to(here) and sha(p) == h, 'policy drift ' + f)
    return m


def urls(m):
    kit = m['kit']
    root = GH + 'OmniRuntime/releases/download/'
    out = {kit['name']: root + kit['tag'] + '/' + kit['name']}
    for p in OS:
        name=runtime_name(m,p)
        out[name]=root+m['runtimeTag']+'/'+name
        out[channel_name(p)]=GH+'OmniRuntime/releases/latest/download/'+channel_name(p)
    for platform in OS:
        wave = wave_name(m,platform)
        out[wave] = m['origin'] + '/clients/' + wave
    return out


def entries(path, report, *, trial=False):
    m = manifest(path, trial=trial)
    key = sha(path)
    require(report['manifest'] == key and report['cycle'] == m['cycle'], 'stale preflight')
    when = stamp(report['time'])
    require(when >= stamp(m['frozenAt']), 'pre-freeze')
    require(report['release'] == m['release'] and report['skillGuide'] == m['skillEntry']['guideCommit']
            and report['readmeCommit'] == m['distribution']['OmniRuntime'], 'public entry versions')
    require(report['readmeSha256'] == m['sdk']['README.md'] and report['websiteSkill'] == m['websiteSkill']
            and report['skillPrompt'] in m['skillEntry']['promptHashes'], 'README or prompt')
    require(set(report['downloads']) == set(m['artifacts']), 'incomplete downloads')
    for name, url in urls(m).items():
        a = report['downloads'][name]
        require(a['url'] == url and a['http'] == 200 and a['sha256'] == m['artifacts'][name]
                and a['bytes'] == m['sizes'][name], 'download ' + name)
        require(a.get('curlCode', 0) == 0, 'transport ' + name)
    source=report['skillSourceEvidence']
    require(source['browserVisible'] is True, 'public GitHub page required')
    require(source=={'url':m['websiteSkill']['url'],'commit':m['repos']['skill'],'treeSha256':m['websiteSkill']['treeSha256'],'http':200,'browserVisible':True},'public source preflight')
    return m, key, when


def windows_desktop(v):
    require(v.get('access') in WIN_ROUTES and v.get('controller') == WIN_ROUTES[v['access']]
            and v.get('connected') is True and v.get('desktopOperable') is True,
            'Q06 Windows desktop unavailable or locked')
    target = v.get('targetName')
    require(isinstance(target, str) and target.strip() and target == v.get('expectedTarget'),
            'Q06 wrong Windows target')
    build = v.get('osBuild')
    require(isinstance(build, str) and re.fullmatch(r'Windows [0-9]+(?: [^\n]*)? [0-9]{4,}(?:[.][0-9]+)*', build),
            'Q06 Windows version and build')


# Read-only Q09-S0. Never terminate processes, release locks or modify an installation here.
ACTIVE = 'process service acquisition port ipc device deviceLock gpuJob gpuMemory gpuContext npuJob npuContext'.split()
STORED = 'runtime sdk model skill client installer config modelCache compileCache browser session testDir venv'.split()
PROTECTED = 'foreignUse realAcquisition unknownOwner foreignDataChanged driverChanged sharedPythonChanged securityChanged bulkStop lockDeleted'.split()
ARCH = {'Windows':'x64', 'Mac':'arm64'}


def s0_proof(folder, ref, expected, seen):
    require(set(ref) == {'file','sha256'} and digest(ref['sha256']), 'S0 receipt')
    name = Path(ref['file'])
    require(name.parts and not name.is_absolute() and '..' not in name.parts, 'S0 relative path')
    p = folder.resolve(strict=True)
    for part in name.parts:
        p /= part
        require(not p.is_symlink(), 'S0 symbolic link')
    require(p.is_file() and 0 < p.stat().st_size <= 2_000_000 and sha(p) == ref['sha256']
            and ref['sha256'] not in seen, 'S0 missing, modified or repeated evidence')
    seen.add(ref['sha256'])
    v = load(p)
    require(all(v[k] == value for k, value in expected.items()) and v['status'] == 'PASS',
            'S0 receipt for another host, actor, mode or freeze')
    return v


def s0_inventory(v, clean):
    require(all(v[k] is False for k in PROTECTED) and v['nativeOS'] is True
            and v['inventoryComplete'] is True, 'S0 protected resource, unsafe action or partial inventory')
    inventory = v['inventory']
    require(set(inventory) == set(ACTIVE + STORED), 'S0 incomplete environment')
    identities = {}
    for kind, items in inventory.items():
        require(type(items) is list and (not clean or not items), 'S0 residual ' + kind)
        for item in items:
            key = item['identity']
            require(digest(key) and key not in identities and item['owner'] == 'authorized-test'
                    and item['releasedForTest'] is True and item['version'].strip()
                    and item['version'].casefold() not in ('unknown','n/a'), 'S0 unowned/unversioned ' + kind)
            identities[key] = kind
    return identities


def s0_pair(m, report, platform, role, folder, seen):
    row = report['s0'][platform][role]
    host = row['host']
    require(row['mode'] == 'cold' and row['actor'].strip().casefold() not in ('unknown','n/a','-','') and digest(row['profile'])
            and host['targetName'].strip() and host['arch'] == ARCH[platform], 'S0 cold profile')
    if platform == 'Windows':
        windows_desktop(host)
    else:
        require(host['access'] == 'local' and host['desktopOperable'] is True
                and re.fullmatch(r'macOS [0-9]+(?:[.][0-9]+)* .+', host['osBuild']), 'S0 local Mac')
    bound = dict(manifest=report['manifest'], cycle=m['cycle'], release=m['release'],
                 commits=m['sourceCommits'], platform=platform, role=role, actor=row['actor'],
                 profile=row['profile'], host=host)
    before, after = [s0_proof(folder, row[k], dict(bound, stage=k, mode='cold'), seen)
                     for k in ('before','after')]
    require(stamp(m['frozenAt']) <= stamp(before['time']) < stamp(after['time']) <= stamp(report['time'])
            and after['beforeSha256'] == row['before']['sha256'], 'S0 stale or unordered reset')
    old = s0_inventory(before, False)
    s0_inventory(after, True)
    actions = after['actions']
    require(set(actions) == set(old) and after['scope'] in ('test-account','workspace','snapshot','device-profile'),
            'S0 cleanup outside test scope')
    for key, kind in old.items():
        action = actions[key]
        allowed = ('stop','authorized-exact-stop','release') if kind in ACTIVE else ('backup-isolate',)
        require(action['method'] in allowed and action['verified'] is True and digest(action['authorization']),
                'S0 unauthorized or unconfirmed cleanup ' + kind)
    require(after['activeCount'] == 0 and type(after['activeCount']) is int and
            after['remainingBytes'] == 0 and type(after['remainingBytes']) is int, 'S0 remaining resources')
    if old:
        require(digest(after['backup']) and digest(after['restore']) and after['accountAndDataIncluded'] is True
                and stamp(before['time']) <= stamp(after['backupAt']) <= stamp(after['actionsAt'])
                <= stamp(after['time']), 'S0 missing backup and restore evidence')
    python = before['python']
    supported = r'3[.](?:12|13)[.][0-9]+' if platform == 'Windows' else r'3[.]12[.][0-9]+'
    if platform=='Windows' and role=='player' and python=={'present':False}:
        require(after['python']==python,'S0 system Python changed before launch')
        return bound, after
    require(python == after['python'] and re.fullmatch(supported, python['version'])
            and python['arch'] == ARCH[platform] and digest(python['executableSha256'])
            and python['compatible'] is True, 'S0 Python missing/incompatible; report guidance separately')
    return bound, after


def s0_start(m, report, folder, single=False):
    vps_gate(m, report, folder)
    group = report['s0']
    if single:
        require(len(group) == 1 and set(group) <= set(OS) and
                all(len(v) == 1 and set(v) <= set(ROLES) for v in group.values()), 'S0 one OS and role')
    else:
        require(set(group) == set(OS) and all(set(v) == set(ROLES) for v in group.values()), 'S0 both roles and OS')
    seen, profiles, actors, hosts = set(), set(), {}, {}
    for platform, rows in group.items():
        for role in rows:
            b, _ = s0_pair(m, report, platform, role, folder, seen)
            require(b['profile'] not in profiles and b['actor'].strip().casefold() not in actors.values(), 'S0 profile reuse or target change')
            actors[(platform,role)] = b['actor'].strip().casefold()
            if role == 'developer' or platform not in hosts:
                hosts[platform] = b['host']
            profiles.add(b['profile'])
    require(len(set(actors.values())) == len(actors), 'S0 independent actors')
    return hosts


def s0_packages(m, platform, role, loaded):
    dev = role == 'developer'
    runtime = runtime_name(m,platform)
    client = wave_name(m,platform)
    expected = urls(m)
    online=dev and loaded['loadedSource']=='online'
    files={runtime,channel_name(platform)} if online else {client}
    if dev:
        source = loaded['skillSource']
        require(source == dict(**m['websiteSkill'], http=200, onHost=True, cacheHit=False, sourceOnly=True)
                and source['onHost'] is True and source['cacheHit'] is False and source['sourceOnly'] is True,
                'S0 source acquisition')
    require(set(loaded['downloads'])==files and 'embedded' not in loaded,'S0 latest acquisition path')
    require(loaded['loadedSource']==('online' if online else 'bundled') and type(loaded['runtimeRequests']) is int
            and (loaded['runtimeRequests']>=2 if online else loaded['runtimeRequests']==0),'S0 Runtime source')
    if not online:require(loaded['container']==m['artifacts'][client],'S0 client mismatch')
    require(loaded['runtimeVerification']==expected_receipt(m,platform)
            and verified(m,platform,loaded['runtimeVerification']),'S0 Runtime receipt')
    for name, receipt in loaded['downloads'].items():
        source = {expected[name]}
        require(receipt['url'] in source and receipt['http'] == 200 and receipt['bytes'] == m['sizes'][name]
                and receipt['sha256'] == m['artifacts'][name] and receipt['cacheHit'] is False
                and receipt['onHost'] is True, 'S0 wrong download ' + name)
    channels = CLIENTS[platform] if dev else ('browser',)
    require(loaded['channel'] in channels and loaded['runtime'] == m['engine']
            and loaded['api'] == m['applicationAPI'] and loaded['session'] == m['session']
            and loaded['build'] == (m['repos']['skill'] if dev else m['release'])
            and loaded['architecture'] == ARCH[platform] and loaded['health'] is True
            and digest(loaded['instance']) and type(loaded['installs']) is int and loaded['installs'] == 1 and loaded['reused'] is False,
            'S0 wrong loaded client, engine or cold install')
    require(all(loaded[k] is False for k in ('preinstalled','manualImport','cli','fileTransfer','securityBypass',
                                              'manualPython','extraPython','foreignState')), 'S0 unclean user path')


def s0_results(path, r, folder, trial=False):
    m = manifest(path,trial=trial)
    report = r['preflight']
    vps_gate(m,report,folder)
    seen, installed = set(), set()
    for platform in OS:
        byid = {step['id']:step for step in r['runs'][platform]}
        for role in ROLES:
            bound, after = s0_pair(m,report,platform,role,folder,seen)
            reset = r['reset'][platform][role]
            require(reset['actor'] == bound['actor'] == r['layers']['L2']['journeys'][platform][role]['actor']
                    and reset['mode'] == ('backed-up' if after['actions'] else 'empty')
                    and reset['s0AfterSha256'] == report['s0'][platform][role]['after']['sha256'], 'S0 reset link')
            proofs = r['s0Results'][platform][role]
            cold = s0_proof(folder,proofs['loaded'],dict(bound,stage='loaded',mode='cold'),seen)
            if after['python']=={'present':False}:
                py=cold['python']
                require(platform=='Windows' and role=='player' and py.get('embedded') is True
                        and py['executableSha256']==PORTABLE and py['arch']=='x64'
                        and re.fullmatch('3[.]13[.][0-9]+',py['version']), 'S0 bundled interpreter')
            else:
                require(cold['python']==after['python'],'S0 Python changed')
            require(cold['afterSha256'] == reset['s0AfterSha256']
                    and cold['instance'] not in installed, 'S0 wrong Python, reset or repeated cold install')
            installed.add(cold['instance'])
            s0_packages(m,platform,role,cold)
            dev = role == 'developer'
            first, ready, reuse = ('B.import','B.runtime','B.reuse') if dev else ('A.entry','A.health','A.reuse')
            require(stamp(report['time']) <= byid[first]['start'] <= stamp(cold['time']) <= byid[ready]['end']
                    and byid[ready]['facts']['instance'] == cold['instance'], 'S0 cold run mismatch')
            if dev:
                runtime = byid[ready]['facts']
                require(stamp(cold['time']) >= byid[ready]['start']
                        and runtime['loadedSource']==cold['loadedSource']
                        and runtime['runtimeRequests']==cold['runtimeRequests']
                        and all(runtime[k]==v for k,v in cold['runtimeVerification'].items())
                        and (cold['loadedSource']=='online' or runtime['container']==cold['container']),
                        'S0 creator Runtime evidence mismatch')
                chat = byid['B.host']['facts']
                require(chat['client']==cold['channel'] and chat['resolvedSource'] == cold['skillSource']['url'] and chat['fetchedTreeSha256']==cold['skillSource']['treeSha256']
                        and chat['loadedTreeSha256'] == m['skillEntry']['treeSha256'], 'S0 GitHub installation')
            else:
                require(byid['A.download']['facts']['bodySha'] == m['artifacts'][wave_name(m,platform)],
                        'S0 browser download')
                facts=byid['A.verify']['facts']
                require(facts['container']==cold['container'] and facts['loadedSource']=='bundled'
                        and type(facts['runtimeRequests']) is int and facts['runtimeRequests']==0 and 'member' not in facts and all(facts[k]==v for k,v in cold['runtimeVerification'].items())
                        and verified(m,platform,facts),'S0 Runtime verification mismatch')
                if platform=='Windows':
                    require(facts['container']==m['artifacts'][wave_name(m,'Windows')]
                            and facts['abi']==''.join(cold['python']['version'].split('.')[:2]),'Windows host identity')
            warm = s0_proof(folder,proofs['reuse'],dict(bound,stage='reuse',mode='warm'),seen)
            require(stamp(cold['time']) < stamp(warm['time']) <= stamp(r['layers']['L2']['time'])
                    and byid[reuse]['end'] <= stamp(warm['time']) and warm['coldSha256'] == proofs['loaded']['sha256']
                    and warm['instance'] == cold['instance'] == byid[reuse]['facts']['instance']
                    and all(type(warm[k]) is int and warm[k] == 0 for k in ('installs','downloads')) and warm['cleared'] is False
                    and warm['loadedSource']=='reused' and type(warm['runtimeRequests']) is int and warm['runtimeRequests']==0
                    and warm['independentPermissions'] is True and warm['stoppedCleanly'] is True, 'S0 invalid reuse')
            if not dev:
                require(all(type(warm[k]) is int for k in ('readers','acquisitions','overlapEvents','staleAfterStop'))
                        and warm['secondApp'] is True and warm['readers'] >= 2 and warm['acquisitions'] == 1
                        and warm['overlapEvents'] > 0 and warm['otherReaderContinues'] is True
                        and warm['staleAfterStop'] == 0 and byid['A.secondExit']['end'] <= stamp(warm['time']),
                        'S0 shared lifecycle')
        case_profiles = {a['profile'] for a in report['s0'][platform].values()}
        for scenario in ('noPython','migration','contention'):
            v = s0_proof(folder,r['s0Cases'][platform][scenario],
                         dict(platform=platform,stage=scenario,mode='separate',manifest=report['manifest'],
                              cycle=m['cycle'],release=m['release'],host=bound['host']),seen)
            require(stamp(m['frozenAt']) <= stamp(v['time']) <= stamp(r['layers']['L2']['time'])
                    and digest(v['profile']) and v['profile'] not in case_profiles
                    and v['dataPreserved'] is True, 'S0 separate scenario')
            case_profiles.add(v['profile'])
            if scenario == 'noPython':
                require(v['pythonPresent'] is False and v['runtimePresent'] is False and v['addedPython'] is False,
                        'S0 no Python test must start empty and leave system unchanged')
                if platform=='Windows':
                    require(v['coldInstall']=='PASS' and v['embeddedInterpreter']==PORTABLE
                            and v['client']==m['artifacts'][wave_name(m,'Windows')]
                            and v['loadedSource']=='bundled' and type(v['runtimeRequests']) is int and v['runtimeRequests']==0
                            and 'payload' not in v and v['runtimeVerification']==expected_receipt(m,platform)
                            and verified(m,platform,v['runtimeVerification']) and v['normalFirstOpen'] is True
                            and v['healthy'] is True and v['manualPython'] is False, 'S0 portable Windows test')
                else:
                    require(v['guidanceShown'] is True and v['coldInstall']=='BLOCKED','S0 no Python guidance')
            elif scenario == 'migration':
                require(re.fullmatch(r'[0-9]+(?:[.][0-9]+)+',v['previous']) and v['previous'] != m['engine']
                        and v['current'] == m['engine']
                        and v['rollbackVerified'] is True, 'S0 migration')
            else:
                require(v['busyDetected'] is True and v['forcedStop'] is False and v['retryHealthy'] is True,
                        'S0 conflict recovery')


# Architecture review is a separate receipt. Passing it never supplies UX evidence.
DESIGN = ('goal','invariants3to5Years','nonGoals','generality','extensibility','ownership',
          'interfaces','dependencies','duplication','compatibility','privacySecurity',
          'performance','maintenance','examplesVsLimits')
IMPLEMENTATION = ('source','configuration','fiveInterfaces','distributionReview','designMatch',
                  'extensibility','securityBoundaries')


def architecture(record, path=None, report=None, developers=None):
    def text(x):
        return isinstance(x,str) and x.strip().casefold() not in (
            '', '-', 'pending', 'unknown', 'todo', 'n/a', '待定', '未评审', 'not_run')

    def unique(pairs):
        require(len(dict(pairs))==len(pairs),'duplicate review field')
        return dict(pairs)

    require(record.is_file() and not record.is_symlink(),'A0/A1 missing architecture.json')
    data=json.loads(record.read_bytes(),object_pairs_hook=unique)
    require(data['schema']=='omni.architecture/1' and text(data['requirement']),'A0 review identity')
    seen=set()

    def proof(ref):
        name=ref['file']
        require(text(name) and Path(name).name==name and not any(c in name for c in '/\\:'),
                'architecture evidence path')
        p=record.parent/name
        require(p.is_file() and not p.is_symlink() and p.stat().st_size>0 and
                digest(ref['sha256']) and sha(p)==ref['sha256'] and ref['sha256'] not in seen,
                'architecture evidence missing, changed or reused')
        seen.add(ref['sha256'])

    def review(key, fields):
        item=data[key]
        require(item.get('status')=='PASS' and item.get('blockers')==[],key+' blocked')
        require(all(text(item.get(k)) for k in (*fields,'owner','reviewer','conclusion')),key+' incomplete')
        require(type(item['todos']) is list and all(text(t['owner']) and text(t['task'])
                for t in item['todos']),key+' action owner')
        proof(item['evidence'])
        return stamp(item['time'])

    a=data['A0']
    t0=review('A0',DESIGN)
    require(a['timing']=='beforeDevelopment','A0 retrospective cannot unlock development')
    require(type(a['majorDecision']) is bool,'A0 decision')
    if a['majorDecision']:
        proof(a['userApproval'])
    if path is None:
        return 'A0_READY_ONLY'
    b=data['A1']
    t1=review('A1',IMPLEMENTATION)
    m=load(path)
    require(t0<=stamp(m['frozenAt'])<=t1,'A0/A1 chronology')
    require(all(digest(v,40) for v in b['sourceCommits'].values()) and
            all(digest(v) for v in b['artifacts'].values()) and
            set(b['distribution'])=={'OmniRuntime','OmniSkill'} and
            all(digest(v,40) for v in b['distribution'].values()),'A1 missing release pins')
    require(b['manifest']==sha(path) and b['sourceCommits']==m['sourceCommits'] and
            set(b['sourceCommits'])==REPOS and b['artifacts']==m['artifacts'] and b['artifacts']
            and b['distribution']==m['distribution'] and b['distribution'],'A1 candidate drift')
    authors=b['developers']
    require(type(authors) is list and authors and all(map(text,authors)), 'A1 developers')
    if developers is not None:
        require(set(developers)==set(authors),'A1 developer list drift')
    require(b['reviewer'].strip().casefold() not in
            {x.strip().casefold() for x in [*authors,a['reviewer'],a['owner']]},'A1 independent reviewer')
    pairs=set()
    rejected=False
    for case in b['cases']:
        require(all(text(case.get(k)) for k in ('app','input','model','expected','observed'))
                and case['expected']==case['observed']==case['outcome'],'A1 case result')
        proof(case['evidence'])
        if case['outcome']=='ACCEPT':
            pairs.add(tuple(case[k].strip().casefold() for k in ('app','input','model')))
        else:
            require(case['outcome']=='REJECT' and text(case['incompatibility']),'A1 rejection reason')
            rejected=True
    require(rejected and len(pairs)>=2,'A1 two distinct positives and an incompatible example')
    if report is not None:
        require(report.get('architecture')==sha(record) and stamp(report['time'])>=t1,
                'A1 preflight mismatch or predated review')
    return 'A1_READY_ONLY'


def architecture_preflight(path, report, folder, developers=None):
    return architecture(folder/'architecture.json', path, report, developers)


def trial_start(path, report, folder):
    architecture_preflight(path,report,folder)
    m, key, when = entries(path, report, trial=True)
    require(report['mode'] == 'trial' and m['scope'] == 'public-test-preview', 'internal only')
    require(report['runnerSha256'] == sha(Path(__file__)), 'trial runner drift')
    require(report['health'] == dict(url=m['origin']+'/health', http=200, release=m['release']),
            'different live backend')
    require(report['access'] in ({'Mac':'local','Windows':route} for route in WIN_ROUTES)
            and all(j['host']['access']==report['access']['Windows']
                    for j in report['s0'].get('Windows',{}).values()), 'real desktop routes')
    for item in report['downloads'].values():
        require(stamp(m['frozenAt']) <= stamp(item['time']) <= when, 'stale download')
    s0_start(m, report, folder)
    return dict(decision='TRIAL_START', manifest=key, release=m['release'], cycle=m['cycle'],
                runnerSha256=report['runnerSha256'], formalApproval=False,
                nativeResults='COLLECT_SEPARATELY', Q09='NOT_ASSESSED')


def preflight(path, report, folder):
    architecture_preflight(path,report,folder)
    require(report.get('mode', 'formal') == 'formal', 'trial receipt cannot approve formal release')
    m, key, when = entries(path, report)
    require(report['status'] == 'PASS',
            'formal native evidence required')
    hosts = s0_start(m, report, folder)
    seen = set()
    for platform in OS:
        v = report['systems'][platform]
        if platform == 'Windows':
            windows_desktop(v)
        require(all(v[k] == value for k, value in hosts[platform].items()), 'S0 preflight host changed')
        require(v['access'] in (WIN_ROUTES if platform=='Windows' else ('local',)), 'native desktop')
        for field in ('publicGitHub', 'readmeOnly', 'exampleGranted', 'exampleEvent', 'exampleRevoked',
                      'normalFirstOpen', 'cleanInstall', 'guiReady', 'physicalOS'):
            require(v[field] is True, platform + ' ' + field)
        for field in ('checkout', 'manualPython', 'securityBypass', 'fixture', 'preinstalled'):
            require(v[field] is False, platform + ' ' + field)
        proof = v['proof']
        p = (folder / proof['file']).resolve(strict=True)
        require(not Path(proof['file']).is_absolute() and p.is_relative_to(folder.resolve())
                and sha(p) == proof['sha256'] and proof['sha256'] not in seen, 'preflight receipt')
        seen.add(proof['sha256'])
        require(load(p) == dict(platform=platform, manifest=key, cycle=m['cycle'], time=report['time'],
                                downloads=report['downloads'], checks={k: v[k] for k in v if k != 'proof'}),
                'preflight receipt binding')
    return when


def roles(r, when):
    require(stamp(r['layers']['L1']['time']) <= when < stamp(r['layers']['L2']['time']), 'L1 before allocation')
    require(r['layers']['L3']['reviewedRun'] == r['cycle'], 'same run review')
    leases = [a for a in r['desktopLeases'] if a['owner'] in ('Mac-developer','Mac-player')]
    ends={}
    for lease in leases:
        slot=lease.get('resources',{}).get('desktop')
        require(ends.get(slot,when)<=lease['start'],'Mac desktop overlap')
        ends[slot]=lease['end']
        require(lease['owner'] == 'Mac-'+lease['role'] and lease['role'] in ROLES and when <= lease['start'] < lease['end']
                <= stamp(r['layers']['L2']['time']) and lease['otherRuntimeReset'] is False, 'exclusive Mac desktop')
    for j in (r['layers']['L2']['journeys'][p][role] for p in OS for role in ROLES):
        require(type(j['executionMs']) is int and j['executionMs'] > 0 and type(j['guiRestarts']) is int
                and j['guiRestarts'] >= 0 and j['firstBlock'].strip() and j['waitSeconds'] >= 0, 'efficiency')
    for platform in OS:
        rows = r['runs'][platform]
        for row in rows:
            require(row['start'] >= when, 'preflight before novice')
            if platform == 'Mac':
                require(any(a['role'] == row['role'] and a['start'] <= row['start'] < row['end'] <= a['end']
                            for a in leases), 'desktop lease')
        f = {row['id']: row['facts'] for row in rows}
        require(f['A.select']['realFirst'] is True and f['A.select']['autoFallback'] is False, 'real first')
        for k in ('A.random', 'A.replay'):
            require(f[k]['userSelected'] is True, 'explicit source')
        for k in ('B.runtime', 'A.runtime'):
            require(f[k]['manualPython'] is False and f[k]['api'] == '1.0', 'shared API')
        require(f['A.launch']['normalFirstOpen'] is True and f['B.play']['cardOnly'] is False
                and f['B.submit']['createdThisCycle'] is True, 'real handoff')


# Q09-P. Validate all four independent owners and both handoffs, after S0.
DIRECTIONS = {'Win-Mac': ('Windows','Mac'), 'Mac-Win': ('Mac','Windows')}
CROSS_STEPS = 'catalog download select consent play result exit revoked'.split()


def check_signal(source,f):
    """Observed input from the normal device picker, independent of hardware certification."""
    require(source in ('physical','virtual','licensed-replay') and f['observedSource']==source
            and f['sourceVisible'] is True and f['qualityPassed'] is True and f['unit']=='uV'
            and type(f['hz']) is int and f['hz']>0 and type(f['sampleCount']) is int
            and f['sampleCount']>0 and digest(f['dataProof']), 'missing observed input')
    mapping=f['mapping']
    require(isinstance(mapping,dict) and mapping and
            all(re.fullmatch('[A-Z][A-Z0-9]{0,11}',site) and not re.fullmatch('CH[0-9]+',site)
                and isinstance(channel,str) and channel.strip() and channel.strip().lower() not in
                ('none','unknown','n/a','mock','fixture','test','placeholder','-')
                for site,channel in mapping.items()) and len(set(mapping.values()))==len(mapping),
            'missing sample mapping')
    require(f['physicalVerified'] is (source=='physical'),'device evidence mismatch')
    if source=='licensed-replay':
        require(digest(f['dataset']) and f['licensed'] is True,'licensed replay')


def parallel(m,r,folder,when):
    import math, unicodedata
    def name(v):
        k = unicodedata.normalize('NFKC', v).strip().casefold()
        require(k and k not in ('unknown','n/a','-','mock','fixture','test','none'), 'P missing identity')
        return k
    def timeval(t):
        return type(t) in (int,float) and math.isfinite(t) and when <= t <= finish
    layers = r['layers']
    finish = stamp(layers['L2']['time'])
    jobs = layers['L2']['journeys']
    pair = r['cross']
    require(set(jobs)==set(OS) and all(set(s)==set(ROLES) for s in jobs.values())
            and set(pair)==set(DIRECTIONS), 'P four roles and two directions')
    members = {name(x) for x in r['developers']} | {name(layers[x]['actor']) for x in ('L1','L3')}
    tasks, accounts, storage, seen, occupied = set(), set(), set(), set(), {}
    sessions, apps, releases, assignment, completed = set(), set(), {}, {}, []
    frozen = dict(manifest=r['manifest'],cycle=m['cycle'],release=m['release'],change=m['change'])
    require(r['cycle']==m['cycle'] and r['manifest']==r['preflight']['manifest'], 'P wrong freeze')
    def once(bucket,k):
        require(k not in bucket,'P duplicate worker, profile, session, task or evidence')
        bucket.add(k)
    def register(j):
        once(members,name(j['actor']))
        once(tasks,name(j['task']))
        require(j['status']=='PASS' and j['unassisted'] is True and j['normalEntry'] is True,
                'P incomplete role or assisted shortcut')
    def profile(j):
        for key,bucket in [('accountId',accounts),('coldDir',storage),('warmDir',storage)]:
            require(digest(j[key]),'P scoped profile or directory hash')
            once(bucket,j[key])
    def machine(j,os,base):
        host = base['host']
        require(j['targetName']==host['targetName'] and j['access']==host['access']
                and j['platform']==os and j['physicalOS'] is True and j['cli'] is False
                and j['transfer'] is False and j['bypass'] is False, 'P native route')
        if os=='Windows':
            windows_desktop(host)
            require(j['controller']==host['controller'],'P Windows controller')
        else:
            require(j['access']=='local','P Mac local input')
        return dict(actor=j['actor'],task=j['task'],platform=os,targetName=j['targetName'],
                    accountId=j['accountId'],controller=j['controller'])
    def allocation(j,binding,intervals,label,proof):
        leases=[a for a in r['desktopLeases'] if a['owner']==label]
        require(proof['leases']==leases,'P unbound lease')
        resources = j['resources']
        require(set(resources)=={'desktop','runtime','data','device'}
                and all(digest(x) for x in resources.values()),'P resource identities')
        assignment[label]=(binding,resources,intervals)
    for os in OS:
        rows=r['runs'][os]
        q={i['id']:i for i in rows}
        creator,player=jobs[os]['developer'],jobs[os]['player']
        public=q['B.share']
        item=public['releaseId']
        require(q['B.submit']['facts']['publisherId']==creator['accountId'],'P publisher mismatch')
        app,ver,package=item.split('/')
        require(re.fullmatch(r'[a-z][a-z0-9.-]+',app) and re.fullmatch(r'\d+\.\d+\.\d+',ver)
                and digest(package) and public['entry']==m['origin']+'/a/'+app+'/'+ver,
                'P exact public link')
        once(apps,app)
        once(apps,package)
        author=public['facts']['author']
        require(isinstance(author,str) and bool(author.strip()),'P missing public author')
        require(q['B.submit']['facts']['createdThisCycle'] is True and
                q['B.share']['end'] <= q['B.visitor']['start'], 'P publish before consumption')
        for step in ('B.submit','B.visible','B.share','B.visitor','B.download','B.play','A.result','A.revoke','B.exit'):
            v=q[step]
            require(v['releaseId']==item and v['facts']['author']==author,'P author and release handoff')
        require(q['B.download']['facts']['digest']==package and q['A.result']['facts']['completed'] is True
                and q['A.revoke']['facts']['deniedAfterExit'] is True,'P play and revoke')
        for k in ('A.consent','A.reauthorize'):
            once(sessions,name(q[k]['facts']['session']))
        releases[os]=(item,package,author,public)
        for role in ROLES:
            j=jobs[os][role]
            register(j)
            profile(j)
            base=r['preflight']['s0'][os][role]
            bound=machine(j,os,base)
            owned=[x for x in rows if x['role']==role]
            require(owned and base['actor']==j['actor']==r['reset'][os][role]['actor'] and
                    all(x['actor']==j['actor'] and x['task']==j['task'] and x['os']==os for x in owned),
                    'P S0 or per-step worker mismatch')
            if role=='developer':
                require(q['B.host']['facts']['client'] in CLIENTS[os],'P host')
            else:
                require(j['opener']==('Explorer' if os=='Windows' else 'Finder')
                        and q['A.launch']['facts']['normalFirstOpen'] is True, 'P OS launcher')
            refs=r['s0Results'][os][role]
            proof=s0_proof(folder,j['receipt'],dict(**frozen,**bound,role=role,profile=base['profile'],
                coldDir=j['coldDir'],warmDir=j['warmDir'],resources=j['resources'],
                loaded=refs['loaded']['sha256'],reuse=refs['reuse']['sha256'],releaseId=item,author=author,
                rows=[v['sha256'] for v in owned],firstBlock=j['firstBlock']),seen)
            require(timeval(proof['submitted']) and proof['submitted']>=owned[-1]['end']
                    and stamp(load(folder/refs['reuse']['file'])['time'])<=proof['submitted'],
                    'P reporting before completion')
            completed.append(proof['submitted'])
            allocation(j,bound,owned,os+'-'+role,proof)
    verifier=r['crossWorker']
    register(verifier)
    require(verifier['independent'] is True,'P independent fifth worker')
    barrier=max(completed)
    for label,(src,dst) in DIRECTIONS.items():
        j=pair[label]
        require(j['status']=='PASS' and j['actor']==verifier['actor'] and j['task']==verifier['task']
                and j['from']==src and j['platform']==dst, 'P wrong direction')
        profile(j)
        base=r['preflight']['s0'][dst]['player']
        bound=machine(j,dst,base)
        item,package,author,public=releases[src]
        wave=wave_name(m,dst)
        runtime=runtime_name(m,dst)
        payload=s0_proof(folder,j['receipt'],dict(**frozen,**bound,direction=label,releaseId=item,
                author=author,sourceWorker=jobs[src]['developer']['task'],share=public['sha256'],
                entry=public['entry'],http=200,anonymous=True,origin=m['origin'],session=m['session'],
                wave=m['artifacts'][wave],runtime=m['artifacts'][runtime],digest=package,
                resources=j['resources'],coldDir=j['coldDir'],warmDir=j['warmDir'],
                opener='Explorer' if dst=='Windows' else 'Finder'),seen)
        require(payload['browser'] in (('Edge','Chrome','Firefox') if dst=='Windows' else ('Safari','Chrome','Firefox'))
                and payload['native'] is True and payload['normalTrust'] is True
                and payload['cacheOnly'] is False and payload['userSelected'] is True
                and payload['realFirst'] is True and payload['autoFallback'] is False
                and payload['qualityPassed'] is True and payload['explicitConsent'] is True
                and payload['completed'] is True and payload['exited'] is True
                and payload['deniedAfterExit'] is True and payload['observedAfterExit']==0
                and type(payload['observedAfterExit']) is int
                and type(payload['durationMs']) is int and payload['durationMs']>0
                and digest(payload['inputProof']) and payload['source'] in ('physical','virtual','licensed-replay'),
                'P cross device, game and exit')
        require(isinstance(payload['outcome'],str) and payload['outcome'].strip() and
                payload['inputProof']==j['shots']['select']['sha256'] and payload['source']==payload['observedSource'],
                'P result, source or input mismatch')
        once(sessions,name(payload['grant']))
        check_signal(payload['source'],payload)
        steps=payload['steps']
        require([x['id'] for x in steps]==CROSS_STEPS and set(j['shots'])==set(CROSS_STEPS),'P cross order')
        last=barrier
        for v in steps:
            f=j['shots'][v['id']]
            require(v['status']=='PASS' and timeval(v['start']) and timeval(v['end']) and
                    last<=v['start']<v['end'] and v['sha256']==f['sha256'],'P early cross or stale step')
            last=v['end']
            p=Path(f['file'])
            path=(folder/p).resolve(strict=True)
            require(not p.is_absolute() and '..' not in p.parts and path.is_relative_to(folder.resolve())
                    and path.is_file() and path.stat().st_size>2048 and sha(path)==v['sha256'],'P cross shot')
            with path.open('rb') as fp:
                require(fp.read(8).startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8\xff')),'P cross pixels')
            once(seen,v['sha256'])
        allocation(j,bound,steps,label,payload)
        require(payload['durationMs'] <= round(1000*(steps[5]['end']-steps[4]['start'])),
                'P inconsistent play duration')
    for lease in r['desktopLeases']:
        binding,resources,intervals=assignment[lease['owner']]
        start,end=lease['start'],lease['end']
        require(timeval(start) and timeval(end) and start<end and
                lease['actor']==binding['actor'] and lease['task']==binding['task']
                and lease['resources']==resources and lease['authorized'] is True and
                lease['otherRuntimeReset'] is False and lease['userInterrupted'] is False
                and lease['released'] is True and type(lease['waitMs']) is int and lease['waitMs']>=0,
                'P unsafe lease')
        if lease['waitMs']:
            require(lease['resumedAt']==start and timeval(lease['blockedAt'])
                    and round((start-lease['blockedAt'])*1000)==lease['waitMs'],'P blocked/resumed')
        if lease['owner'] in DIRECTIONS:require(start>=barrier,'P premature fifth worker')
        locks={'actor:'+name(binding['actor']),'input:'+name(binding['controller']),
               'target:'+name(binding['targetName'])+':'+resources['desktop'],*resources.values()}
        for resource in locks:
            slots=occupied.setdefault(resource,[])
            require(all(end<=a or start>=b for a,b in slots),'P shared resource conflict')
            slots.append((start,end))
    for label,(_,_,intervals) in assignment.items():
        leases=[x for x in r['desktopLeases'] if x['owner']==label]
        require(all(any(a['start']<=v['start']<v['end']<=a['end'] for a in leases)
                    for v in intervals),'P missing exclusive lease')


def verify(path, record):
    r = load(record)
    architecture_preflight(path,r['preflight'],record.parent,r['developers'])
    when = preflight(path, r['preflight'], record.parent)
    roles(r, when)
    s0_results(path, r, record.parent)
    parallel(load(path),r,record.parent,when)


if __name__ == '__main__':
    try:
        args = sys.argv[1:]
        mode = args.pop(0) if args and args[0].startswith('--') else '--formal'
        if mode in ('--a0','--a1'):
            require(len(args)==(1 if mode=='--a0' else 2),'A0 record or A1 release record')
            record=Path(args[-1])
            release=Path(args[0]) if mode=='--a1' else None
            decision=architecture(record,release)
            if release is not None:
                manifest(release,trial=True)
            print(json.dumps(dict(decision=decision,architecture=sha(record),Q09='NOT_ASSESSED')))
            sys.exit(0)
        require(mode in ('--trial','--formal','--s0','--trial-s0-result','--trial-p-result') and len(args)==2, 'use [--trial|--formal|--s0|--trial-s0-result|--trial-p-result] release.json report.json')
        path, report = map(Path, args)
        if mode == '--s0':
            one = load(report)
            architecture_preflight(path,one,report.parent)
            m, key, when = entries(path, one, trial=True)
            require(one['mode'] == 'trial' and m['scope'] == 'public-test-preview'
                    and one['runnerSha256'] == sha(Path(__file__)), 'S0 internal scope')
            require(one['health'] == dict(url=m['origin']+'/health', http=200, release=m['release'])
                    and all(stamp(m['frozenAt']) <= stamp(v['time']) <= when for v in one['downloads'].values()),
                    'S0 test site drift')
            s0_start(m, one, report.parent, single=True)
            print(json.dumps(dict(decision='S0_READY_ONLY',manifest=key,Q09='NOT_ASSESSED')))
        elif mode == '--trial-p-result':
            import runpy
            r=load(report)
            architecture_preflight(path,r['preflight'],report.parent,r['developers'])
            trial_start(path,r['preflight'],report.parent)
            m=manifest(path,trial=True)
            require(r['manifest']==sha(path) and r['cycle']==m['cycle'],'P trial identity')
            when=stamp(r['preflight']['time'])
            roles(r,when)
            s0_results(path,r,report.parent,trial=True)
            parallel(m,r,report.parent,when)
            q=Path(__file__).with_name('q09.py')
            require(sha(q)==m['entryGate'] and not m.get('SYNTHETIC_CONTRACT_TEST_ONLY'),'P current gate')
            verify=runpy.run_path(str(q))
            verify['verify_shape'](path,report)
            verify['seal'](path,report)
            print(json.dumps(dict(decision='P_TRIAL_EVIDENCE_ONLY',formalApproval=False)))
        elif mode == '--trial-s0-result':
            r = load(report)
            trial_start(path, r['preflight'], report.parent)
            require(r['manifest'] == sha(path) and r['cycle'] == r['preflight']['cycle'],
                    'S0 trial results identity')
            s0_results(path, r, report.parent)
            print(json.dumps(dict(decision='S0_EVIDENCE_ONLY',Q09='NOT_ASSESSED',
                                  noPythonInstall={'Mac':'BLOCKED','Windows':'PORTABLE_EVIDENCE_ONLY'}, formalApproval=False)))
        elif mode == '--trial':
            print(json.dumps(trial_start(path, load(report), report.parent), sort_keys=True))
        else:
            preflight(path, load(report), report.parent)
            print('Formal native evidence eligible for review. Full Q09 and Q08 still required.')
    except Exception as exc:
        sys.exit('Q09 BLOCKED ' + str(exc))
