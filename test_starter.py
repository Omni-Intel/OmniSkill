"""Clean home, local simulation and browser interaction. No model or live device."""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def browser_test(html,exe):
    script="""<script>
    const click=id=>document.getElementById(id).click()
    function requireOK(ok){if(!ok) throw Error('interaction failed')}
    const control=i=>document.querySelectorAll('#controls button')[i]
    const answer=()=>document.querySelector('#answer').textContent
    const first=answer();click('auto');requireOK(first===answer());click('pause')
    control(1).click();requireOK(answer()===items[1][2])
    click('auto');click('pause');requireOK(timer===null)
    click('poor');requireOK(answer()==='暂停反馈' && control(0).disabled)
    click('disconnect');control(1).click();requireOK(answer()==='暂停反馈')
    click('recover');control(0).click();requireOK(answer()===items[0][2])
    document.querySelectorAll('input').forEach(x=>x.click())
    requireOK(document.querySelector('#score').textContent.includes('4 / 4'))
    document.body.setAttribute('data-check','passed')
    </script>"""
    with tempfile.TemporaryDirectory() as folder:
        test=Path(folder)/'qa.html'
        test.write_text(html.replace('</body>','').replace('</html>',script+'</html>'),encoding='utf8')
        r=subprocess.run([str(exe),'--headless','--disable-background-networking','--no-first-run',
            '--user-data-dir='+str(Path(folder)/'profile'),'--dump-dom',test.as_uri()],
            capture_output=True,timeout=45)
        if b'data-check="passed"' not in r.stdout:raise RuntimeError('Browser failed '+str(r.stderr[-240:]))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',required=True,type=Path)
    ap.add_argument('--browser',type=Path)
    ap.add_argument('--skill',type=Path)
    a=ap.parse_args()
    out=a.out.resolve()
    home=out/'空白 home'
    home.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,HOME=str(home),USERPROFILE=str(home))
    env.pop('OMNI_CLIENT_FILE',None)
    def run(*args,deny=False):
        r=subprocess.run([sys.executable,'-IB','-X','utf8',*map(str,args)],cwd=out,env=env,
            capture_output=True,encoding='utf8',timeout=60)
        if (r.returncode!=0)!=deny:raise RuntimeError(r.stdout+r.stderr)
        return r.stdout
    if not a.skill:
        run(ROOT/'install_global.py','--opencode' if os.name=='nt' else '--workbuddy')
    skill=a.skill.resolve() if a.skill else home/('.config/opencode' if os.name=='nt' else '.workbuddy')/'skills/omni-eeg'
    brain=skill/'scripts/brain'
    for flags in [[], ['--commercial']] + [['--use', use] for use in
            ('simulation','bands','bookmarks','classification','embeddings','agent','experiment')]:
        answer=json.loads(run(brain,'runtime','model','recommend',*flags))
        assert answer['action']=='clarify' and answer['model'] is None
        assert not answer['ready'] and not answer['install_required'] and not answer['supported']
        assert not answer['download'] and not answer['download_urls']
        if 'classification' in flags: assert '标签' in answer['reason']
    for task,action in [('raw','display'),('bandpower','signal_processing'),('encoder','ask_before_install')]:
        answer=json.loads(run(brain,'runtime','model','recommend','--use',task))
        assert answer['action']==action and not answer['download'] and not answer['ready']
        assert answer['install_required']==(task=='encoder')
        if task=='encoder':
            assert answer['model']=='OmniEEG-0.1-Large' and answer['supported']==['Large']
            assert answer['download_urls'] and set(answer['download_urls'])==set(answer['download_sha256'])
    commercial=json.loads(run(brain,'runtime','model','recommend','--use','encoder','--commercial'))
    assert commercial['action']=='check_license' and '许可' in commercial['reason']
    assert not commercial['install_required'] and not commercial['download'] and not commercial['download_urls']
    assert not (home/'.quanyu-eeg/models').exists()
    assert not json.loads(run(brain,'runtime','model','check'))['ready']
    run(brain,'runtime','model','install',deny=True)
    assert not (home/'.quanyu-eeg/models').exists()
    run(brain,'starter','--scene','focus','--sequence','sad,happy','--out','invalid',deny=True)
    for name in ['focus','mood','rest','rhythm']:
        target=out/name
        run(brain,'starter','--scene',name,'--out',target)
        assert not (target/'dist').exists()
        run(brain,'release',target,deny=True)
        run(brain,'deploy',target,'--target','local',deny=True)
        assert not (target/'dist').exists()
        html=(target/'app.html').read_text(encoding='utf8')
        if a.browser:browser_test(html,a.browser)
        result=run(brain,'release',target,'--preview-confirmed')
        sim=json.loads((target/'app-data.json').read_text(encoding='utf8'))['simulation']
        assert sim['explanation'] in result and sim['foundation_model_used'] is False
        assert sim['driver']==('band_ratio' if name=='rhythm' else 'scripted_labels')
        assert html==(target/'dist/index.html').read_text(encoding='utf8')
        print(name,'PASS',flush=True)
    assert not (home/'.quanyu-eeg/runtime/session.json').exists()
    (out/'result.json').write_text(json.dumps(dict(browser=a.browser.name if a.browser else None,
            scenes=4,model_loaded=False,hardware=False,passed=True)),encoding='utf8')
if __name__=='__main__':main()
