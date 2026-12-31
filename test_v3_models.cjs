// Exercise both actual models. Each terminal event needs a fresh host session.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const dir=process.argv[2], files=name=>fs.readFileSync(path.join(dir,name),'utf8');
const {names,minHz:hz}=JSON.parse(files('manifest.json')).input;
function session(){
  const events={}, outputs=[], marker={};
  let timer, cursor=0, time=1700000000000;
  const sandbox={
    window:{addEventListener:(k,cb)=>events[k]=cb}, document:{querySelector:()=>marker},
    Date:{now:()=>time},setTimeout:cb=>timer=cb, clearTimeout:()=>timer=null,
    scene:{stop(){},update:r=>outputs.push([...r])}
  };
  vm.createContext(sandbox);
  for(const n of ['model/weights.js','model/predict.js','stream.js'])vm.runInContext(files(n),sandbox);
  function samples(k,amp,size){
    return names.map((name,i)=>Array.from({length:size},(_,j)=>amp*(1+i*.03)*Math.sin(2*Math.PI*k*(cursor+j)/hz)));
  }
  function send(fields={},k=10,amp=22){
    const rows=samples(k,amp,hz/10);
    cursor+=hz/10; time+=100;
    events['omni:frame']({detail:{epoch:'a',source:'virtual',quality:'valid',names,hz,unit:'uV',reference:'device',
      cursor,timestamp:time/1000,samples:Object.fromEntries(names.map((n,i)=>[n,rows[i]])),...fields}});
  }
  function batch(k=10,a=22){for(let i=0;i<10;i++)send({},k,a)}
  const predict=vm.runInContext('predict',sandbox);
  const model=(k,a)=>predict(samples(k,a,hz),hz);
  return {model,outputs,send,batch,marker,stop:events['omni:stop'],expire:()=>timer()};
}
const run=session(), low=run.model(5,1), high=run.model(10,22);
assert.equal(low.length,names.length===2?1:4);
assert(high[0]>low[0]+.4);
assert.throws(()=>run.model(10,0));
run.batch(5,1);
if(names.length>8||hz>1000){
  assert.match(run.marker.textContent,/不匹配/);
  assert.equal(run.outputs.length,0);
  console.log('PASS model response and explicit stream rejection beyond current input limits',hz,names.length);
}else{
  assert.equal(run.outputs.length,1);
  run.batch(); assert(run.outputs.at(-1)[0]>run.outputs[0][0]+.4);
  const count=run.outputs.length;
  run.send({quality:'poor'});
  for(let i=0;i<9;i++)run.send();
  assert.equal(run.outputs.length,count);
  run.send();assert.equal(run.outputs.length,count+1);
  run.batch(10,0);assert.match(run.marker.textContent,/拒识/);
  for(const action of [s=>s.stop(),s=>s.expire(),...[{source:'unknown'},{timestamp:100},{names:[...names].reverse()},{hz:hz/2}].map(fields=>s=>s.send(fields))]){
    const s=session();s.batch();assert.equal(s.outputs.length,1);
    action(s);assert.match(s.marker.textContent,/结束|中断/);
    s.batch();assert.equal(s.outputs.length,1);
  }
  console.log('PASS model response, quality recovery, flat rejection, terminal source, stale, order, rate, timeout and stop');
}
