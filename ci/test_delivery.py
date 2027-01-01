"""Contract self-test with fabricated receipts in a discarded directory. Never acceptance."""
from pathlib import Path
import copy
import datetime as dt
import json
import runpy
import sys
import tempfile
import unittest

gate = runpy.run_path(str(Path(__file__).with_name('delivery.py')))


def token(s):
    return gate['hashlib'].sha256(s.encode()).hexdigest()


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()


def receipt(root, name, v):
    p = root / name
    p.write_text(json.dumps(v, sort_keys=True))
    return dict(file=name, sha256=gate['sha'](p))


def setup_vps(root, report, m):
    # Deliberately synthetic evidence for the verifier only.
    start=int(gate['stamp'](m['frozenAt']))
    ts=int(gate['stamp'](report['time']))
    common=dict(host='wave-test.aicompare.club', platform='VPS',dbInode=100,
                interpreter='/usr/bin/python3.12',bindings=['127.0.0.1:19881'],state='PASS',
                **{k:[] for k in gate['VPS_EMPTY']})
    prev=token('old')
    before=dict(**common,ts=start-10,pid=101,processes=[101],target='/srv/wave-test/rc-'+prev[:16],
                active=prev,cohort=token('prior-release'),assetLock=token('prior-lock'),retained=['1234abcd'])
    after=dict(**common,ts=ts,pid=102,processes=[102],target='/srv/wave-test/rc-'+report['manifest'][:16],
               active=report['manifest'],cohort=m['release'],assetLock=m['assetLock'],
               retained=['1234abcd','rc-'+prev[:16]])
    refs=report['vps']=dict(before=receipt(root,'vps-before',before),after=receipt(root,'vps-after',after))
    transition=dict(status='PASS',scope='wave-test.service',manifest=report['manifest'],
                    cycle=m['cycle'],release=m['release'],host=common['host'],dbInode=common['dbInode'],
                    beforeSha256=refs['before']['sha256'],afterSha256=refs['after']['sha256'],
                    backupSha256=token('backup'),restorePlanSha256=token('restore'),backupAt=start,
                    switchedAt=start,dataPreserved=True,rollbackPreserved=True,destructiveCleanup=False)
    refs['transition']=receipt(root,'vps-transition',transition)


def setup_s0(root, report, m):
    start, end = gate['stamp'](m['frozenAt']), gate['stamp'](report['time'])
    t = lambda x: iso(start+(end-start)*x)
    setup_vps(root, report, m)
    report['s0'] = {}
    for platform in gate['OS']:
        group = report['s0'][platform] = {}
        for role in gate['ROLES']:
            prefix = platform+role
            host = dict(arch=gate['ARCH'][platform], desktopOperable=True)
            if platform == 'Windows':
                host.update(access='UU', controller='office-mac', expectedTarget='test-pc',
                            osBuild='Windows 11 26100.1', connected=True, targetName='test-pc')
            else:
                host.update(access='local', osBuild='macOS 15.2 24C101', targetName='test-mac')
            row = group[role] = dict(profile=token(prefix),host=host,actor='novice-'+prefix,mode='cold')
            common = dict(**row,platform=platform,role=role,cycle=m['cycle'],release=m['release'],
                          commits=m['sourceCommits'],manifest=report['manifest'],status='PASS')
            fields = dict.fromkeys(gate['PROTECTED'],False)
            packages = {k:[] for k in gate['ACTIVE']+gate['STORED']}
            before = dict(common, **fields, stage='before', nativeOS=True, inventoryComplete=True,
                          inventory=copy.deepcopy(packages), time=t(.1),
                          python=dict(arch=host['arch'],version='3.13.2' if platform=='Windows' else '3.12.5',
                                      executableSha256=token('python-'+prefix), compatible=True))
            after = dict(before, stage='after', activeCount=0, remainingBytes=0, inventory=packages, scope='test-account', time=t(.8), actions={})
            if role == 'developer':
                after.update(backup=token(prefix+'backup'), restore=token(prefix+'restore'),
                             accountAndDataIncluded=True, backupAt=t(.25), actionsAt=t(.4))
                for resource in before['inventory']:
                    ident = token(prefix+resource)
                    before['inventory'][resource].append(dict(identity=ident,owner='authorized-test',
                                                              releasedForTest=True,version='1.0'))
                    method = 'release' if resource in gate['ACTIVE'] else 'backup-isolate'
                    after['actions'][ident] = dict(method=method,verified=True,authorization=token(ident))
            row['before'] = receipt(root,prefix+'-before',before)
            after['beforeSha256'] = row['before']['sha256']
            row['after'] = receipt(root,prefix+'-after',after)


