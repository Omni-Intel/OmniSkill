"""Exercise the shipped CLI with no device, network, or Runtime installation."""
from pathlib import Path
import json, os, shutil, subprocess, sys, tempfile, zipfile

scripts=Path(__file__).resolve().parent/'skills/omni-eeg/scripts'

def journey(root,names,hz):
    root.mkdir()
    def write(name,obj):
        (root/name).write_text(json.dumps(obj),encoding='utf8')
    def cli(op,*args,fail=False):
        cmd=[sys.executable,'-ISB',scripts/'brain','creator',op,'--project',root,*args]
        p=subprocess.run(cmd,cwd=root,env=dict(os.environ,HOME=str(root),CFFIXED_USER_HOME=str(root),
            LOCALAPPDATA=str(root),TMPDIR=str(root)),capture_output=True,text=True,timeout=30)
        assert bool(p.returncode)==fail and 'Traceback' not in p.stderr,(op,p.stderr)
        if not fail:return json.loads(p.stdout.splitlines()[-1])
    common=['--goal','用信号强弱改变大小','--confirmed','--purpose']
    create=['--','art','--id','lab.five.spark','--name','拾光练习','--author','QA','--kind','trigger']
    choice=dict(kind='none',name='手动',reason='不需要脑电',validationScope='component-only',artifacts=[],adapter=None,delivery=None)
    if names:
        write('input.omnirequirements',dict(schema='omni.runtime.device-requirements/1',sites=[dict(site=n,required=True) for n in names],minHz=hz))
        cli('begin',*common,'eeg',fail=True)
        assert cli('begin',*common,'eeg','--requirements','input.omnirequirements')['next']==3
        cli('create',*create,'--no-input',fail=True)
        write('plan.json',dict(mode='passthrough',method='原样',reason='直接计算',requiredMetadata=['unit','reference'],artifacts=[],adapter=None,delivery={}))
        cli('prepare','--plan','plan.json')
        for file in ('starter-predict.js','starter-app.js','stream.js','main.html'):
            shutil.copyfile(scripts/'v3'/file,root/file)
        weights=dict(kind='sites',names=names,minHz=hz,batchMs=100,unit='uV',reference='device',quality='valid',scale=10,threshold=.48,mode='trigger')
        (root/'weights.js').write_text('const weights = '+json.dumps(weights)+';\n')
        (root/'adapter.cjs').write_text("""const fs=require('fs'),vm=require('vm');
const src=['weights.js','starter-predict.js'].map(n=>fs.readFileSync(__dirname+'/'+n,'utf8')).join('\\n')
const predict=vm.runInNewContext(src+';predict')
exports.run=x=>{const schema='omni.creator-adapter-output/1'
try{return {schema,accepted:true,output:predict(x.channels,x.hz)[0]}}
catch{return {schema,accepted:false,output:null}}}""")
        files={'app.js':'starter-app.js','model/weights.js':'weights.js','model/predict.js':'starter-predict.js','stream.js':'stream.js'}
        choice.update(kind='rule',name='信号振幅',reason='用振幅驱动光环',artifacts=[*files.values(),'adapter.cjs'],
            adapter={'path':'adapter.cjs','function':'run'},delivery=dict(entry='main.html',entrySource='main.html',entryMode='route',files=files,
            models=[dict(path='model/weights.js',format='text/javascript',license='MIT',loader='model/predict.js')]))
        write('cases.json',dict(schema='omni.creator-fixtures/2',cases=[
            dict(name='valid',kind='positive',input=dict(channels=[[-10,10]*(hz//2)]*len(names),hz=hz),expect=[dict(path='',op='eq',value=.5)]),
            dict(name='flat',kind='negative',input=dict(channels=[[0]*hz]*len(names),hz=hz),expect=[])]))
        create+=['--sites',','.join(names),'--min-hz',str(hz)]
    else:
        cli('begin','--goal','手动切换光色','--confirmed','--purpose','no-input')
        cli('prepare')
        create=create[:-2]+['--no-input']
    write('choice.json',choice)
    cli('choose','--choice','choice.json','--confirmed')
    if names:
        cli('test',fail=True)
        cli('test','--fixtures','cases.json')
        cli('create',*create[:-1],str(hz+10),fail=True)
        cli('create',*create[:-3],'OZ','--min-hz',str(hz),fail=True)
    else:cli('test')
    assert cli('create',*create)['next']==4
    assert cli('pack','--out','game.omniapp')['next']==4
    verify=cli('verify-package','--package','game.omniapp')
    assert verify['next']==5 and not verify['gui_verified'] and not verify['hardware_verified']
    assert cli('status')['next']==5
    with zipfile.ZipFile(root/'game.omniapp') as z:
        signal=json.loads(z.read('manifest.json'))['input']
        if names:assert signal['names']==names and signal['minHz']==hz and signal['unit']=='uV'
        else:assert signal is None
    assert signal==verify['input'] and not verify['human_verified']
    if names:
        predictor=root/'art/model/predict.js'
        original=predictor.read_bytes()
        predictor.write_text('throw Error("changed")')
        cli('pack','--out','changed.omniapp',fail=True)
        assert not (root/'changed.omniapp').exists()
        predictor.write_bytes(original)
        assert cli('status')['next']==3
    assert not (root/'Library/Application Support/OmniRuntime').exists()
    print('PASS',names,hz,verify['package_sha256'],'Wave device verification pending')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as t:
        base=Path(t)
        journey(base/'pair',['FP1','O2'],250)
        journey(base/'second',['F4','F3'],500)
        journey(base/'manual',[],0)
