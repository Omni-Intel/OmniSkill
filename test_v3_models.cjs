// Runs only the two freshly created demo models. No network, browser, or UI.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const dir=process.argv[2], files=name=>fs.readFileSync(path.join(dir,name),'utf8');
const events={}, outputs=[], marker={}; let stopped=0, timer;
const sandbox={
  window:{addEventListener:(k,cb)=>events[k]=cb}, document:{querySelector:()=>marker},
  setTimeout:cb=>timer=cb, clearTimeout:()=>timer=null,
  scene:{stop:()=>{stopped++;},update:r=>outputs.push([...r])}
};
vm.createContext(sandbox);
for(const n of ['model/weights.js','model/predict.js','stream.js'])vm.runInContext(files(n),sandbox);
const {names,minHz:hz}=JSON.parse(files('manifest.json')).input;
const reef=names.length===2;
let cursor=0;
function send(k,amp,fields={}) {
  const samples=Object.fromEntries(names.map((name,i)=>[name,Array.from({length:hz/10},(_,j)=>amp*(1+i*.03)*Math.sin(2*Math.PI*k*(cursor+j)/hz))]));
  cursor+=hz/10;
  events['omni:frame']({detail:{epoch:'a',source:'virtual',quality:'valid',names,hz,unit:'uV',reference:'device',
                              cursor,timestamp:Date.now()/1000,samples,...fields}});
}
function windowOf(k,a){for(let i=0;i<10;i++)send(k,a);}
windowOf(5,1);
assert.equal(outputs.length,1);
assert.equal(outputs[0].length,reef?1:4);
windowOf(10,22);
assert(outputs.at(-1)[0]>outputs[0][0]+.4);
const count=outputs.length;
for(const fields of [{quality:'poor'},{source:'unknown'},{timestamp:100},{names:[...names].reverse()},{hz:hz/2}]) {
  const last=stopped;
  send(10,10,fields);
  assert(stopped>last);
  for(let i=0;i<9;i++)send(10,10);
  assert.equal(outputs.length,count);
}
events['omni:stop']();
windowOf(10,0);
assert.equal(outputs.length,count);
windowOf(10,5);
assert.equal(outputs.length,count+1);
timer();assert(marker.textContent.includes('中断'));
events['omni:stop']();assert(marker.textContent.includes('结束'));
console.log('PASS',path.basename(dir),hz,names.length,'model response',outputs[0][0].toFixed(5),outputs[count-1][0].toFixed(5),'invalid, wrong source, stale, reordered, flat, timeout and stop reset');