def followups(root, report, m):
    t0 = gate['stamp'](report['time'])
    dt1 = dt.datetime.now(dt.timezone.utc).timestamp()-t0
    t = lambda f: t0+dt1*f
    actor = {p:{k:dict(actor='novice-'+p+k) for k in gate['ROLES']} for p in gate['OS']}
    r = dict(preflight=report,s0Results={},s0Cases={},reset={},runs={},
             layers={'L2':dict(journeys=actor,time=iso(t(.99)))})
    for platform in gate['OS']:
        r['reset'][platform], r['runs'][platform], r['s0Results'][platform] = {}, [], {}
        for role in gate['ROLES']:
            dev = role=='developer'
            prefix = platform+role
            b, after = gate['s0_pair'](m, report,platform,role,root,set())
            h = report['s0'][platform][role]['after']['sha256']
            reset = dict(actor=b['actor'],mode='backed-up' if dev else 'empty',s0AfterSha256=h)
            r['reset'][platform][role] = reset
            rt = gate['runtime_name'](m,platform)
            channel=gate['channel_name'](platform)
            cli = gate['wave_name'](m,platform)
            downloads = {n:dict(http=200,url=gate['urls'](m)[n],bytes=m['sizes'][n],cacheHit=False,
                               sha256=m['artifacts'][n],onHost=True) for n in ((rt,channel) if dev else (cli,))}
            cold = dict(b,mode='cold',stage='loaded',status='PASS',downloads=downloads,
                        channel=({'Mac':'WorkBuddy','Windows':'OpenCode'}[platform] if dev else 'browser'),
                        afterSha256=h,runtime=m['engine'],architecture=gate['ARCH'][platform],api=m['applicationAPI'],
                        build=m['repos']['skill'] if dev else m['release'],session=m['session'],python=after['python'],
                        installs=1,instance=token('install'+prefix),health=True,reused=False,time=iso(t(.25)),
                        preinstalled=False,manualImport=False,cli=False,fileTransfer=False,securityBypass=False,
                        manualPython=False,extraPython=False,foreignState=False)
            cold.update(loadedSource='online' if dev else 'bundled',runtimeRequests=2 if dev else 0)
            if dev:cold['skillSource']=dict(**m['websiteSkill'],http=200,onHost=True,cacheHit=False,sourceOnly=True)
            if not dev:cold['container']=m['artifacts'][cli]
            cold.update(runtimeVerification=gate['expected_receipt'](m,platform))
            refs = r['s0Results'][platform][role] = dict(loaded=receipt(root,prefix+'-loaded',cold))
            warm = dict(b,mode='warm',stage='reuse',status='PASS',time=iso(t(.9)),loadedSource='reused',runtimeRequests=0,coldSha256=refs['loaded']['sha256'],
                        instance=cold['instance'],installs=0,downloads=0,cleared=False,independentPermissions=True,
                        stoppedCleanly=True,secondApp=True,readers=2,acquisitions=1,overlapEvents=10,
                        otherReaderContinues=True,staleAfterStop=0)
            refs['reuse'] = receipt(root,prefix+'-reuse',warm)
            steps = ('B.host','B.import','B.runtime','B.reuse') if dev else (
                     'A.entry','A.download','A.health','A.reuse','A.secondExit')
            if not dev:
                facts=dict(cold['runtimeVerification'],loadedSource='bundled',runtimeRequests=0,container=cold['container'])
                if platform=='Windows':facts.update(container=m['artifacts'][gate['wave_name'](m,'Windows')],abi=''.join(cold['python']['version'].split('.')[:2]))
                r['runs'][platform].append(dict(id='A.verify',facts=facts))
            for i,step in enumerate(steps):
                facts = dict(instance=cold['instance'],resolvedSource=m['websiteSkill']['url'],fetchedTreeSha256=m['skillEntry']['treeSha256'],
                             loadedTreeSha256=m['skillEntry']['treeSha256'],bodySha=m['skillEntry']['treeSha256'] if dev else m['artifacts'][cli])
                if dev:facts['client']=cold['channel']
                if step=='B.runtime':
                    facts.update(cold['runtimeVerification'],loadedSource='online',runtimeRequests=2)
                r['runs'][platform].append(dict(id=step,start=t(i*.1),end=t((i+1)*.1),facts=facts))
        cases = r['s0Cases'][platform] = {}
        for name,values in {
          'noPython':dict(pythonPresent=False,runtimePresent=False,addedPython=False,
                          guidanceShown=True,coldInstall='BLOCKED'),
          'migration':dict(previous='1.0', current=m['engine'],rollbackVerified=True),
          'contention':dict(busyDetected=True,forcedStop=False,retryHealthy=True)}.items():
            data = dict(values,mode='separate',status='PASS',time=iso(t(.75)),dataPreserved=True,
                        stage=name,host=b['host'],profile=token('aux'+platform+name),manifest=report['manifest'],
                        platform=platform,cycle=m['cycle'],release=m['release'])
            if platform=='Windows' and name=='noPython':
                data.update(coldInstall='PASS',healthy=True,normalFirstOpen=True,manualPython=False,
                            embeddedInterpreter=gate['PORTABLE'],client=m['artifacts'][gate['wave_name'](m,'Windows')],
                            loadedSource='bundled',runtimeRequests=0,runtimeVerification=gate['expected_receipt'](m,platform))
            cases[name] = receipt(root,platform+name,data)
    return r


def architecture_fixture(path, report, root):
    """Fabricated unit evidence only, confined to the temporary test folder."""
    m=gate['load'](path)
    def evidence(label):
        f=root/('unit-'+label+'.txt')
        f.write_text('Synthetic structural check: '+label)
        return dict(file=f.name,sha256=gate['sha'](f))
    def review(label,fields):
        return dict({k:'example '+k for k in fields},time=m['frozenAt'],status='PASS',todos=[],
                    owner='author',reviewer=label,conclusion='structural only',blockers=[],evidence=evidence(label))
    a=review('designer',gate['DESIGN'])
    a.update(timing='beforeDevelopment',majorDecision=False)
    b=review('independent',gate['IMPLEMENTATION'])
    b.update(manifest=gate['sha'](path),developers=['author'],sourceCommits=m['sourceCommits'],
             distribution=m['distribution'],artifacts=m['artifacts'],cases=[])
    for i,result in enumerate(['ACCEPT','ACCEPT','REJECT']):
        b['cases'].append(dict(app='case'+str(i),input='sites'+str(i),model='rule'+str(i),
                expected=result,observed=result,outcome=result,incompatibility='reference',
                evidence=evidence('case'+str(i))))
    record=root/'architecture.json'
    record.write_text(json.dumps(dict(schema='omni.architecture/1',requirement='unit',A0=a,A1=b)))
    report['architecture']=gate['sha'](record)
    return record


