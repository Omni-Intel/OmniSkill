"""Offline Q09-P0-15 components only. No device, service, account, GUI, installation or network."""
from pathlib import Path
from unittest.mock import patch
import json, os, subprocess, sys, tempfile

ROOT=Path(__file__).resolve().parent
SCRIPTS=ROOT/'skills/omni-eeg/scripts'
sys.path.insert(0,str(SCRIPTS))
import shared_device as dev, linked_view, preview_host, runtime_probe


def reject(method,*args):
    try:method(*args)
    except (ValueError,RuntimeError):return
    raise AssertionError('expected refusal '+method.__name__)


def test_packages(home):
    def cli(*args,ok=True):
        p=subprocess.run([sys.executable,'-ISB',SCRIPTS/'brain','platform',*args],cwd=home,
            env=dict(os.environ,HOME=str(home),TMPDIR=str(home),LOCALAPPDATA=str(home)),capture_output=True,timeout=15)
        assert (p.returncode==0)==ok,p.stderr
    cli('create','implicit','--id','lab.demo.implicit','--name','implicit','--author','Test','--kind','trigger',ok=False)
    project=home/'three'
    project.mkdir()
    (project/'index.html').write_text('<!doctype html><title>Channel fixture</title><p>CH2 · CH19</p>')
    cases=[('one',['--kind','trigger','--sites','O1,O2','--min-hz','250'],['O1','O2']),
           ('two',['--sites','C3,C4','--min-hz','500'],['C3','C4']),
           ('three',['--format','v3','--entry','index.html','--channels','CH2,CH19','--min-hz','500'],['CH2','CH19'])]
    for name,flags,expected in cases:
        cli('create',name,'--id','lab.demo.'+name,'--name',name,'--author','Test',*flags)
        cli('check',name)
        target=home/(name+'.omniapp')
        cli('pack',name,'--out',target)
        cli('check',target)
        demand=dev.package_input(target)
        assert demand['names']==expected
        reject(preview_host.package,target)
        target.write_bytes(target.read_bytes()+b'!')
        reject(dev.package_input,target)
    print('PASS rejected implicit sites, verified explicit site and channel v3 Skill CLI packages, no native preview bypass, appended data rejected')


