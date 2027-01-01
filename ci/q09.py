"""Fail closed on missing, stale or mixed release evidence. No external services."""
import hashlib,json,re,sys
from pathlib import Path
import runpy
delivery=runpy.run_path(str(Path(__file__).with_name('delivery.py')))
wave_name=delivery['wave_name']
verified=delivery['verified']
# Q09 v1.5 plus mandatory GitHub to normal chat install. A second person must follow the actual submitted release.
SPEC=json.loads(Path(__file__).with_name('creator-receipt.json').read_bytes())
CREATE=SPEC['order'].split()
PLAY='A.entry A.guest B.visitor A.download A.install A.launch B.download A.absent A.confirm A.progress A.cancel A.offline A.retry A.slow A.verify A.runtime A.health A.resume A.select A.random A.replay A.quality A.deny A.mismatch A.consent B.play A.result A.revoke B.exit A.second A.reuse A.reauthorize A.secondResult A.secondExit A.dropout A.restart A.upgrade'.split()
STEPS=CREATE+PLAY
def journey_gate(m,r,folder):
 import math,datetime as dt,urllib.parse as url
 def text(v):return isinstance(v,str) and v.strip().casefold() not in ('','fixture','mock','todo','n/a','-','unknown','placeholder','test')
 def stamp(v):return type(v) in (int,float) and math.isfinite(v) and v>0
 def count(v):return type(v)==int and v>=0
 def hex64(v):return isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) and len(set(v))>1
 def moment(s):
    t=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
    need(t.tzinfo is not None,'timezone')
    return t.timestamp()
 need(m['rule']==r['rule']=='Q09/1.5' and m['cycle']==r['cycle'] and hex64(m['cycle']) and hex64(m['release']),'fresh release')
 need(type(m['hardware'])==bool and set(m['platforms'])==set(r['runs'])=={'Mac','Windows'},'both platforms')
 need(all(hex64(v) for v in m['artifacts'].values()),'hash')
 pin=delivery['pin'](m)
 need(set(r['layers']['L2']['journeys'])=={'Mac','Windows'} and all(set(j)=={'developer','player'} for j in r['layers']['L2']['journeys'].values()),'four journeys')
 l1,l2,l3=[r['layers'][x] for x in ('L1','L2','L3')]
 start,finish,review=[moment(x['time']) for x in (l1,l2,l3)]
 need(moment(m['frozenAt'])<=start<finish<review<=dt.datetime.now(dt.timezone.utc).timestamp()+60,'layer order')
 people={s.strip().casefold() for s in r['developers']+[l1['actor'],l3['actor']]}
 roles={(p,k):j for p,jobs in l2['journeys'].items() for k,j in jobs.items()}
 for j in roles.values():
    who=j['actor'].strip().casefold()
    need(text(who) and who not in people and j['help']==0 and j['kind'] in ('independent-ai','human') and j['newSession'] is True,'independent novices')
    people.add(who)
 seen=set()
 def unique(f):
    need(f['sha256'] not in seen,'reused evidence')
    seen.add(f['sha256'])
 for l in (l1,l2,l3):unique(l)
 for j in roles.values():unique(j)
 for group in l3['screens'].values():
    for screen in group.values():unique(screen)
 need(all(l1['cases'].get('N%02d'%i)=='PASS' for i in range(8,14)),'setup regressions')
 for platform,rows in r['runs'].items():
    art=m['artifacts']
    client=art[wave_name(m,platform)]
    runtime=art[runtime_name(m,platform)]
    issued=None;second=None;last=start
    for row in rows:
        k=row['id'];role='developer' if k in CREATE else 'player'
        need(row['actor']==roles[platform,role]['actor'] and row['role']==role and row['assisted'] is False and row['physicalOS'] is True,'role '+k)
        need(row['browser'] in (['Safari','Chrome','Firefox'] if platform=='Mac' else ['Edge','Chrome','Firefox']) and row['transport']=='internet' and row['capture']=='native-user','real route '+k)
        need(stamp(row['start']) and stamp(row['end']) and last<=row['start']<row['end']<=finish,'chronology '+k)
        last=row['end']
        need(all(count(row[x]) for x in ('clicks','backs','copies','waitMs','attempts')) and row['attempts']>0 and all(text(row[x]) for x in ('input','output','result','firstBlock','hardware','source')),'observations '+k)
        need(row['artifact']==(pin['treeSha256'] if role=='developer' else client) and row['runtime']==runtime,'artifact '+k)
        if k=='B.github':need(row['entry'].startswith('https://github.com/Omni-Intel/OmniSkill/'),'GitHub page')
        if k in ('A.entry','B.official','B.share','B.visitor'):
            u=url.urlsplit(row['entry'])
            need(u.scheme in ('http','https') and u.netloc in m['publicOrigins'] and u.hostname and u.hostname not in ('localhost','::1','0.0.0.0') and not u.hostname.startswith('127.') and not u.username and not u.password,'entry')
        if k in ('B.confirm','B.02','B.device','A.confirm','A.consent','A.reauthorize'):need(row['explicit'] is True,'consent')
        if k in ('A.revoke','A.secondExit'):need(row['accessAfterExit'] is False,'revoke')
        if k in ('A.absent','A.reuse','B.reuse'):need(row['downloads']==0 and row['installs']==0 and row['componentPresent']==(k!='A.absent'),'reuse')
        if k in ('A.progress','A.slow'):need(0<row['received']<row['total'] and count(row['received']) and count(row['total']),'progress')
        if k=='A.health':need(row['healthy'] is True and row['componentPresent'] is True,'health')
        if k in ('A.random','A.replay','A.hardware'):need(row['source']=={'A.random':'virtual','A.replay':'licensed-replay','A.hardware':'physical'}[k],'source')
        if k in ('B.submit','B.review','B.approve','B.visible','B.share','B.visitor','B.download','B.play','A.result','A.revoke','B.exit','A.second','A.reuse','A.reauthorize','A.secondResult','A.secondExit'):
            app=row['releaseId']
            need(re.fullmatch(r'[a-z][a-z0-9.-]+/[0-9]+\.[0-9]+\.[0-9]+/[a-f0-9]{64}',app),'app release')
            if k=='B.submit':issued=app
            if k=='A.second':
                need(app.split('/')[0]!=issued.split('/')[0],'second app')
                second=app
            need(app==(second or issued),'handoff '+k)
        unique(row)
        p=(folder/row['file']).resolve()
        need(p.is_relative_to(folder.resolve()) and p.is_file() and sha(p)==row['sha256'],'receipt')
        receipt=json.loads(p.read_bytes())
        need(receipt=={x:v for x,v in row.items() if x not in ('file','sha256')} and receipt['cycle']==m['cycle'] and receipt['manifest']==r['manifest'],'stale receipt')
        shots=[row['screenshot']]
        if k=='B.auth' and row['facts']['mode']=='reuse':
            shots.append(row['facts']['priorScreenshot'])
            unique(row['facts']['priorOtp'])
        for shot in shots:
            unique(shot)
            path=Path(shot['file']);p=(folder/path).resolve()
            need(not path.is_absolute() and p.is_relative_to(folder.resolve()) and p.is_file() and sha(p)==shot['sha256'],'shot hash')
            with p.open('rb') as f:head=f.read(24)
            need(head.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR') and min(int.from_bytes(head[i:i+4],'big') for i in (16,20))>=240 and p.stat().st_size>2048,'screenshot PNG')

def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check_layers(m,r,folder):
    import math
    def text(s):return isinstance(s,str) and bool(s.strip())
    def num(n):return type(n) in (int,float) and math.isfinite(n)
    def proof(item,shot=False):
        path=Path(item['file'])
        p=(folder/path).resolve()
        need(not path.is_absolute() and p.is_relative_to(folder.resolve()) and p.is_file() and p.stat().st_size>0 and sha(p)==item['sha256'],'evidence')
        if shot:
            with p.open('rb') as f:need(f.read(3) in (b'\x89PN',b'\xff\xd8\xff'),'screenshot')
    need(isinstance(r['developers'],list) and r['developers'] and all(map(text,r['developers'])),'developers')
    layers=r['layers']
    need(set(layers)=={'L1','L2','L3'},'three layers')
    people={x.strip().casefold() for x in r['developers']}
    evidence=set()
    for k in ('L1','L2','L3'):
        v=layers[k]
        need(v['status']=='PASS' and v['manifest']==r['manifest'] and text(v['actor']) and text(v['time']),k)
        proof(v)
        need(v['sha256'] not in evidence,'duplicated evidence')
        evidence.add(v['sha256'])
        who=v['actor'].strip().casefold()
        need(k=='L1' or who not in people,'independence')
        people.add(who)
    need(all(layers['L1']['cases'].get('N%02d'%n)=='PASS' for n in range(1,8)),'regression')
    explorer=layers['L2']
    need(all(explorer[x] is True for x in ('independentAI','clean','goalOnly','normalTrust','unassisted')),'cold exploration')
    for name,j in ((name,v[name]) for v in explorer['journeys'].values() for name in ('player','developer')):
        need(text(j['firstBlock']) and all(type(j[x]) is int and j[x]>=0 for x in ('help','switches')) and num(j['waitSeconds']) and j['waitSeconds']>=0 and num(j['completion']) and j['completion']==1,name)
        proof(j,True)
    need(all(jobs['developer']['steps']==['%02d'%n for n in range(1,6)] for jobs in explorer['journeys'].values()),'creator order')
    review=layers['L3']
    need(all(text(review[x]) for x in ('simplicity','beginner','recovery','repetition','hierarchy')),'experience')
    need(set(review['screens'])==set(m['platforms']),'review platform')
    for screens in review['screens'].values():
        need({'entry','catalog','detail','device','game','recovery'}<=set(screens),'review coverage')
        for item in screens.values():
            proof(item,True)
            points=item['points']
            need(len(points)==7 and all(num(a) and b/2<=a<=b for a,b in zip(points,(20,20,15,10,15,10,10))) and sum(points)>=85 and item['hardDefects']==0,'visual score')

def check_chat_install(m,platform,proc):
    import hashlib
    def digest(s):
        return hashlib.sha256(s.encode('utf-8')).hexdigest()
    pin=m['websiteSkill']
    commit=m['repos']['skill']
    source=delivery['pin'](m)['url']
    meta=m['skillEntry']
    official='https://github.com/Omni-Intel/OmniSkill/'
    pages={source}
    if meta.get('guideCommit'):
        need(re.fullmatch('[a-f0-9]{40}',meta['guideCommit']) and meta['guideCommit']!=commit,'guide identity')
        pages.add(official+'tree/'+meta['guideCommit'])
        pages.add(official+'blob/'+meta['guideCommit']+'/README.md')
    g=proc['B.github'];h=proc['B.host']
    a=g['facts'];b=h['facts']
    need(g['entry'] in pages and a['resolvedCommit']==commit,'GitHub page pin')
    need(a['http']==200 and a['browserVisible'] is True and re.fullmatch('[0-9a-f]{64}',a['bodySha']),'GitHub visible page')
    need(type(g['copies'])==int and g['copies']>0 and a['copiedInBrowser'] is True,'copy required')
    copied=g['output']
    need(digest(copied)==a['copySha256']==b['pasteSha256'],'copy/paste mismatch')
    if a['kind']=='link':
        need(copied==source==g['entry'] and copied in h['input'] and
             re.search('安装|install',h['input'],re.I) and
             re.findall('https?://',h['input'],re.I)==['https://'] and
             re.search(re.escape(copied)+r'(?=$|[\s，。！？、,;）)】>]|[.?!](?:$|\s))',h['input']),'one fixed source in chat')
    else:
        need(a['kind']=='prompt' and a['copySha256'] in meta['promptHashes'] and copied==h['input'] and source in copied,'pinned prompt')
    need(b['client'] in {'Mac':('WorkBuddy',),'Windows':('Codex','OpenCode')}[platform] and b['entry']=='ordinary-chat','normal client chat')
    need(b['pasted'] is True and b['sent'] is True and b['agentInstalled'] is True and b['newChatLoaded'] is True and b['cleanBefore'] is True,'cold installation')
    need(all(b[x] is False for x in ('manualDownload','manualImport','terminalByUser','preinstalled','securityBypass')),'manual or bypassed installation')
    need('resolvedArchive' not in b and 'archiveSha256' not in b,'archive cannot prove source installation')
    need(b['loadedSkill']=='omni-eeg' and b['commit']==commit and b['resolvedSource']==source and b['http']==200,'agent source')
    need(b['fetchedTreeSha256']==pin['treeSha256'] and b['loadedTreeSha256']==pin['treeSha256'] and b['sourceOnly'] is True,'agent actual fetched/loaded source tree')
    need(re.fullmatch('[0-9a-f]{64}',meta['treeSha256']) and b['loadedTreeSha256']==meta['treeSha256'],'loaded skill')
    need(g['start']<=a['copyTime']<=g['end']<=h['start']<=b['pasteTime']<b['sentTime']<=b['installedTime']<b['loadedTime']<=h['end'],'copy to load chronology')

def runtime_name(m,platform):
 return 'OmniRuntime-'+m['engine']+{'Mac':'-mac-arm64.zip','Windows':'-windows-x64.exe'}[platform]

def creator(m,proc,platform):
    """These are observations in native captures, never prompts for extra replies."""
    def f(key):return proc['B.'+key]['facts']
    def positive(n):return type(n) is int and n>0
    def detail(x):
        return (type(x) is str and bool(x.strip()) and x.strip().casefold() not in
                ('n/a','none','unknown','pass','placeholder','todo','test','无','暂无')
                and not re.search('synthetic control|fixture|mock|伪造|代答',x,re.I))
    def stamp(key,t):
        row=proc['B.'+key]
        return type(t) in (int,float) and row['start']<=t<=row['end']
    def proof(h):return delivery['digest'](h)
    release=proc['B.submit']['releaseId']
    app,version,digest=release.split('/')
    size=f('04')['bytes']
    need(positive(size),'package size')
    # The capture log covers all operations, including the gaps between stages.
    for event in CREATE:
        row=proc[event]; a=row['facts']
        need(not {'userResponse','answeredInHost','code','phone','verifier','bearer','otpCode','session','token','accessToken','requestId','challengeId'} & a.keys(),'legacy or sensitive evidence')
        if CREATE.index(event)>=CREATE.index('B.submit'):continue
        need(type(a['uploadedBytes']) is int and a['uploadedBytes']==0,'early upload')
        if CREATE.index(event)<CREATE.index('B.pair'):
            need(type(a['publishRequests']) is int and a['publishRequests']==0,'premature pair or SMS')
        if CREATE.index(event)<CREATE.index('B.import'):
            need(row['componentPresent'] is False and all(type(a[k]) is int and a[k]==0 for k in
                 ('runtimeRequests','deviceOperations','accountOperations')),'premature dependencies')
    for stage,topics in SPEC['topics'].items():
        row=proc['B.'+stage]; a=row['facts']
        need(a['stage']==stage and a['evidenceSource']==SPEC['sources'][stage]
             and set(a['topics'])==set(topics),'stage topics '+stage)
        for topic,fields in topics.items():
            values=a['topics'][topic]
            need(set(values)==set(fields),'missing topic evidence '+topic)
            for key,val in values.items():
                if key in ('minHz','hz'):need(positive(val),'sample rate')
                elif key=='sites':
                    need(type(val) is list and val and all(type(x) is str and re.fullmatch('[A-Z][A-Z0-9]{0,11}',x)
                         and not re.fullmatch('CH[0-9]+',x) for x in val) and len(set(val))==len(val),'required sites')
                elif key=='mapping':
                    need(type(val) is dict and set(f('02')['topics']['04']['sites'])<=set(val)
                         and all(detail(v) for v in val.values()) and len(set(val.values()))==len(val),'observed mapping')
                else:need(detail(val),'empty observation '+key)
    need(f('01')['topics']['01']['goal']==proc['B.01']['input'] and f('01')['speaker']=='user','original goal')
    need(proc['B.02']['explicit'] is True and f('02')['confirmedBy']=='user','author decision')
    cases=f('03')['topics']['10']
    need(f('03')['syntheticLabelVisible'] is True and f('03')['positiveAccepted'] is True
         and f('03')['negativeRejected'] is True and cases['positive']!=cases['negative'],'component controls')
    need(f('04')['topics']['11']['package']==digest==f('04')['topics']['10']['readback']
         and f('04')['localOnly'] is True and f('04')['verified'] is True,'local package')
    for key in ('04','import','05','preview','confirm','pair','auth','exchange'):
        need(proc['B.'+key]['releaseId']==release,'creator release drift '+key)
    need(f('import')['host']=='Wave' and positive(f('import')['bytes']) and f('import')['bytes']==size and f('05')['topics']['11']['imported']==digest,
         'import same package')
    need(f('05')['topics']['04']['hz']>=f('02')['topics']['04']['minHz'] and f('05')['unit']=='uV'
         and f('05')['qualityPassed'] is True and f('05')['calibrated'] is True,'Wave signal')
    device=f('device');source=proc['B.device']['source']
    need(device['userSelected'] is True and device['autoFallback'] is False and device['realFirst'] is True
         and source in ('physical','virtual','licensed-replay') and proc['B.05']['source']==source
         and proc['B.preview']['source']==source and f('preview')['played'] is True,'actual Wave selection')
    if source=='licensed-replay':need(device['licensed'] is True and proof(device['dataset']),'licensed replay')
    delivery['check_signal'](source,device)
    layout=f('05')['topics']['04']
    need(device['mapping']==layout['mapping'] and device['hz']==layout['hz']
         and f('preview')['dataProof']==device['dataProof'] and f('preview')['userInteracted'] is True,
         'creator observed signal and interaction')
    need(proof(f('runtime')['instance']) and all(f(k)['instance']==f('runtime')['instance']
         for k in ('reuse','device','05','preview')),'creator Runtime continuity')
    c=f('confirm'); pair=f('pair'); auth=f('auth'); exchange=f('exchange'); submit=f('submit')
    need(c['confirmedBy']=='user' and c['rights'] is True and c['audience']=='public'
         and c['publicScopeShown'] is True and c['appId']==app and c['version']==version
         and c['sha256']==digest and positive(c['bytes']) and c['bytes']==size and proof(c['intentHash']),'explicit public intent')
    need(proof(pair['requestHash']) and pair['requestHash']!=c['intentHash'] and
         all(a['intentHash']==c['intentHash'] for a in (pair,auth,exchange,submit))
         and all(a['requestHash']==pair['requestHash'] for a in (auth,exchange,submit)),'publish correlation')
    mode=auth['mode']
    need(mode in SPEC['auth'] and pair['mode']==mode and
         set(auth['trace'])==set(SPEC['auth'][mode]),'auth mode')
    tr=auth['trace']
    if mode=='otp':
        need(pair['existingSession'] is False and auth['smsSent'] is True and auth['userRequested'] is True
             and stamp('auth',tr['sentAt']) and stamp('auth',tr['verifiedAt'])
             and 0<tr['verifiedAt']-tr['sentAt']<=120,'real OTP')
    else:
        need(pair['existingSession'] is True and auth['smsSent'] is False and tr['sessionValid'] is True
             and stamp('auth',tr['reusedAt']),'reuse without SMS')
    first,last=(tr['sentAt'],tr['verifiedAt']) if mode=='otp' else (tr['reusedAt'],tr['reusedAt'])
    need(pair['pairedAt']<=first<=last<exchange['exchangedAt'],'auth chronology')
    need(stamp('confirm',c['confirmedAt']) and stamp('pair',pair['pairedAt'])
         and stamp('exchange',exchange['exchangedAt']) and stamp('submit',submit['firstByteAt'])
         and c['confirmedAt']<pair['pairedAt']<exchange['exchangedAt']<submit['firstByteAt']
         and exchange['exchangedAt']-pair['pairedAt']<=180,'SMS-1 chronology')
    need(exchange['originalWindow'] is True and exchange['cancelled'] is False
         and exchange['snapshotRechecked'] is True and exchange['sha256']==digest and positive(exchange['bytes']) and exchange['bytes']==size
         and positive(submit['uploadedBytes']) and submit['uploadedBytes']==size and submit['http']==202 and submit['state']=='pending'
         and f('approve')['automatic'] is True,'recheck and automatic review')
    need(proc['B.share']['entry']==m['origin']+'/a/'+app+'/'+version,'stable public URL')


def facts(m,r,platform,rows):
 import ipaddress,urllib.parse as url
 art=m['artifacts']
 runtime=runtime_name(m,platform)
 size=m['sizes'][runtime]
 need(type(size)==int and size>0,'size')
 def real(x):return isinstance(x,str) and len(x.strip())>2 and x.strip().casefold() not in ('fixture','mock','pass','n/a','none','unknown')
 def digest(x):return isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x) and len(set(x))>1
 proc={x['id']:x for x in rows}
 for role in ('developer','player'):
    prep=r['reset'][platform][role]
    need(prep['actor']==r['layers']['L2']['journeys'][platform][role]['actor'] and prep['manifest']==r['manifest'] and prep['cycle']==m['cycle'],'reset binding')
    need(prep['noActiveUsers'] is True and prep['noUserDataTouched'] is True and prep['clean'] is True and prep['runtimePresent'] is False and prep['clientStatePresent'] is False and all(real(prep[k]) for k in ('scope','strategy','restore','before','after')),'clean reset')
    need(prep['mode'] in ('empty','backed-up') and (prep['mode']=='empty' or real(prep['backup'])),'backup')
 for k in ('B.official','B.github','B.share','B.visitor','A.entry'):
    row=proc[k];u=url.urlsplit(row['entry'])
    try:need(ipaddress.ip_address(u.hostname).is_global,'local IP')
    except ValueError as ex:
        if str(ex)=='local IP':raise
        need('.' in u.hostname and not u.hostname.endswith(('.local','.internal','.localhost','.invalid')) and not u.hostname.replace('.','').isdigit(),'not internet')
    f=row['facts']
    need(f['url']==row['entry'] and f['http']==200 and digest(f['bodySha']) and f['browserVisible'] is True,'endpoint')
 need(proc['B.share']['entry']==proc['B.visitor']['entry'],'handoff link')
 check_chat_install(m,platform,proc)
 need(proc['A.download']['facts']['bodySha']==art[wave_name(m,platform)],'client download')
 creator(m,proc,platform)
 for k,expected in {'B.submit':'submitted','B.review':'rules-passed','B.approve':'approved','B.visible':'public','B.share':'shared','B.visitor':'anonymous-visible','B.download':'verified','B.play':'playing','A.cancel':'cancelled-clean','A.offline':'bundle-error-visible','A.retry':'retried','A.runtime':'installed-atomically','A.resume':'device-picker-resumed','A.dropout':'signal-lost-rejected','A.restart':'recovered','A.upgrade':'previous-data-preserved','A.deny':'no-access','A.mismatch':'blocked','B.dropout':'signal-lost-rejected','B.retry':'recovered','B.rollback':'prior-state-restored'}.items():
    need(proc[k]['facts']['observed']==expected,'observed '+k)
 for k in ('B.submit','B.review','B.approve','B.visible','B.download'):
    need(proc[k]['facts']['digest']==proc[k]['releaseId'].split('/')[-1],'verified release')
 for k in ('A.progress','A.slow'):
    a=proc[k];samples=a['facts']['samples']
    progress_size=size
    need(a['facts']['transfer']=='bundled-installer','installer progress evidence')
    need(a['total']==progress_size and len(samples)>=3 and samples[-1][1]==a['received'] and all(len(x)==2 and type(x[0]) in (float,int) and a['start']<=x[0]<=a['end'] and type(x[1])==int and 0<=x[1]<progress_size for x in samples),'progress total')
    need(all(y[0]>x[0] and y[1]>x[1] for x,y in zip(samples,samples[1:])),'progress series')
    if k=='A.slow':need(samples[-1][0]-samples[0][0]>=10,'slow transfer')
 f=proc['A.verify']['facts']
 target={'Mac':'mac-arm64','Windows':'windows-x64'}[platform]
 index='omni-runtime-api1-'+target+'.json'
 need(f['digest']==art[runtime] and f['bytes']==size and verified(m,platform,f) and f['version']==m['engine']
      and f['platform']==target and f['indexSha256']==art[index] and 'member' not in f
      and f['container']==art[wave_name(m,platform)],'verified component integrity')
 for k in ('A.progress','A.cancel','A.offline','A.retry','A.slow','A.verify','A.runtime','A.health','A.reuse','B.reuse'):
    row=proc[k]; v=row['facts']
    need(type(row['downloads']) is int and row['downloads']==0
         and type(v['runtimeRequests']) is int and v['runtimeRequests']==0
         and v['loadedSource']==('reused' if k.endswith('.reuse') else 'bundled'),'unexpected Runtime network '+k)
 v=proc['B.runtime']['facts']
 need(type(v['runtimeRequests']) is int and proc['B.runtime']['installs']==1
      and ((v['loadedSource']=='online' and v['runtimeRequests']>=2) or
           (v['loadedSource']=='bundled' and v['runtimeRequests']==0 and v['container']==art[wave_name(m,platform)]))
      and verified(m,platform,v) and v['indexSha256']==art[index] and v['digest']==art[runtime],'Wave installation after import')
 up=proc['A.upgrade']['facts']
 need(up['reason']=='incompatible' and up['bundleVerified'] is True and up['bundleDigest']==art[runtime]
      and verified(m,platform,up) and up['indexSha256']==art[index] and up['digest']==art[runtime]
      and type(up['runtimeRequests']) is int and type(proc['A.upgrade']['downloads']) is int,
      'Wave must verify the frozen bundle before upgrading')
 # This frozen journey upgrades an earlier incompatible release to the current
 # bundle. A later capability rejection is a separate negotiation and request.
 need(up['loadedSource']=='bundled' and up['runtimeRequests']==0 and proc['A.upgrade']['downloads']==0
      and up['bundleNegotiated'] is True,'Wave skipped its compatible bundled release')
 if platform=='Windows':
    need(f['container']==art[wave_name(m,'Windows')] and f['abi'] in ('312','313'),'Windows installer host')
 # The failure-and-retry observation above is separate from the trusted offline success.
 fallback=proc['A.offline']['facts']['offlinePair']
 need(fallback['reason']=='missing' and fallback['source']=='bundled' and fallback['networkAvailable'] is False
      and type(fallback['runtimeRequests']) is int and fallback['runtimeRequests']==0
      and fallback['version']==m['engine'] and fallback['platform']==target
      and fallback['digest']==art[runtime] and fallback['indexSha256']==art[index]
      and fallback['container']==art[wave_name(m,platform)]
      and verified(m,platform,fallback) and all(fallback[x] is True for x in ('apiNegotiated','healthy'))
      and all(fallback[x] is False for x in ('httpFallback','badSignatureFallback','expiredFallback','corruptFallback','missingFallback','downgrade')),
      'Wave offline pair, no HTTP/trust fallback')
 need(proc['A.runtime']['installs']==1 and proc['A.health']['facts']['protocol']=='omni.device-hub/2' and proc['A.resume']['facts']['automatic'] is True,'install')
 for k in ('A.health','A.reuse','A.secondResult'):
    need(digest(proc[k]['facts']['instance']) and proc[k]['facts']['instance']==proc['A.health']['facts']['instance'],'same install')
 for k in ('A.result','A.secondResult'):
    f=proc[k]['facts'];need(f['completed'] is True and real(f['outcome']) and f['durationMs']>0,'finished game')
 need(proc['A.consent']['facts']['session']!=proc['A.reauthorize']['facts']['session'],'fresh grant')
 for a,b in [('A.consent','A.revoke'),('A.reauthorize','A.secondExit')]:
    need(real(proc[a]['facts']['session']) and proc[b]['facts']['session']==proc[a]['facts']['session'] and proc[b]['facts']['deniedAfterExit'] is True,'exit')
 source=proc['A.select']['source']
 selection=proc['A.select']['facts']
 delivery['check_signal'](source,selection)
 need(selection['userSelected'] is True and selection['realFirst'] is True
      and selection['autoFallback'] is False and proc['A.select']['explicit'] is True,
      'active source selection')
 for k in ('A.quality','A.consent','B.play','A.result','A.revoke','B.exit'):
    need(proc[k]['source']==source,'consumer source drift')
 need(proc['B.play']['facts']['userInteracted'] is True
      and proc['B.play']['facts']['dataProof']==selection['dataProof']
      and proc['A.result']['facts']['dataProof']==selection['dataProof'],'consumer observed interaction')
 need(r['hardwareStatus'][platform]==('PASS' if m['hardware'] else 'NOT_RUN'),'hardware scope')
 if m['hardware']:
    f=proc['A.hardware']['facts']
    need(real(f['model']) and digest(f['sessionProof']) and f['physicalVerified'] is True and f['qualityPassed'] is True,'hardware')