class ArchitectureGate(unittest.TestCase):
    def test_architecture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            m=dict(frozenAt=dt.datetime.now(dt.timezone.utc).isoformat(),
                   sourceCommits={n:token(n)[:40] for n in gate['REPOS']},
                   distribution={'OmniRuntime':token('engine')[:40],'OmniSkill':token('package')[:40]},
                   artifacts={'test.zip':token('asset')})
            path=root/'release.json'
            path.write_text(json.dumps(m))
            rep=dict(time=m['frozenAt'])
            record=architecture_fixture(path,rep,root)
            original=gate['load'](record)
            validate=gate['architecture']
            self.assertEqual(validate(record),'A0_READY_ONLY')
            self.assertEqual(validate(record,path,rep,['author']),'A1_READY_ONLY')
            for stage,field,value in [('A0','timing','retrospective'),('A0','nonGoals',''),
                ('A0','majorDecision',True),('A0','status','NOT_RUN'),('A1','reviewer','author'),
                ('A1','manifest',token('old')),('A1','distribution',{}),('A1','artifacts',{}),
                ('A1','sourceCommits',{}),('A1','blockers',['scope']),('A1','status','BLOCKED'),
                ('A1','cases',original['A1']['cases'][:2]),('A1','cases',original['A1']['cases'][1:])]:
                case=copy.deepcopy(original)
                case[stage][field]=value
                record.write_text(json.dumps(case))
                with self.subTest(field=field), self.assertRaises((ValueError,KeyError)):
                    validate(record,path)
            record.write_text(json.dumps(original))
            with self.assertRaises(ValueError):validate(record,path,rep,['other'])
            with self.assertRaises(ValueError):validate(record,path,dict(rep,architecture=token('stale')))
            (root/'unit-case0.txt').write_text('changed')
            with self.assertRaises(ValueError):validate(record,path)
            record.unlink()
            with self.assertRaises(ValueError):validate(record,path)


def reject_bundled(test,path,m,folder):
    import zipfile
    name=gate['wave_name'](m,'Windows')
    if name.endswith('.exe'):
        target=folder/name
        target.write_bytes(path.read_bytes()[:-1])
        with test.assertRaises(ValueError):gate['check_wave'](target,m)
        for key in (gate['channel_name']('Windows'),gate['runtime_name'](m,'Windows')):
            changed=copy.deepcopy(m)
            changed['artifacts'][key]=token('other')
            with test.assertRaises(ValueError):gate['check_wave'](path,changed)
        return
    with zipfile.ZipFile(path) as z:parts={i.filename:(i,z.read(i)) for i in z.infolist()}
    for member in ['portable/payload.zip','portable/renamed.exe','portable/desktop.py','portable/Wave.exe',
                   'portable/support/Python312/python.exe','portable/support/Python313/python.exe',
                   'portable/runtime-fallback/'+gate['channel_name']('Windows'),
                   'portable/runtime-fallback/'+gate['runtime_name'](m,'Windows')]:
        target=folder/'rebound.zip'
        with zipfile.ZipFile(target,'w') as z:
            for n,(info,raw) in parts.items():
                z.writestr(info,b'damaged' if member==n else raw)
            if member not in parts:z.writestr(member,b'untrusted')
        changed=copy.deepcopy(m)
        changed['artifacts'][name]=gate['sha'](target)
        changed['sizes'][name]=target.stat().st_size
        with test.assertRaises(ValueError):gate['check_wave'](target,changed)


def reject_envelope(test,raw,platform,version):
    if test.m['runtimeLatest'][platform]['schema']==gate['OFFICIAL']:
        verify=gate['frozen_latest']
        verify(raw,test.m,platform)
        for bad in (raw+b' ',b'{}',b'{"signature":"","payload":""}'):
            with test.assertRaises(ValueError):verify(bad,test.m,platform)
        return
    import base64
    verify=gate['verify_latest']
    verify(raw,platform,version)
    for name in ('signature','payload'):
        obj=json.loads(raw)
        data=bytearray(base64.b64decode(obj[name]))
        data[-1]^=1
        obj[name]=base64.b64encode(data).decode()
        with test.assertRaises(ValueError):verify(json.dumps(obj).encode(),platform,version)
    for p,v in [(platform,'0.0.0.0'),('Windows' if platform=='Mac' else 'Mac',version)]:
        with test.assertRaises(ValueError):verify(raw,p,v)
    with test.assertRaises(ValueError):verify(b'{}',platform,version)