def test_sources(profiles):
    descriptors=[p for p in profiles if p.get('category')=='synthetic']
    ids=[p['device_id'] for p in descriptors]
    def choices(values,rows=profiles):
        return dev.sources(lambda op:values if op=='list' else dict(api_version='1.0',profiles=rows,
                methods=list(runtime_probe.METHODS.values()),raw_eeg=False,requires_physical_consent=True))
    catalog=choices(ids+['musmet'])
    demand=dev.control_input()
    reject(choices,ids+['sim-other'])
    reject(choices,ids+['ble-'+'7'*32])
    reject(choices,ids+ids)
    reject(choices,ids,profiles+[descriptors[0]])
    assert set(choices(['virtual','virtual2'],[]))=={'virtual','virtual2'}
    assert 'musmet' not in choices(ids)
    assert 'sim-cap32' in catalog and 'sim-cap64' in catalog
    for p in descriptors:
        ident=p['device_id'];rate=p['hz']
        rows=[dict(name='CH'+str(i),site=p['sites']['CH'+str(i)],valid=True,quality='良好',samples=[1,2])
              for i in range(1,p['channels']+1)]
        def state(**kw):
            return dict(dict(device_id=ident,connected=True,provenance='virtual',virtual=True,epoch='e1',
                             hz=rate,mapping_confirmed=True,ready=True,overall='良好',channels=rows),**kw)
        for spec in (demand,dict(mode='v3',kind='sites',names=['C3','CZ','C4'],minHz=500,batchMs=100),
                     dict(mode='v3',kind='channels',names=['CH1','CH32'],minHz=500,batchMs=100),None):
            result,binding=dev.inspect_source(lambda op:state(),state(),catalog,spec,ident)
            before=dev.options({ident:catalog[ident]},spec)[0]
            assert result['channels'] and result['mapping_confirmed'] and binding[:3]==(ident,rate,'e1')
            assert all('samples' not in row for row in result['channels'])
            assert dev.pairs(result['channels'])==dev.pairs(before['channels'])==dev.pairs(rows)
            assert len(before['channels'])==p['channels']
            needed=(spec or {}).get('names',[])
            column='name' if spec and spec['kind']=='channels' else 'site'
            hits=[r[column].upper() for r in rows if r[column].upper() in needed]
            for rowset in (result['channels'],before['channels']):
                assert [r[column].upper() for r in rowset if r['required']]==hits
            assert result['ready']==(not spec or (spec['mode']=='control' and len(hits)==len(needed)))
            if spec and rate<spec['minHz']:assert '采样率' in result['reason'] and '采样率' in before['reason']
        if ident!='sim-cap32':continue
        reject(dev.inspect_source,lambda op:state(epoch='e2'),state(),catalog,demand,ident)
        reject(dev.inspect_source,lambda op:state(),state(provenance='sdk'),catalog,demand,ident)
        reject(dev.inspect_source,lambda op:state(),state(),catalog,demand,'virtual2')
        reject(dev.inspect_source,lambda op:state(channels=rows[::-1]),state(),catalog,demand,ident)
        for changes in [dict(channels=rows[::-1]),dict(mapping_confirmed=False),dict(connected=False),dict(hz=250),
                        dict(channels=[dict(r,site='O1') for r in rows]),dict(channels=[dict(r,site=None) for r in rows]),
                        dict(channels=[dict(r,quality='较差') if r['site']=='O1' else r for r in rows])]:
            result,_=dev.inspect_source(lambda op:state(**changes),state(**changes),catalog,demand)
            assert not result['ready'] and result['reason']
        # Use the actual Preview state machine, with an in-memory verified session.
        for changed in (False,True):
            server=preview_host.Preview(None,None,'local',dict(name='test'))
            server.sources=catalog;server.identity={};server.child=type('Relay',(),{'pid':4})()
            server.pipe=type('Fake',(),{'denied':lambda *args:True})()
            actions=[]
            def call(op,*args,**kw):
                actions.append(op)
                if op in ('status','quality'):return state(epoch='e2' if changed and 'allow' in actions else 'e1')
                return True
            server.call=call
            with patch.object(linked_view,'health',return_value={'version':'test'}):
                assert server._action('status')['ready'] and 'allow' not in actions
                if changed:reject(server._action,'allow')
                else:assert server._action('allow')['authorized'] and server.playing
    print('PASS',len(ids),'synthetic profiles, all ordered rows, correct required flags, missing/rate/reorder/quality, source and grant change denied')


def test_pages():
    html=(SCRIPTS/'preview.html').read_text()
    html=html.replace('@mappingCSS',linked_view.MAPPING_CSS).replace('@mappingJS',linked_view.MAPPING_JS)
    for section in ('scene','session'):
        html=html.replace('@'+section,(SCRIPTS/('preview_'+section+'.js')).read_text())
    template=(SCRIPTS/'runtime_app.html').read_text().replace('@mappingCSS',linked_view.MAPPING_CSS).replace('@mappingJS',linked_view.MAPPING_JS)
    for page in [linked_view.PAGE,html,template]:
        assert 'value="virtual"' not in page and '未配置' in page and '★ 所需' in page and 'overflow:auto' in page
        js=page.split('<script nonce="@N">',1)[1].split('</script>')[0]
        subprocess.run(['node','--check'],input=js.encode(),check=True)
    print('PASS all three generated page scripts parse, no default source')
    print('NOT_RUN real hardware, installed Runtime, browser, UI, network, OS acceptance')


if __name__=='__main__':
    devices=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent/'runtime/runtime/devices'
    profiles=[json.loads(f.read_bytes()) for f in sorted(devices.glob('*/*.json'))]
    with tempfile.TemporaryDirectory(dir=None) as tmp:test_packages(Path(tmp))
    test_sources(profiles)
    test_pages()