def auth_batch(m,r,folder):
    """Never borrow a process session across cold profiles or platforms."""
    modes=set()
    identifiers=set()
    for platform,rows in r['runs'].items():
        proc={x['id']:x for x in rows}
        def f(k):return proc['B.'+k]['facts']
        def fresh(h):
            need(delivery['digest'](h) and h not in identifiers,'reused authentication identity')
            identifiers.add(h)
        a=f('auth'); ex=f('exchange'); mode=a['mode']
        modes.add(mode)
        process=f('import')['processProof']
        fresh(process)
        fresh(a['intentHash']);fresh(a['requestHash']);fresh(ex['sessionProof'])
        need(all(f(k)['processProof']==process for k in ('confirm','pair','auth','exchange','submit'))
             and ex['http']==200 and ex['expiresAt']>f('submit')['firstByteAt']
             and type(ex['expiresAt']) in (int,float) and ex['expiresAt']<float('inf'),
             'process exchange or expiry')
        if mode=='otp':
            need(a.get('priorOtp') is None and a.get('priorScreenshot') is None
                 and f('pair').get('sessionProof') is None and a['verificationHttp']==200
                 and a['delivery']=='sms' and a['sendHttp']==202,'first OTP delivery')
            continue
        need(all(a.get(k) is None for k in ('delivery','sendHttp','verificationHttp','userRequested')),
             'reuse cannot send OTP')
        ref=a['priorOtp']
        path=Path(ref['file'])
        file=(folder/path).resolve()
        need(not path.is_absolute() and file.is_relative_to(folder.resolve())
             and file.is_file() and sha(file)==ref['sha256'],'prior exchange receipt')
        prior=json.loads(file.read_bytes())
        need(set(prior)==set(SPEC['priorOtp']) and prior['manifest']==r['manifest']
             and prior['cycle']==m['cycle'] and prior['os']==platform and prior['processProof']==process
             and prior['actor']==proc['B.auth']['actor'] and prior['capture']=='native-user'
             and prior['releaseId']==proc['B.confirm']['releaseId'] and prior['bytes']==f('04')['bytes']
             and prior['confirmedBy']=='user' and prior['rights'] is True and prior['audience']=='public'
             and prior['publicScopeShown'] is True and prior['existingSession'] is False
             and prior['userRequested'] is True and prior['delivery']=='sms'
             and prior['sendHttp']==202 and prior['verificationHttp']==prior['exchangeHttp']==200
             and prior['originalWindow'] is True and prior['uploadedBytes']==0
             and type(prior['uploadedBytes']) is int,'native first OTP receipt')
        for key in ('intentHash','requestHash'):fresh(prior[key])
        times=[prior[key] for key in ('confirmedAt','pairedAt','sentAt','verifiedAt','exchangedAt','expiresAt')]
        need(all(type(t) in (int,float) and 0<t<float('inf') for t in times),'prior timestamps')
        confirmed,paired,sent,verified,exchanged,expires=times
        need(proc['B.rollback']['end']<=confirmed<paired<=sent<verified<exchanged<f('confirm')['confirmedAt']
             and verified-sent<=120 and exchanged-paired<=180 and expires>ex['exchangedAt']
             and a['trace']['sessionProof']==prior['sessionProof']==f('pair')['sessionProof']==ex['sessionProof']
             and a['trace']['expiresAt']==expires==ex['expiresAt'] and a['trace']['uninterrupted'] is True
             and a['trace']['revoked'] is False,'cold or expired reused session')
    need(modes=={'otp','reuse'},'batch requires first OTP and live session reuse')