class TestS0(unittest.TestCase):
    def setUp(self):
        self.path = Path(sys.argv[1]).resolve()
        self.m = m = gate['manifest'](self.path)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        t = (gate['stamp'](m['frozenAt'])+dt.datetime.now(dt.timezone.utc).timestamp())/2
        self.report = dict(time=iso(t),manifest=gate['sha'](self.path))
        architecture_fixture(self.path,self.report,self.root)
        setup_s0(self.root,self.report,m)
        self.row = self.report['s0']['Windows']['developer']

    def check(self):
        return gate['s0_start'](self.m,self.report,self.root)

    def reject(self,ref,field,value,check):
        raw = gate['load'](self.root/ref['file'])
        original = dict(ref)
        try:
            if value is None:
                del raw[field]
            else:
                raw[field] = value
            ref.update(receipt(self.root,'mutated',raw))
            with self.subTest(field=field,value=str(value)[:80]), self.assertRaises((ValueError,KeyError)):
                check()
        finally:
            ref.update(original)

    def test_clean_and_single_machine(self):
        self.check()
        sub = dict(self.report,s0={'Windows':{'developer':self.row}})
        gate['s0_start'](self.m,sub,self.root,single=True)
        with self.assertRaises(ValueError):
            gate['s0_start'](self.m,sub,self.root)
        with self.assertRaises(ValueError):
            gate['s0_start'](self.m,self.report,self.root,single=True)
        for field,bad in [('targetName','other'),('osBuild','Windows 11'),('access','local'),
                          ('controller','other'),('connected',False),('desktopOperable',False)]:
            host = self.row['host']
            with self.subTest(uu=field), self.assertRaises(ValueError):
                gate['windows_desktop'](dict(host,**{field:bad}))
            with self.assertRaises(ValueError):
                gate['windows_desktop']({k:v for k,v in host.items() if k!=field})

    def test_new_routes(self):
        direct=dict(self.row['host'],access='direct',controller='windows-codex')
        gate['windows_desktop'](direct)
        for changes in [dict(access='UU'),dict(controller='office-mac'),dict(connected=False),
                        dict(osBuild='fake'),dict(desktopOperable=False),dict(targetName='wrong')]:
            with self.assertRaises(ValueError):gate['windows_desktop'](dict(direct,**changes))

    def test_vps_required(self):
        refs=self.report['vps']
        for key in refs:
            with self.assertRaises((ValueError,KeyError)):
                gate['s0_start'](self.m,dict(self.report,vps={k:v for k,v in refs.items() if k!=key}),self.root)
        for phase in ['before','after']:
            for key,val in [*( (k,['residual']) for k in gate['VPS_EMPTY'] ), ('state','BLOCKED'),
                             ('interpreter','/tmp/python'),('bindings',['*:19881']),('host','another.test'),
                             ('processes',[101,102]),('dbInode',101),('platform','Mac'),('ts',0),
                             ('target','/srv/wave-test/old'),('active',token('unrelated'))]:
                self.reject(refs[phase],key,val,self.check)
        for key,val in [('cycle',token('other')),('backupAt',1),('switchedAt',0),
                        ('host','old'),('status','NOT_RUN'),('manifest',token('old')),
                        ('dataPreserved',False),('rollbackPreserved',False),('destructiveCleanup',True),
                        ('backupSha256',None),('restorePlanSha256',''),('afterSha256',token('wrong'))]:
            self.reject(refs['transition'],key,val,self.check)
        # Rebind hashes after mutation so the test exercises semantics as well as receipt digest checks.
        raw=gate['load'](self.root/refs['after']['file'])
        tr=gate['load'](self.root/refs['transition']['file'])
        for changes in [dict(retained=[]),dict(cohort=token('drift')),dict(assetLock=token('old')),
                        dict(pid=101,processes=[101]),dict(dbInode=201),dict(caches=['cache']),dict(timers=['bad'])]:
            rr=dict(refs,after=receipt(self.root,'bad-after',dict(raw,**changes)))
            rr['transition']=receipt(self.root,'rebinding',dict(tr,afterSha256=rr['after']['sha256']))
            with self.assertRaises(ValueError):
                gate['vps_gate'](self.m,dict(self.report,vps=rr),self.root)

    def test_windows_latest(self):
        m=self.m
        path=next(self.path.parent/n/gate['wave_name'](m,'Windows') for n in ('public/clients','artifacts')
                  if (self.path.parent/n/gate['wave_name'](m,'Windows')).is_file())
        gate['check_wave'](path,m)
        reject_bundled(self,path,m,self.root)
        for platform in gate['OS']:
            archive=gate['wave_name'](m,platform)
            candidate=next(self.path.parent/n/archive for n in ('public/clients','artifacts') if (self.path.parent/n/archive).is_file())
            gate['check_wave'](candidate,m,platform)
            raw=(self.path.parent/'artifacts'/gate['channel_name'](platform)).read_bytes()
            reject_envelope(self,raw,platform,m['engine'])

    def test_signed_load(self):
        m=self.m
        r=followups(self.root,self.report,m)
        p=r['s0Results']['Windows']['player']['loaded']
        loaded=gate['load'](self.root/p['file'])
        check=lambda x:gate['s0_packages'](m,'Windows','player',x)
        check(loaded)
        for key,val in [('platform','mac-arm64'),('version','old'),('relay',token('old')),('manifest',token('old')),
                        ('digest',token('old')),('indexSha256',token('old')),(gate['verification_field'](m,'Windows'),False),('bytes',1)]:
            with self.assertRaises(ValueError):
                check(dict(loaded,runtimeVerification=dict(loaded['runtimeVerification'],**{key:val})))
        with self.assertRaises(ValueError):check(dict(loaded,embedded=True))
        for bad in [dict(loadedSource='online'),dict(runtimeRequests=1),dict(runtimeRequests=False),dict(container=token('wrong'))]:
            with self.assertRaises(ValueError):check(dict(loaded,**bad))
        for name in loaded['downloads']:
            with self.assertRaises(ValueError):check(dict(loaded,downloads={k:v for k,v in loaded['downloads'].items() if k!=name}))
        cold=gate['load'](self.root/r['s0Results']['Windows']['developer']['loaded']['file'])
        gate['s0_packages'](m,'Windows','developer',dict(cold,channel='Codex'))
        with self.assertRaises(ValueError):gate['s0_packages'](m,'Windows','developer',dict(cold,channel='Terminal'))

    def test_missing_old_or_warm(self):
        after = self.row['after']
        for field,bad in [('commits',{}),('cycle',token('old')),('manifest',token('old')),
                          ('stage','before'),('mode','warm'),('status','NOT_RUN'),('backup',None),
                          ('activeCount',1),('remainingBytes',4),('accountAndDataIncluded',False),('restore',None),('actions',{}),
                          ('beforeSha256',token('other')),('inventoryComplete',False),
                          ('time','2000-01-01T00:00:00Z'),('python',{}),('nativeOS',False)]:
            self.reject(after,field,bad,self.check)
        for field in gate['PROTECTED']:
            self.reject(after,field,True,self.check)
        self.row['mode'] = 'warm'
        with self.assertRaises(ValueError):
            self.check()

    def test_each_resource_missing_or_active(self):
        after = self.row['after']
        inventory = gate['load'](self.root/after['file'])['inventory']
        for key in inventory:
            with self.subTest(kind=key):
                self.reject(after,'inventory',dict(inventory,**{key:['leftover']}),self.check)
                self.reject(after,'inventory',{k:v for k,v in inventory.items() if k!=key},self.check)

    def test_cli_preflight(self):
        import subprocess
        m = self.m
        t = self.report['time']
        rep = dict(self.report,mode='trial',access={'Mac':'local','Windows':'UU'},cycle=m['cycle'],
                   release=m['release'],websiteSkill=m['websiteSkill'],readmeSha256=m['sdk']['README.md'],
                   readmeCommit=m['distribution']['OmniRuntime'],skillGuide=m['skillEntry']['guideCommit'],
                   skillPrompt=m['skillEntry']['promptHashes'][0],skillSourceEvidence=dict(**m['websiteSkill'],http=200,browserVisible=True),
                   runnerSha256=gate['sha'](Path(__file__).with_name('delivery.py')),
                   health=dict(url=m['origin']+'/health',http=200,release=m['release']),
                   downloads={n:dict(url=u,http=200,bytes=m['sizes'][n],sha256=m['artifacts'][n],time=t)
                              for n,u in gate['urls'](m).items()})
        def execute(mode, value, ok, text):
            payload=self.root/'in.json'
            payload.write_text(json.dumps(value))
            run=subprocess.run([sys.executable,'-IB',str(Path(__file__).with_name('delivery.py')),
                                mode,str(self.path),str(payload)],capture_output=True,text=True)
            self.assertEqual(run.returncode == 0,ok,run.stderr)
            self.assertIn(text,run.stdout+run.stderr)
        execute('--trial',rep,True,'TRIAL_START')
        result = dict(followups(self.root,rep,m),manifest=rep['manifest'],cycle=m['cycle'])
        execute('--trial-s0-result',result,True,'S0_EVIDENCE_ONLY')
        del result['s0Cases']['Windows']['noPython']
        execute('--trial-s0-result',result,False,'Q09 BLOCKED')
        one = dict(rep,s0={'Windows':{'developer':self.row}})
        execute('--s0',one,True,'S0_READY_ONLY')
        execute('--trial',one,False,'Q09 BLOCKED')
        self.row['host']['connected']=False
        execute('--s0',one,False,'Q09 BLOCKED')
        self.row['host']['connected']=True
        del self.row['before']
        execute('--s0',one,False,'Q09 BLOCKED')

    def test_foreign_and_unauthorized(self):
        before, after = self.row['before'], self.row['after']
        raw = gate['load'](self.root/before['file'])
        for key in ('device','process','runtime','modelCache'):
            previous = copy.deepcopy(raw)
            previous['inventory'][key][0]['owner']='someone-else'
            with self.assertRaises(ValueError):
                gate['s0_inventory'](previous,False)
        actions = gate['load'](self.root/after['file'])['actions']
        actions[token('Windowsdeveloperprocess')]['method']='kill-all'
        self.reject(after,'actions',actions,self.check)

    def test_proof_integrity_and_location(self):
        ref = self.row['before']
        p = self.root/ref['file']
        link = self.root/'link'
        link.symlink_to(p)
        ref['file'] = link.name
        with self.assertRaises(ValueError):
            self.check()
        ref['file'] = p.name
        p.write_text('changed')
        with self.assertRaises(ValueError):
            self.check()

    def test_cold_and_reuse(self):
        r = followups(self.root,self.report,self.m)
        check = lambda: gate['s0_results'](self.path,r,self.root)
        check()
        for osname in gate['OS']:
            for role in gate['ROLES']:
                refs = r['s0Results'][osname][role]
                ref = refs['loaded']
                for field,bad in [('architecture','wrong'),('runtime','previous'),('mode','warm'),('build','old'),
                                  ('manualPython',True),('preinstalled',True),('fileTransfer',True),('cli',True),
                                  ('health',False),('reused',True),('installs',2),('session','stale')]:
                    self.reject(ref,field,bad,check)
                downloads = gate['load'](self.root/ref['file'])['downloads']
                for name in downloads:
                    for field,bad in [('sha256',token('wrong')),('bytes',1),('cacheHit',True),('http',404),
                                      ('onHost',False),('url','file:///old')]:
                        changed = copy.deepcopy(downloads)
                        changed[name][field]=bad
                        self.reject(ref,'downloads',changed,check)
                for field,bad in [('mode','cold'),('downloads',1),('installs',1),('cleared',True),
                                  ('instance',token('new')),('independentPermissions',False),('coldSha256','old')]:
                    self.reject(refs['reuse'],field,bad,check)
            for field,bad in [('readers',1),('acquisitions',2),('overlapEvents',0),('secondApp',False),
                              ('staleAfterStop',1),('otherReaderContinues',False)]:
                self.reject(refs['reuse'],field,bad,check)
            cases = r['s0Cases'][osname]
            for key,field,bad in [('noPython','coldInstall','PASS' if osname=='Mac' else 'BLOCKED'),('noPython','addedPython',True),
                                  ('contention','forcedStop',True),('migration','rollbackVerified',False)]:
                self.reject(cases[key],field,bad,check)


