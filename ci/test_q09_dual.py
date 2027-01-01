"""Synthetic local structure controls only. Never export these as acceptance evidence."""
from pathlib import Path
import tempfile,json,copy,hashlib,struct,zlib,runpy
base=Path(__file__).parent
g=runpy.run_path(str(base/'q09.py'))
def digest(x):return hashlib.sha256(str(x).encode()).hexdigest()
def png(tag):
 def chunk(k,d):return struct.pack('>I',len(d))+k+d+struct.pack('>I',zlib.crc32(k+d))
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',240,240,8,0,0,0,0))+chunk(b'tEXt',b'Test\0Synthetic '+tag.encode())+chunk(b'IDAT',zlib.compress((b'\0'+bytes(range(240)))*240,0))+chunk(b'IEND',b'')
def test_dual():
 with tempfile.TemporaryDirectory() as directory:
    d=Path(directory);mf=d/'m.json';report=d/'r.json'
    def write(o,key,content):
        p=d/key;p.write_bytes(content)
        o.update(file=key,sha256=g['sha'](p))
    r=json.loads((base/'q09-template.json').read_text())
    art={n:digest(n) for n in ('OmniWave-Mac.zip','OmniWave-Windows.exe','OmniRuntime-1-mac-arm64.zip','OmniRuntime-1-windows-x64.exe',
        'omni-runtime-api1-windows-x64.json','omni-runtime-api1-mac-arm64.json','OmniRuntime-API-1.0-preview.3.zip')}
    art['OmniWave-Windows.exe']=g['delivery']['V3_EXE']
    m=dict(engine='1',rule='Q09/1.5',release=digest('release'),cycle=digest('cycle'),frozenAt='2021-01-01T00:00:00Z',artifacts=art,platforms=['Mac','Windows'],hardware=False,publicOrigins=['example.org'],repos={k:digest(k)[:40] for k in ['wave','cloud','runtime','website','skill']},websiteSkill=dict(url='https://github.com/Omni-Intel/OmniSkill/tree/'+digest('skill')[:40]+'/skills/omni-eeg',commit=digest('skill')[:40],treeSha256=digest('loaded')))
    m['runtimeLatest']={p:dict(schema='omni.runtime.latest/2') for p in m['platforms']}
    m.update(origin='https://example.org',waveCloudTrees={k:digest(k+'-tree')[:40] for k in ('website','cloud')})
    m['repos']['website']=m['repos']['cloud']
    m['sizes']={k:400 if 'Windows' in k else 200 for k in art}
    link=m['websiteSkill']['url']
    m['skillEntry']=dict(promptHashes=[],treeSha256=digest('loaded'))
    mf.write_text(json.dumps(m))
    r.update(developers=['author'],cycle=m['cycle'],manifest=g['sha'](mf),status='PASS',humanReview=True,cold=True,hardDefects=0,score=90)
    for i,(k,l) in enumerate(r['layers'].items()):
        l.update(actor=k,status='PASS',manifest=r['manifest'],time='2021-01-01T0%d:00:01Z'%i)
        write(l,k,k.encode())
    a,b,c=[r['layers'][n] for n in ('L1','L2','L3')]
    a['cases']=dict.fromkeys(a['cases'],'PASS')
    b.update(independentAI=True,clean=True,goalOnly=True,normalTrust=True,unassisted=True)
    for os,jobs in b['journeys'].items():
        for k,j in jobs.items():
            j.update(actor=os+k,kind='independent-ai',newSession=True,firstBlock='none',help=0,switches=0,waitSeconds=0,completion=1)
            write(j,os+k,png(os+k))
        jobs['developer']['steps']=['%02d'%i for i in range(1,6)]
    c.update(simplicity='review',beginner='review',recovery='review',repetition='review',hierarchy='review')
    r['reset']={}
    states={
        'B.submit':'submitted','B.review':'rules-passed','B.approve':'approved',
        'B.visible':'public','B.share':'shared','B.visitor':'anonymous-visible',
        'B.download':'verified','B.play':'playing','A.cancel':'cancelled-clean',
        'A.offline':'bundle-error-visible','A.retry':'retried','A.runtime':'installed-atomically',
        'A.resume':'device-picker-resumed','A.dropout':'signal-lost-rejected',
        'A.restart':'recovered','A.upgrade':'previous-data-preserved','A.deny':'no-access',
        'A.mismatch':'blocked','B.dropout':'signal-lost-rejected','B.retry':'recovered',
        'B.rollback':'prior-state-restored'}
    def receipt(item,key):
        write(item,key,json.dumps({x:v for x,v in item.items() if x not in ('file','sha256')}).encode())
    for os,rows in r['runs'].items():
        runtime=g['runtime_name'](m,os)
        target={'Mac':'mac-arm64','Windows':'windows-x64'}[os]
        size=m['sizes'][runtime]
        r['reset'][os]={}
        for role in ('developer','player'):
            name=os+'-'+role
            prep=dict(actor=os+role,manifest=r['manifest'],cycle=m['cycle'],noActiveUsers=True,
                      noUserDataTouched=True,clean=True,runtimePresent=False,clientStatePresent=False,
                      scope=name+' synthetic profile',strategy='separate disposable profile',
                      restore='discard synthetic profile',before='synthetic inspection',after='empty profile',
                      mode='empty' if role=='developer' else 'backed-up')
            if role=='player':prep['backup']=name+' synthetic backup'
            for phase in ('before','after'):
                key=name+'-'+phase
                write(prep.setdefault(phase+'Evidence',{}),key,key.encode())
            r['reset'][os][role]=prep
        for k,x in c['screens'][os].items():
            x.update(points=[18,18,14,9,13,9,9],hardDefects=0);write(x,os+k,png(os+k))
        app='one'
        for n,item in enumerate(rows):
            k=item['id'];tag=os+k
            if k=='A.second':app='two'
            t=1609459210+(1600 if os=='Windows' else 0)+n*20
            item.update(status='PASS',actor=os+item['role'],cycle=r['cycle'],manifest=r['manifest'],start=t,end=t+15,mode='native-user',capture='native-user',physicalOS=True,os=os,remote='UU' if os=='Windows' else 'local',browser='Safari' if os=='Mac' else 'Edge',transport='internet',entry=link if k=='B.github' else 'https://example.org/store',source='licensed-replay' if k=='A.replay' else 'virtual',assisted=False,clicks=1,attempts=1,backs=0,copies=0,waitMs=0,explicit=True,healthy=True,componentPresent=k!='A.absent',downloads=0,installs=int(k=='A.runtime'),received=100,total=size,accessAfterExit=False,releaseId='lab.example.'+app+'/1.0.0/'+digest(app),artifact=digest('loaded') if item['role']=='developer' else art[g['wave_name'](m,os)],runtime=art[runtime])
            for key in 'input output result firstBlock friction repeatedFields copy switches recovery hardware'.split():item[key]='synthetic control'
            write(item['screenshot'],tag+'.png',png(tag))
            f=item['facts']={}
            if k in ('B.share','B.visitor'):item['entry']=m['origin']+'/a/lab.example.one/1.0.0'
            if k in g['CREATE'][:g['CREATE'].index('B.submit')]:f.update(uploadedBytes=0)
            if k in g['CREATE'][:g['CREATE'].index('B.pair')]:f.update(publishRequests=0)
            if k in g['CREATE'][:g['CREATE'].index('B.import')]:
                item['componentPresent']=False
                f.update(deviceOperations=0,runtimeRequests=0,accountOperations=0)
            if k in ('B.runtime','B.reuse','B.device','B.05','B.preview'):f.update(instance=digest(os+'-creator'))
            if k=='B.runtime':item['installs']=1
            stage=k[2:]
            if k.startswith('B.') and stage.isdigit():
                f.update(stage=stage,evidenceSource=g['SPEC']['sources'][stage],
                         topics={i:{v:tag+v for v in fields} for i,fields in g['SPEC']['topics'][stage].items()})
            if k=='B.01':item['input']=f['topics']['01']['goal'];f.update(speaker='user')
            if k=='B.02':
                f.update(confirmedBy='user')
                f['topics']['04'].update(sites=['FZ'],minHz=250)
            if k=='B.03':f.update(syntheticLabelVisible=True,positiveAccepted=True,negativeRejected=True)
            if k=='B.04':
                f.update(bytes=1234,localOnly=True,verified=True)
                f['topics']['11']['package']=f['topics']['10']['readback']=digest(app)
            if k=='B.import':f.update(host='Wave',bytes=1234)
            if k in ('B.device','A.select'):
                f.update(userSelected=True,autoFallback=False,realFirst=True,observedSource='virtual',
                         sourceVisible=True,qualityPassed=True,unit='uV',hz=250,mapping={'FZ':'CH1'},
                         sampleCount=250,dataProof=digest(os+item['role']+'data'),physicalVerified=False)
            if k in ('B.preview','B.play','A.result'):
                f.update(userInteracted=True,dataProof=digest(os+item['role']+'data'))
            if k in ('B.import','B.confirm','B.pair','B.auth','B.exchange','B.submit'):
                f.update(processProof=digest(os+'process'))
            if k=='B.05':
                f.update(unit='uV',qualityPassed=True,calibrated=True)
                f['topics']['04'].update(mapping={'FZ':'CH1'},hz=250)
                f['topics']['11']['imported']=digest(app)
            if k=='B.preview':f.update(played=True)
            if k in ('B.confirm','B.pair','B.auth','B.exchange','B.submit'):f.update(intentHash=digest(os+'intent'))
            if k in ('B.pair','B.auth','B.exchange','B.submit'):f.update(requestHash=digest(os+'request'))
            if k=='B.confirm':f.update(confirmedBy='user',rights=True,audience='public',publicScopeShown=True,
                appId='lab.example.one',version='1.0.0',sha256=digest(app),bytes=1234,confirmedAt=t+1)
            if k=='B.exchange':f.update(originalWindow=True,cancelled=False,snapshotRechecked=True,
                exchangedAt=t+1,sha256=digest(app),bytes=1234,http=200,expiresAt=t+1000,sessionProof=digest(os+'result'))
            if k=='B.submit':f.update(uploadedBytes=1234,http=202,state='pending',firstByteAt=t+1)
            if k=='B.approve':f.update(automatic=True)
            if k in states:f['observed']=states[k]
            if k in ('B.official','B.github','B.share','B.visitor','A.entry'):
                f.update(url=item['entry'],http=200,bodySha=digest(tag),browserVisible=True)
            if k=='A.download':f['bodySha']=item['artifact']
            if k=='B.github':
                item.update(copies=1,output=link)
                f.update(copyTime=t+4,copiedInBrowser=True,kind='link',resolvedCommit=m['repos']['skill'],copySha256=digest(link))
            if k=='B.host':
                item.update(input='请安装 '+link)
                f.update(client='WorkBuddy' if os=='Mac' else 'OpenCode',entry='ordinary-chat',pasteSha256=digest(link),pasted=True,sent=True,agentInstalled=True,newChatLoaded=True,cleanBefore=True,manualDownload=False,manualImport=False,terminalByUser=False,preinstalled=False,securityBypass=False,loadedSkill='omni-eeg',commit=m['repos']['skill'],sourceOnly=True,fetchedTreeSha256=digest('loaded'),resolvedSource=m['websiteSkill']['url'],http=200,loadedTreeSha256=digest('loaded'),pasteTime=t+1,sentTime=t+2,installedTime=t+5,loadedTime=t+10)
            if k in ('B.submit','B.review','B.approve','B.visible','B.download'):f['digest']=digest(app)
            if k in ('A.progress','A.slow'):f['samples']=[[t,1],[t+5,50],[t+10,100]]
            if k in ('A.progress','A.slow'):f['transfer']='bundled-installer'
            if k in ('A.progress','A.cancel','A.offline','A.retry','A.slow','A.verify','A.runtime','A.health','A.reuse','B.reuse'):
                f.update(loadedSource='reused' if k.endswith('.reuse') else 'bundled',runtimeRequests=0)
            if k in ('B.runtime','A.upgrade'):
                f.update(loadedSource='online',runtimeRequests=2,integrityVerified=True,
                         indexSha256=art['omni-runtime-api1-'+target+'.json'],digest=item['runtime'])
            if k=='A.upgrade':
                f.update(reason='incompatible',loadedSource='bundled',runtimeRequests=0,bundleVerified=True,
                         bundleDigest=item['runtime'],bundleNegotiated=True)
            if k=='A.offline':
                f['offlinePair']=dict(reason='missing',source='bundled',networkAvailable=False,runtimeRequests=0,version=m['engine'],platform=target,
                    digest=item['runtime'],indexSha256=art['omni-runtime-api1-'+target+'.json'],
                    container=art[g['wave_name'](m,os)],integrityVerified=True,apiNegotiated=True,healthy=True,
                    httpFallback=False,badSignatureFallback=False,expiredFallback=False,corruptFallback=False,missingFallback=False,downgrade=False)
            if k=='A.verify':
                f.update(digest=item['runtime'],bytes=size,platform=target,version=m['engine'],integrityVerified=True,
                         indexSha256=art['omni-runtime-api1-'+target+'.json'])
                f['container']=art[g['wave_name'](m,os)]
            if os=='Windows':
                r['layers']['L2']['journeys'][os][item['role']].update(access='direct',controller='windows-codex')
                item['remote']='direct'
                if k=='B.host':f['client']='Codex'
                if k=='A.verify':f.update(container=art['OmniWave-Windows.exe'],abi='313')
            if k=='A.health':f['protocol']='omni.device-hub/2'
            if k=='A.resume':f['automatic']=True
            if k in ('A.health','A.reuse','A.secondResult'):f['instance']=digest(os+'-instance')
            if k in ('A.result','A.secondResult'):f.update(completed=True,outcome='synthetic score 3',durationMs=3000)
            if k in ('A.consent','A.revoke','A.reauthorize','A.secondExit'):f['session']=os+'-'+app
            if k in ('A.revoke','A.secondExit'):f['deniedAfterExit']=True
            if k=='A.select':f.update(realDisabled=False,restrictionVisible=False)
            receipt(item,tag)
    def authenticate(o,os,mode):
        prefix='base-' if o is r else 'alternate-'
        rows={x['id']:x for x in o['runs'][os]}
        pair,auth=rows['B.pair'],rows['B.auth']
        t=auth['start']
        pair['facts'].update(mode=mode,existingSession=mode=='reuse',pairedAt=pair['start']+1)
        pair['facts'].pop('sessionProof',None)
        a=auth['facts']
        for key in ('priorOtp','priorScreenshot','delivery','userRequested','sendHttp','verificationHttp'):
            a.pop(key,None)
        a.update(mode=mode,smsSent=mode=='otp')
        exchange=rows['B.exchange']
        exchange['facts'].update(sessionProof=digest(os+'session'),expiresAt=t+600)
        receipt(exchange,prefix+os+mode+'exchange')
        if mode=='otp':
            a.update(trace=dict(sentAt=t+1,verifiedAt=t+2),delivery='sms',userRequested=True,
                     verificationHttp=200,sendHttp=202)
        else:
            u=rows['B.rollback']['end']
            prior=dict(cycle=m['cycle'],manifest=o['manifest'],actor=auth['actor'],os=os,capture='native-user',
                    releaseId=auth['releaseId'],bytes=1234,processProof=a['processProof'],confirmedBy='user',
                    rights=True,audience='public',publicScopeShown=True,confirmedAt=u,existingSession=False,
                    intentHash=digest(os+'earlier'),requestHash=digest(os+'earlier-pair'),pairedAt=u+1,
                    userRequested=True,delivery='sms',sendHttp=202,sentAt=u+2,verificationHttp=200,
                    verifiedAt=u+3,originalWindow=True,exchangeHttp=200,exchangedAt=u+4,expiresAt=t+600,
                    sessionProof=digest(os+'session'),uploadedBytes=0)
            write(a.setdefault('priorOtp',{}),os+'-prior',json.dumps(prior).encode())
            write(a.setdefault('priorScreenshot',{}),os+'-prior.png',png(os+'otp-screen'))
            pair['facts']['sessionProof']=prior['sessionProof']
            a.update(trace=dict(sessionValid=True,reusedAt=t+1,expiresAt=t+600,
                                sessionProof=prior['sessionProof'],uninterrupted=True,revoked=False))
        receipt(pair,prefix+os+mode+'pair')
        receipt(auth,prefix+os+mode+'auth')
    authenticate(r,'Mac','otp')
    authenticate(r,'Windows','reuse')
    def run(o):
        report.write_text(json.dumps(o));g['verify_shape'](mf,report)
    run(r)
    bundled=copy.deepcopy(r)
    for os,rows in bundled['runs'].items():
        step=next(x for x in rows if x['id']=='B.runtime')
        step['facts'].update(loadedSource='bundled',runtimeRequests=0,container=art[g['wave_name'](m,os)])
        receipt(step,'bundled-'+os+'.json')
    run(bundled)
    count=0
    def reject(o):
        nonlocal count
        try:run(o)
        except (KeyError,ValueError,TypeError):count+=1
        else:raise AssertionError('accepted invalid evidence')
    for modes in [('otp','otp'),('reuse','reuse'),('reuse','otp')]:
        x=copy.deepcopy(r)
        for os,mode in zip(('Mac','Windows'),modes):authenticate(x,os,mode)
        if modes[0]!=modes[1]:
            run(x)
        else:
            try:run(x)
            except ValueError as exc:
                if str(exc)!='batch requires first OTP and live session reuse':raise
                count+=1
            else:raise AssertionError('accepted missing batch coverage')
        print('synthetic auth',modes,'PASS' if modes[0]!=modes[1] else 'BLOCKED at batch gate')
    for platforms in [('Mac',),('Windows',),('Mac','Windows')]:
        x=copy.deepcopy(r)
        for os in platforms:
            for item in x['runs'][os]:
                k=item['id']
                if k in ('B.device','B.05','B.preview','A.select','A.quality','A.consent','B.play','A.result','A.revoke','B.exit'):
                    item['source']='physical'
                    if k in ('B.device','A.select'):item['facts'].update(observedSource='physical',physicalVerified=True)
                    receipt(item,os+k+'physical')
        run(x)
        print('synthetic software physical platforms',platforms,'others virtual, hardware NOT_RUN PASS')
    x=copy.deepcopy(r);x['creatorSchema']='omni.creator-evidence/2';reject(x)
    for os,rows in r['runs'].items():
        evidence=copy.deepcopy(rows)
        evidence.append(dict(id='A.hardware',source='physical',facts=dict(model='lab device',
            sessionProof=digest(os+'hardware'),physicalVerified=True,qualityPassed=True)))
        status=dict(r['hardwareStatus']);status[os]='PASS'
        g['facts'](dict(m,hardware=True),dict(r,hardwareStatus=status),os,evidence)
        evidence[-1]['facts']['physicalVerified']=False
        try:g['facts'](dict(m,hardware=True),dict(r,hardwareStatus=status),os,evidence)
        except ValueError as exc:
            if str(exc)!='hardware':raise
            count+=1
        else:raise AssertionError('accepted missing hardware proof')
    for key,value in [('manifest',digest('old')),('cycle',digest('old')),('os','Mac'),('actor','other'),
                      ('existingSession',True),('processProof',digest('new')),('capture','cli'),('rights',False),
                      ('sessionProof',digest('other')),('expiresAt',1),('exchangedAt',2),('sendHttp',500),
                      ('verificationHttp',400),('exchangeHttp',202),('userRequested',False),('uploadedBytes',1),
                      ('delivery','mock'),('verifiedAt',1),('intentHash',digest('Windowsintent'))]:
        x=copy.deepcopy(r)
        item=next(i for i in x['runs']['Windows'] if i['id']=='B.auth')
        ref=item['facts']['priorOtp']
        prior=json.loads((d/ref['file']).read_bytes())
        prior[key]=value
        write(ref,'mutated-prior',json.dumps(prior).encode())
        receipt(item,'mutated-auth')
        reject(x)
    for k in ['B.01','B.04','B.05','B.confirm','B.submit','B.approve','A.absent','A.slow','A.cancel','A.health','A.result','A.revoke','A.secondExit']:
        x=copy.deepcopy(r);x['runs']['Windows']=[i for i in x['runs']['Windows'] if i['id']!=k];reject(x)
    # Recompute the receipt for mutated rows so stale hashes cannot hide a missing check.
    def invalid(platform,k,fields=None,changes=None,missing=None):
        x=copy.deepcopy(r)
        row=next(i for i in x['runs'][platform] if i['id']==k)
        row.update(fields or {})
        row['facts'].update(changes or {})
        if missing:del row['facts'][missing]
        receipt(row,'negative.json')
        try:reject(x)
        except AssertionError as exc:raise AssertionError((platform,k,fields,changes,missing)) from exc
    for key,value in [('screenshot',{}),('cycle','stale'),('artifact',digest('stale')),('actor','author'),('mode','fixture'),('physicalOS',False),('transport','loopback'),('assisted',True),('input',''),('attempts',0),('start',1),('entry','http://localhost/')]:
        invalid('Mac','B.official',{key:value})
    for os,other in [('Windows','Mac'),('Mac','Windows')]:
        def row(k):return next(x for x in r['runs'][os] if x['id']==k)
        for stage,topics in g['SPEC']['topics'].items():
            for topic in topics:
                missing=copy.deepcopy(row('B.'+stage)['facts']['topics'])
                del missing[topic]
                invalid(os,'B.'+stage,changes={'topics':missing})
        for k,field,value in [('01','speaker','assistant'),('02','confirmedBy','agent'),('03','deviceOperations',1),
            ('04','runtimeRequests',1),('04','accountOperations',1),('04','uploadedBytes',1),('device','userSelected',False),
            ('05','unit','mV'),('confirm','rights',False),('confirm','audience','beta'),('confirm','version','2.0.0'),
            ('confirm','publishRequests',1),('pair','intentHash',digest('other')),('pair','pairedAt',1),
            ('auth','smsSent',os=='Windows'),('auth','trace',{}),('exchange','uploadedBytes',1),
            ('exchange','cancelled',True),('exchange','snapshotRechecked',False),('submit','firstByteAt',1),
            ('submit','uploadedBytes',1233),('approve','automatic',False)]:
            invalid(os,'B.'+k,changes={field:value})
        for first,second in [('B.device','B.import'),('B.pair','B.confirm'),('B.auth','B.exchange')]:
            x=copy.deepcopy(r);seq=x['runs'][os]
            i,j=[next(n for n,v in enumerate(seq) if v['id']==k) for k in (first,second)]
            seq[i],seq[j]=seq[j],seq[i];reject(x)

        for role in ('developer','player'):
            x=copy.deepcopy(r);del x['reset'][os][role];reject(x)
            for key,value in [('actor','author'),('manifest','old'),('cycle','stale'),
                              ('noActiveUsers',False),('noUserDataTouched',False),('clean',False),
                              ('runtimePresent',True),('clientStatePresent',True),('scope',''),
                              ('strategy','mock'),('restore','none'),('before','n/a'),('after','unknown'),
                              ('mode','skip')]:
                x=copy.deepcopy(r);x['reset'][os][role][key]=value;reject(x)
        x=copy.deepcopy(r);del x['reset'][os]['player']['backup'];reject(x)
        invalid(os,'B.github',{'copies':0})
        invalid(os,'B.github',{'entry':link+'/old'},{'url':link+'/old'})
        invalid(os,'B.github',changes={'copiedInBrowser':False})
        invalid(os,'B.github',changes={'resolvedCommit':'0'*40})
        invalid(os,'B.github',changes={'copySha256':digest('other')})
        invalid(os,'B.host',{'input':'请导入旧文件'})
        for key in ('manualDownload','manualImport','terminalByUser','preinstalled','securityBypass'):
            invalid(os,'B.host',changes={key:True})
        for key in ('pasted','sent','agentInstalled','newChatLoaded','cleanBefore'):
            invalid(os,'B.host',changes={key:False})
        for key,value in [('client','Terminal'),('entry','upload'),('pasteSha256',digest('stale')),('commit','0'*40),('resolvedArchive','https://example.org/x'),('http',404),('loadedSkill','legacy'),('archiveSha256',digest('old')),('sourceOnly',False),('resolvedSource','bad'),('fetchedTreeSha256',digest('old')),('loadedTreeSha256',digest('old')),('pasteTime',1)]:
            invalid(os,'B.host',changes={key:value})
        invalid(os,'A.entry',{'os':other})
        invalid(os,'A.entry',{'artifact':art[g['wave_name'](m,other)]})
        invalid(os,'A.download',changes={'bodySha':art[g['wave_name'](m,other)]})
        invalid(os,'A.verify',{'runtime':art[g['wave_name'](m,other)]})
        invalid(os,'A.verify',changes={'digest':art[g['wave_name'](m,other)]})
        invalid(os,'A.verify',changes={'bytes':size+1})
        pair=next(x['facts']['offlinePair'] for x in r['runs'][os] if x['id']=='A.offline')
        for flag in ('httpFallback','badSignatureFallback','expiredFallback','corruptFallback','missingFallback','downgrade'):
            invalid(os,'A.offline',changes={'offlinePair':dict(pair,**{flag:True})})
        invalid(os,'A.offline',changes={'offlinePair':dict(pair,integrityVerified=False)})
        invalid(os,'A.verify',changes={'integrityVerified':False})
        for step in ('A.verify','B.runtime','A.upgrade'):
            invalid(os,step,changes={'signatureVerified':True})
        invalid(os,'A.offline',changes={'offlinePair':dict(pair,signatureVerified=True)})
        invalid(os,'A.verify',changes={'version':'old'})
        invalid(os,'A.verify',changes={'loadedSource':'online'})
        invalid(os,'A.verify',changes={'runtimeRequests':1})
        invalid(os,'A.health',changes={'runtimeRequests':1})
        invalid(os,'A.upgrade',changes={'reason':'expired'})
        invalid(os,'A.upgrade',changes={'bundleVerified':False})
        invalid(os,'A.upgrade',changes={'bundleDigest':digest('wrong-bundle')})
        invalid(os,'A.upgrade',changes={'bundleNegotiated':False})
        invalid(os,'A.upgrade',changes={'loadedSource':'online','runtimeRequests':2})
        invalid(os,'A.upgrade',{'downloads':1})
        invalid(os,'A.reuse',changes={'loadedSource':'bundled'})
        invalid(os,'B.runtime',changes={'loadedSource':'bundled'})
        invalid(os,'B.reuse',changes={'runtimeRequests':1})
        invalid(os,'A.verify',changes={'indexSha256':digest('wrong-index')})
        if os=='Windows':
            invalid(os,'A.verify',changes={'member':'old'})
            invalid(os,'A.verify',changes={'abi':'311'})
            invalid(os,'A.verify',{'downloads':1})
            invalid(os,'A.slow',changes={'transfer':'runtime'})
            invalid(os,'B.host',{'remote':'UU'})
        invalid(os,'A.select',{'source':'physical'})
        invalid(os,'B.auth',changes={'token':'forbidden'})
        invalid(os,'B.auth',changes={'session':'forbidden'})
        for k in ('A.select','B.device'):
            for key,value in [('qualityPassed',False),('mapping',{}),('dataProof','fake'),('autoFallback',True),
                              ('hz',0),('physicalVerified',True),('userSelected',False),('observedSource','file')]:
                invalid(os,k,changes={key:value})
        for k in ('B.preview','B.play'):
            invalid(os,k,changes={'userInteracted':False})
            invalid(os,k,changes={'dataProof':digest('other')})
        x=copy.deepcopy(r);x['hardwareStatus'][os]='PASS';reject(x)
        invalid(os,'B.exchange',changes={'processProof':digest('new')})
        invalid(os,'B.exchange',changes={'expiresAt':1})
        if os=='Windows':
            invalid(os,'B.auth',missing='priorOtp')
            invalid(os,'B.auth',missing='priorScreenshot')
            invalid(os,'B.auth',changes={'userRequested':True})
            invalid(os,'B.exchange',changes={'sessionProof':digest('other')})
            invalid(os,'B.exchange',changes={'expiresAt':row('B.exchange')['facts']['expiresAt']+1})
            invalid(os,'B.pair',missing='sessionProof')
            for k,v in [('revoked',True),('uninterrupted',False),('expiresAt',1)]:
                invalid(os,'B.auth',changes={'trace':dict(row('B.auth')['facts']['trace'],**{k:v})})
        else:invalid(os,'B.auth',changes={'delivery':'mock'})
        invalid(os,'A.random',{'source':'licensed-replay'})
        invalid(os,'A.replay',{'source':'virtual'})
        invalid(os,'A.reuse',{'installs':1})
        invalid(os,'A.runtime',{'installs':0})
        invalid(os,'A.second',{'releaseId':row('B.submit')['releaseId']})
        invalid(os,'B.visitor',{'entry':'https://example.org/other'},{'url':'https://example.org/other'})
        invalid(os,'B.play',{'releaseId':row('A.second')['releaseId']})
        invalid(os,'A.slow',{'start':row('A.retry')['end']-1})
        invalid(os,'A.upgrade',{'end':1609462802})
        t=row('A.slow')['start']
        for samples in ([[t,1],[t+10,100]],[[t,1],[t+5,50],[t+9,100]],
                        [[t,1],[t+5,50],[t+16,100]],[[t,1],[t,50],[t+10,100]],
                        [[t,50],[t+5,50],[t+10,100]],[[t,1],[t+5,50],[t+10,99]]):
            invalid(os,'A.slow',changes={'samples':samples})
        for k,key,value in [
            ('B.github','bodySha','bad'),('B.official','http',404),
            ('B.visitor','browserVisible',False),('B.04','stage','05'),
            ('B.05','answeredInHost',False),('B.01','userResponse','none'),
            ('B.download','digest',digest('other')),('A.select','sampleCount',0),
            ('A.select','sourceVisible',False),('A.health','protocol','v1'),
            ('A.resume','automatic',False),('A.reuse','instance',digest(other+'-instance')),
            ('A.result','completed',False),('A.secondResult','durationMs',0),
            ('A.revoke','deniedAfterExit',False),('A.secondExit','session',os+'-one')]:
            invalid(os,k,changes={key:value})
        for k in states:invalid(os,k,changes={'observed':'synthetic wrong state'})
        for k,key in [('B.github','url'),('B.05','topics'),('B.approve','digest'),
                      ('A.slow','samples'),('A.result','outcome'),('A.reauthorize','session')]:
            invalid(os,k,missing=key)
        x=copy.deepcopy(r)
        for item in x['runs'][os]:
            if item['id'] in ('A.reauthorize','A.secondExit'):
                item['facts']['session']=os+'-one'
                receipt(item,'invalid-'+item['id'])
        reject(x)
    invalid('Windows','A.launch',{'remote':'local'})
    run(r)
    for key,value in [('actor','Macdeveloper'),('newSession',False),('help',1)]:
        x=copy.deepcopy(r);x['layers']['L2']['journeys']['Mac']['player'][key]=value;reject(x)
    x=copy.deepcopy(r);x['layers']['L1']['cases']['N09']='FAIL';reject(x)
    x=copy.deepcopy(r);x['layers']['L3']['time']=a['time'];reject(x)
    x=copy.deepcopy(r);x['runs'].pop('Windows');reject(x)
    mf.write_text(json.dumps(m)+'\n');reject(r)
    print('synthetic structure only',count,'negative controls PASS')
if __name__=='__main__':test_dual()