def worker_plan(r):
 # Supplied ahead of the run by the coordinator outside the receipt directory.
 jobs={p+'-'+role:j for p,z in r['layers']['L2']['journeys'].items() for role,j in z.items()}
 jobs.update(r['cross'])
 return {k:{f:j[f] for f in ('actor','task','targetName','controller','accountId','resources','coldDir','warmDir')}
         for k,j in jobs.items()}

def seal(manifest,record):
 import os,sqlite3,subprocess
 m=json.loads(manifest.read_bytes());r=json.loads(record.read_bytes())
 # Trusted inputs are supplied separately by the runner, never by the receipt.
 root=Path(os.environ['Q09_RUNNER']).resolve(strict=True)
 need(not root.is_relative_to(record.parent.resolve()),'separate runner')
 cfg=json.loads((root/'freeze.json').read_bytes())
 need(cfg['manifest']==sha(manifest) and cfg['cycle']==m['cycle'] and cfg['change']==m['change'] and sha(root/'automation.json')==m['automationSha256'],'current freeze')
 if m.get('rule')=='Q09/1.5':
    need(cfg['workerPlan']==worker_plan(r),'coordinator allocation changed')
 for key,commit in m['repos'].items():
    repo=cfg['repos'][key]
    need(subprocess.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip()==commit,'head '+key)
    need(not subprocess.check_output(['git','-C',repo,'status','--porcelain']),'dirty '+key)
    if key in SPEC['logicalTrees']:
        tree=subprocess.check_output(['git','-C',repo,'rev-parse',commit+':'+SPEC['logicalTrees'][key]],text=True).strip()
        need(tree==m['waveCloudTrees'][key],'logical component drift')
    if key=='skill' and m.get('rule')==SPEC['rule']:
        delivery['check_cmd'](repo,commit)
 need(delivery['pin'](m)['treeSha256']==delivery['tree_sha'](cfg['repos']['skill'],m['repos']['skill']),'actual source tree')
 delivery['check_guide'](cfg['repos']['skill'],m)
 for name,h in m['artifacts'].items():
    p=(root/'artifacts'/name).resolve(strict=True)
    need(p.is_relative_to(root/'artifacts') and sha(p)==h and p.stat().st_size==m['sizes'][name],'artifact bytes')
 def receipts(o):
    if isinstance(o,list):
        for v in o:yield from receipts(v)
    elif isinstance(o,dict):
        if 'sha256' in o and 'file' in o:yield o
        for v in o.values():yield from receipts(v)
 seen=set()
 for o in receipts(r):
    p=(record.parent/o['file']).resolve(strict=True)
    need(p.is_relative_to(record.parent.resolve()) and sha(p)==o['sha256'] and o['sha256'] not in seen,'unique proof')
    need(cfg['captures'][o['sha256']]==[m['cycle'],m['release'],r['manifest']],'current capture')
    seen.add(o['sha256'])
 for osname in m['platforms']:
    for who in ('player','developer'):
        prep=r['reset'][osname][who]
        for phase in ('before','after'):
            need(prep[phase+'Evidence']['sha256'] in seen,'reset evidence')
 db=sqlite3.connect(root/'accepted.sqlite')
 try:
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS used (key TEXT PRIMARY KEY)')
        db.executemany('INSERT INTO used VALUES (?)',[(v,) for v in [m['cycle'],r['manifest'],*seen]])
 finally:db.close()