class TestDelivery(unittest.TestCase):
    def test_contract(self):
        path = Path(sys.argv[1]).resolve()
        m = gate['manifest'](path)
        now = dt.datetime.now(dt.timezone.utc)
        mid = now - dt.timedelta(seconds=1)
        start = gate['stamp'](m['frozenAt'])
        when = (start + now.timestamp()) / 2
        mid = dt.datetime.fromtimestamp(when, dt.timezone.utc)
        key = gate['sha'](path)
        report = dict(manifest=key, cycle=m['cycle'], release=m['release'], status='PASS', time=mid.isoformat(),
                      skillGuide=m['skillEntry']['guideCommit'], readmeCommit=m['distribution']['OmniRuntime'],
                      readmeSha256=m['sdk']['README.md'], websiteSkill=m['websiteSkill'],
                      skillPrompt=m['skillEntry']['promptHashes'][0],skillSourceEvidence=dict(**m['websiteSkill'],http=200,browserVisible=True), downloads={}, systems={})
        for name, url in gate['urls'](m).items():
            report['downloads'][name] = dict(url=url, http=200, sha256=m['artifacts'][name], bytes=m['sizes'][name])
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            architecture_fixture(path,report,root)
            setup_s0(root, report, m)
            for osname in gate['OS']:
                checks = dict(access='UU' if osname == 'Windows' else 'local', publicGitHub=True, readmeOnly=True,
                              exampleGranted=True, exampleEvent=True, exampleRevoked=True,
                              normalFirstOpen=True, cleanInstall=True, guiReady=True, physicalOS=True,
                              checkout=False, manualPython=False, securityBypass=False, fixture=False, preinstalled=False)
                checks.update(report['s0'][osname]['developer']['host'])
                f = root / osname
                f.write_text(json.dumps(dict(platform=osname, manifest=key, cycle=m['cycle'], time=report['time'],
                                             downloads=report['downloads'], checks=checks)))
                report['systems'][osname] = dict(checks, proof=dict(file=osname, sha256=gate['sha'](f)))
            check = gate['preflight']
            check(path, report, root)
            # Receipt binding still covers optional fields when present.
            for val in (None,False,True):
                extra=copy.deepcopy(report)
                for platform in gate['OS']:
                    fields=extra['systems'][platform]
                    fields.update(engineSigned=val,waveSigned=val)
                    file=root/(platform+'-optional')
                    signed=json.loads((root/platform).read_bytes())
                    signed['checks'].update(engineSigned=val,waveSigned=val)
                    file.write_text(json.dumps(signed))
                    fields['proof']=dict(file=file.name,sha256=gate['sha'](file))
                check(path,extra,root)
            trial=dict(copy.deepcopy(report),mode='trial',access={'Mac':'local','Windows':'UU'},
                       runnerSha256=gate['sha'](Path(__file__).with_name('delivery.py')),
                       health=dict(url=m['origin']+'/health',http=200,release=m['release']))
            trial.pop('systems')
            trial.pop('status')
            for item in trial['downloads'].values():item['time']=mid.isoformat()
            allowed=gate['trial_start'](path,trial,root)
            self.assertEqual(allowed['decision'],'TRIAL_START')
            self.assertFalse(allowed['formalApproval'])
            self.assertRaises((ValueError,KeyError), gate['trial_start'],path,dict(trial,s0={}),root)
            for field,value in [('mode','formal'),('runnerSha256','0'*64),
                                ('access',{'Mac':'local','Windows':'simulator'}),
                                ('health',dict(trial['health'],release='old')),
                                ('manifest','old'),('cycle','old'),('skillGuide','old')]:
                with self.subTest(trial=field),self.assertRaises(ValueError):
                    gate['trial_start'](path,dict(trial,**{field:value}),root)
            with self.assertRaises(ValueError):
                check(path,dict(report,mode='trial'),root)
            for field,value in [('sha256','1'*64),('http',404),('bytes',0),('url','https://example.org/'),
                                ('curlCode',18),('time','2019-01-01T00:00:00Z')]:
                bad=copy.deepcopy(trial)
                bad['downloads'][gate['wave_name'](m,'Windows')][field]=value
                with self.subTest(download=field),self.assertRaises(ValueError):
                    gate['trial_start'](path,bad,root)
            with self.assertRaises(ValueError):
                original=json.loads(path.read_bytes())
                original['setupTags']={'Windows':'latest'}
                for fname in ('contract.json','automation.json','assets.lock'):
                    (root/fname).write_bytes((path.parent/fname).read_bytes())
                (root/'release.json').write_text(json.dumps(original))
                gate['manifest'](root/'release.json')
            for k in report:
                with self.subTest(field=k), self.assertRaises((KeyError, ValueError)):
                    check(path, {i: j for i, j in report.items() if i != k}, root)
            for osname, values in report['systems'].items():
                for k in values:
                    if k == 'proof':
                        continue
                    bad = copy.deepcopy(report)
                    bad['systems'][osname][k] = not values[k]
                    with self.subTest(system=osname, field=k), self.assertRaises(ValueError):
                        check(path, bad, root)
            for name in report['downloads']:
                bad = copy.deepcopy(report)
                bad['downloads'][name]['sha256'] = '0' * 64
                with self.subTest(name=name), self.assertRaises(ValueError):
                    check(path, bad, root)
            for k in ['hardware', 'rule', 'platforms', 'websiteSkill', 'sizes', 'automationSha256', 'frozenAt',
                      'release', 'skillSource', 'engine', 'delivery', 'kit', 'shared_link', 'sourceCommits']:
                with self.subTest(manifest=k), self.assertRaises((KeyError, ValueError)):
                    old = root / 'release.json'
                    for f in ['automation.json', 'contract.json', 'assets.lock']:
                        (root / f).write_bytes((path.parent / f).read_bytes())
                    old.write_text(json.dumps({i: j for i, j in m.items() if i != k}))
                    gate['manifest'](old)
            (root / 'Windows').write_text('reused')
            with self.assertRaises(ValueError):
                check(path, report, root)

    def test_roles(self):
        a, b = gate['ROLES']
        layers = {'L1': {'time': '2020-01-01T00:00:00Z'}, 'L3': {'reviewedRun': 'cycle'},
                  'L2': {'time': '2020-01-01T00:02:00Z', 'journeys': {
                      who: dict(executionMs=10, guiRestarts=0, waitSeconds=0, firstBlock='none') for who in (a, b)}}}
        layers['L2']['journeys']={p:copy.deepcopy(layers['L2']['journeys']) for p in gate['OS']}
        at = gate['stamp'](layers['L1']['time']) + 1
        rows = [dict(id=k, facts=f, role=who, start=at+i, end=at+i+1) for i, (k, who, f) in enumerate([
            ('B.runtime', a, dict(manualPython=False, api='1.0')), ('B.submit', a, dict(createdThisCycle=True)),
            ('A.launch', b, dict(normalFirstOpen=True)), ('A.runtime', b, dict(manualPython=False, api='1.0')),
            ('A.select', b, dict(realFirst=True, autoFallback=False)), ('A.random', b, dict(userSelected=True)),
            ('A.replay', b, dict(userSelected=True)), ('B.play', b, dict(cardOnly=False))])]
        r = dict(layers=layers, cycle='cycle', runs=dict(Mac=rows, Windows=rows),
                 desktopLeases=[dict(start=at, end=at+2, owner='Mac-developer',role=a, otherRuntimeReset=False),
                                dict(start=at+2, end=at+8, owner='Mac-player',role=b, otherRuntimeReset=False)])
        test = gate['roles']
        test(r, at)
        for key, value in [('start', at), ('end', at+6), ('otherRuntimeReset', True), ('role', a)]:
            bad = copy.deepcopy(r)
            bad['desktopLeases'][1][key] = value
            with self.assertRaises(ValueError):
                test(bad, at)
        for i, row in enumerate(rows):
            for field, value in row['facts'].items():
                bad = copy.deepcopy(r)
                bad['runs']['Mac'][i]['facts'][field] = not value
                with self.assertRaises(ValueError):
                    test(bad, at)
        for key in ('executionMs', 'guiRestarts', 'waitSeconds'):
            bad = copy.deepcopy(r)
            bad['layers']['L2']['journeys']['Mac'][a][key] = -1
            with self.assertRaises(ValueError):
                test(bad, at)


class TestParallel(unittest.TestCase):
    def setUp(self):
        from hashlib import sha256
        import struct,zlib
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=root=Path(tmp.name)
        self.m=m=gate['manifest'](Path(sys.argv[1]).resolve())
        self.t=t=1609459200
        digest=gate['sha'](Path(sys.argv[1]))
        frozen=dict(manifest=digest,cycle=m['cycle'],release=m['release'],change=m['change'])
        self.r=r=dict(manifest=digest,cycle=m['cycle'],developers=['staff'],
            layers={'L1':dict(actor='check'),'L3':dict(actor='review'),'L2':dict(actor='coord',time=iso(t+160),journeys={})},
            preflight=dict(manifest=digest,s0={}),reset={},runs={},cross={},desktopLeases=[],s0Results={})
        def shot(tag):
            def chunk(k,d):return struct.pack('>I',len(d))+k+d+struct.pack('>I',zlib.crc32(k+d))
            p=root/tag
            p.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',240,240,8,0,0,0,0))+
                          chunk(b'tEXt',b'Test\0Synthetic '+tag.encode())+
                          chunk(b'IDAT',zlib.compress((b'\0'+bytes(range(240)))*240,0))+chunk(b'IEND',b''))
            return dict(file=tag,sha256=gate['sha'](p))
        def worker(k):
            return dict(actor='worker-'+k,task='job-'+k,status='PASS',normalEntry=True,unassisted=True)
        def assign(label,os,worker,lo,hi):
            pc=os=='Windows'
            bound=dict(actor=worker['actor'],task=worker['task'],platform=os,targetName='test-'+os,
                controller='office-mac' if pc else 'other-mac',accountId=token(label+'-account'))
            resources={k:token(os+'-'+k) for k in ('runtime','data','desktop','device')}
            private=dict(resources=resources,coldDir=token(label+'-cold'),warmDir=token(label+'-warm'))
            j=dict(bound,**private,status='PASS',normalEntry=True,unassisted=True,physicalOS=True,
                   transfer=False,cli=False,bypass=False,opener='Explorer' if pc else 'Finder',access='UU' if pc else 'local')
            r['desktopLeases'].append(dict(owner=label,task=j['task'],actor=j['actor'],resources=resources,
              start=lo,end=hi,authorized=True,otherRuntimeReset=False,userInterrupted=False,released=True,waitMs=0))
            return j,dict(**frozen,**bound,**private,status='PASS',leases=[r['desktopLeases'][-1]])
        apps={}
        for os in gate['OS']:
            rows=r['runs'][os]=[]
            jobs=r['layers']['L2']['journeys'][os]={}
            r['reset'][os],r['preflight']['s0'][os],r['s0Results'][os]={},{},{}
            author='author-'+os
            release='lab.post.'+os.lower()+'/1.0.0/'+token(os)
            for n,role in enumerate(gate['ROLES']):
                label=os+'-'+role
                start=t+10+20*n
                j,proof=assign(label,os,worker(label),start,start+20)
                host=dict(targetName=j['targetName'],access=j['access'])
                if os=='Windows':
                    host.update(controller='office-mac',connected=True,desktopOperable=True,
                                expectedTarget=j['targetName'],osBuild='Windows 11 26100')
                r['preflight']['s0'][os][role]=dict(actor=j['actor'],profile=token(label),host=host)
                r['reset'][os][role]=dict(actor=j['actor'])
                r['s0Results'][os][role]=dict(loaded=dict(sha256=token(label+'-load')),
                    reuse=receipt(root,label+'reuse',dict(time=iso(start+18),label=label)))
                owned=[]
                steps='B.host B.submit B.visible B.share' if not n else 'B.visitor A.launch B.download A.consent B.play A.result A.revoke B.exit A.reauthorize'
                for i,k in enumerate(steps.split()):
                    f=dict(author=author,publisherId=j['accountId'],client='WorkBuddy' if os=='Mac' else 'OpenCode',createdThisCycle=True,
                           digest=token(os),normalFirstOpen=True,completed=True,deniedAfterExit=True,session=label+k)
                    owned.append(dict(id=k,actor=j['actor'],task=j['task'],os=os,start=start+i,end=start+i+1,role=role,
                         releaseId=release,sha256=token(label+k),facts=f,entry=m['origin']+'/a/'+release.rsplit('/',1)[0]))
                rows.extend(owned)
                if not n:apps[os]=(release,author,owned[-1])
                j.update(firstBlock='none')
                proof.update(role=role,profile=token(label),loaded=token(label+'-load'),reuse=r['s0Results'][os][role]['reuse']['sha256'],
                     releaseId=release,author=author,rows=[v['sha256'] for v in owned],submitted=start+19,firstBlock='none')
                j['receipt']=receipt(root,label,proof)
                jobs[role]=j
        verifier=r['crossWorker']=dict(worker('cross'),independent=True)
        for i,(label,(src,dst)) in enumerate(gate['DIRECTIONS'].items()):
            start=t+60+30*i
            j,proof=assign(label,dst,verifier,start,start+20)
            release,author,share=apps[src]
            j['from']=src
            j['shots']={k:shot(label+k) for k in gate['CROSS_STEPS']}
            steps=[dict(id=k,start=start+n,end=start+n+1,sha256=j['shots'][k]['sha256'],status='PASS')
                   for n,k in enumerate(gate['CROSS_STEPS'])]
            proof.update(direction=label,releaseId=release,author=author,sourceWorker=share['task'],share=share['sha256'],
                entry=share['entry'],http=200,anonymous=True,origin=m['origin'],session=m['session'],
                wave=m['artifacts'][gate['wave_name'](m,dst)],runtime=m['artifacts'][gate['runtime_name'](m,dst)],
                digest=token(src),opener=j['opener'],browser='Safari' if dst=='Mac' else 'Edge',native=True,normalTrust=True,
                cacheOnly=False,userSelected=True,realFirst=True,autoFallback=False,qualityPassed=True,explicitConsent=True,
                completed=True,exited=True,deniedAfterExit=True,durationMs=900,observedAfterExit=0,inputProof=j['shots']['select']['sha256'],
                sourceVisible=True,hz=250,unit='uV',mapping={'O1':'CH1'},sampleCount=225,
                dataProof=token(label+'data'),physicalVerified=False,
                outcome='finished in 900 ms',observedSource='virtual',grant='test-session-'+label,source='virtual',steps=steps)
            j['receipt']=receipt(root,label,proof)
            r['cross'][label]=j

    def run_gate(self,r):
        gate['parallel'](self.m,r,self.root,self.t)

    def reject(self,r):
        with self.assertRaises((KeyError,ValueError,TypeError)):self.run_gate(r)

    def test_four_plus_fifth(self):
        self.run_gate(self.r)
        original=self.r['layers']['L2']['journeys']
        for os in gate['OS']:
            for role in gate['ROLES']:
                r=copy.deepcopy(self.r)
                del r['layers']['L2']['journeys'][os][role]
                self.reject(r)
        for key,value in [('task','job-Mac-player'),('actor','WORKER-Mac-player'),('actor','staff'),('actor','review'),
                          ('access','local'),('controller','wrong'),('physicalOS',False),('transfer',True),
                          ('status','BLOCKED'),('accountId',original['Mac']['player']['accountId']),
                          ('warmDir',original['Mac']['developer']['coldDir'])]:
            r=copy.deepcopy(self.r)
            r['layers']['L2']['journeys']['Windows']['player'][key]=value
            self.reject(r)
        for key,value in [('independent',False),('task','job-Mac-player'),('actor','worker-Mac-player')]:
            r=copy.deepcopy(self.r);r['crossWorker'][key]=value;self.reject(r)
        for d in gate['DIRECTIONS']:
            r=copy.deepcopy(self.r);del r['cross'][d];self.reject(r)

    def test_coordinator_roster(self):
        qc=runpy.run_path(str(Path(__file__).with_name('q09.py')))
        recorded=qc['worker_plan'](self.r)
        self.assertEqual(len(recorded),6)
        for field in ('actor','task','accountId','controller','resources','coldDir','warmDir'):
            v=copy.deepcopy(self.r)
            v['layers']['L2']['journeys']['Mac']['developer'][field]='substitution'
            self.assertNotEqual(recorded,qc['worker_plan'](v))

    def test_cross_receipts(self):
        for d in gate['DIRECTIONS']:
            previous=gate['load'](self.root/d)
            r=copy.deepcopy(self.r)
            r['cross'][d]['receipt']=receipt(self.root,'physical',dict(previous,source='physical',
                observedSource='physical',physicalVerified=True))
            self.run_gate(r)
            for omitted in gate['CROSS_STEPS']:
                r=copy.deepcopy(self.r)
                del r['cross'][d]['shots'][omitted]
                self.reject(r)
            for field,value in [('session','old'),('manifest',token('old')),('cycle',token('old')),('wave',token('old')),
              ('runtime',token('old')),('change',token('old')),('digest',token('wrong')),('author','other'),
              ('releaseId','old'),('platform','Linux'),('entry','http://localhost'),('sourceWorker','stale'),
              ('browser','terminal'),('status','NOT_RUN'),('source','virtual-only'),('opener','CLI'),('native',False),
              ('autoFallback',True),('userSelected',False),('qualityPassed',False),('explicitConsent',False),('exited',False),
              ('deniedAfterExit',False),('observedAfterExit',1),('completed',False),('steps',previous['steps'][1:]),
              ('steps',previous['steps'][::-1]),('grant','Mac-playerA.consent'),('durationMs',20001),('sampleCount',0),('mapping',{}),('dataProof','fake'),('observedSource','physical'),('source','physical'),('source','licensed-replay')]:
                r=copy.deepcopy(self.r)
                r['cross'][d]['receipt']=receipt(self.root,'changed',dict(previous,**{field:value}))
                self.reject(r)
            for field,value in [('platform','other'),('from','other'),('status','FAIL'),('task','job-X'),('cli',True),('shots',{})]:
                r=copy.deepcopy(self.r);r['cross'][d][field]=value;self.reject(r)
            r=copy.deepcopy(self.r)
            previous['steps'][0]['start']=self.t+20
            r['cross'][d]['receipt']=receipt(self.root,'changed',previous)
            self.reject(r)
        r=copy.deepcopy(self.r);r['runs']['Mac'][1]['facts']['publisherId']=token('old');self.reject(r)
        r=copy.deepcopy(self.r);r['cross']['Mac-Win']['receipt']=r['cross']['Win-Mac']['receipt'];self.reject(r)

    def update_lease(self,r):
        j=r['layers']['L2']['journeys']['Mac']['player']
        original=gate['load'](self.root/j['receipt']['file'])
        original['leases']=[r['desktopLeases'][1]]
        j['receipt']=receipt(self.root,'changed-lease',original)

    def test_resource_conflict(self):
        for field,value in [('start',self.t+21),('end',self.t+32),('otherRuntimeReset',True),('userInterrupted',True),
                            ('released',False),('waitMs',5000),('authorized',False)]:
            r=copy.deepcopy(self.r);r['desktopLeases'][1][field]=value
            self.update_lease(r)
            self.reject(r)
        r=copy.deepcopy(self.r);del r['desktopLeases'][0];self.reject(r)
        r=copy.deepcopy(self.r);r['desktopLeases'][-2]['start']=self.t+45;self.reject(r)
        r=copy.deepcopy(self.r)
        first=r['desktopLeases'][1]
        first.update(waitMs=1000,blockedAt=first['start']-1,resumedAt=first['start'])
        self.update_lease(r)
        self.run_gate(r)


if __name__ == '__main__':
    unittest.main(argv=sys.argv[:1], verbosity=2)