def verify_shape(manifest,record):
 m=json.loads(manifest.read_bytes());r=json.loads(record.read_bytes())
 need(set(m['repos'])=={'website','skill','wave','cloud','runtime'} and all(re.fullmatch('[0-9a-f]{40}',v) for v in m['repos'].values()),'commits')
 need(m['artifacts'] and all(re.fullmatch('[0-9a-f]{64}',v) for v in m['artifacts'].values()),'artifacts')
 delivery['check_cloud'](m)
 need(m['rule']==SPEC['rule'] and r['creatorSchema']==SPEC['schema'],'creator schema')
 need(sha(manifest)==r['manifest'],'changed version')
 check_layers(m,r,record.parent)
 journey_gate(m,r,record.parent)
 need(r['status']=='PASS' and r['humanReview'] is True and r['cold'] is True and r['hardDefects']==0 and 85<=r['score']<=100,'cold run / review / visual')
 need(m['platforms'] and set(m['platforms'])==set(r['runs']),'platform coverage')
 for platform,rows in r['runs'].items():
    facts(m,r,platform,rows)
    required=STEPS+(['A.hardware'] if m['hardware'] else [])
    need([i['id'] for i in rows]==required,'step order')
    last=0
    for i in rows:
        k=i['id']
        need(i['status']=='PASS' and i['manifest']==r['manifest'] and i['mode']=='native-user' and not i['assisted'],k)
        need(type(i['clicks'])==int and i['clicks']>=0 and last<=i['start']<i['end'],k)
        last=i['end']
        need(all(isinstance(i[f],str) and i[f].strip() for f in ('friction','repeatedFields','copy','switches','recovery','source','hardware')),k)
        p=(record.parent/i['file']).resolve()
        need(p.is_relative_to(record.resolve().parent) and p.is_file() and p.stat().st_size>0 and sha(p)==i['sha256'],k)
        if platform=='Windows':
            j=r['layers']['L2']['journeys']['Windows'][i['role']]
            need(i['os']=='Windows' and i['remote']==j['access'] and (j['access'],j['controller']) in
                 [('direct','windows-codex'),('UU','office-mac')],k)
        else:need(i['os']==platform,k)
        if k=='A.hardware':need(i['source']=='physical',k)
 need(set(r['hardwareStatus'])==set(r['runs']),'hardware status by platform')
 auth_batch(m,r,record.parent)

def verify(manifest,record):
 import runpy
 runpy.run_path(str(Path(__file__).with_name('delivery.py')))['verify'](manifest,record)
 verify_shape(manifest,record)
 seal(manifest,record)
if __name__=='__main__':
 try:
    verify(Path(sys.argv[1]),Path(sys.argv[2]))
 except (Exception,IndexError,KeyError,TypeError,OverflowError,AttributeError,ValueError,OSError) as e:sys.exit('Q09 BLOCKED '+str(e))
 print('Q09 evidence structure eligible for review only. Q08 still required.')
