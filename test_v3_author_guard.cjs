const fs=require('fs'),vm=require('vm'),assert=require('assert').strict,path=require('path');
const folder=process.argv[2]||path.join(__dirname,'skills/omni-eeg/scripts/v3');
const grad={addColorStop(){}};
function single({names=['O1','O2'],hz=250,batch=100,source='virtual'}={}){
 let time=1700000000000,cursor=0,offset=0,timers=new Map(),seq=0;
 const listeners={},dl={},nodes={};
 const g=new Proxy({createRadialGradient:()=>grad},{get:(o,k)=>k in o?o[k]:()=>{}});
 const el=q=>nodes[q]||(nodes[q]={textContent:'',append:child=>{nodes.replay=child},getContext:()=>g,getBoundingClientRect:()=>({left:0,top:0,width:1200,height:690})});
 const doc={hidden:false,createElement:el,title:'Tester',querySelector:el,addEventListener:(k,f)=>dl[k]=f};
 const env={document:doc,window:{addEventListener:(k,f)=>listeners[k]=f},Date:{now:()=>time},setTimeout:(f,d)=>{let i=++seq;timers.set(i,f);return i},clearTimeout:i=>timers.delete(i)};
 vm.createContext(env);
 vm.runInContext('const weights='+JSON.stringify({names,minHz:hz,batchMs:batch,reference:'device',scale:10,threshold:.48,mode:'trigger'})+';',env);
 for(const n of ['starter-predict.js','starter-app.js','stream.js'])vm.runInContext(fs.readFileSync(path.join(folder,n),'utf8'),env);
 function frame(changes={},opts={}){
   time+=batch;const count=hz*batch/1000;cursor+=count;
   const a=Array.from({length:count},()=>30*Math.sin(2*Math.PI*10*(offset++)/hz));
   const f={source,epoch:'e1',cursor,timestamp:time/1000,hz,names,unit:'uV',reference:'device',quality:'valid',samples:Object.fromEntries((opts.reverse?[...names].reverse():names).map(n=>[n,a])),...changes};
   listeners['omni:frame']({detail:f});
 }
 function score(){for(let n=0;n<Math.ceil(1000/batch)+3;n++)frame();el('canvas').onpointerdown({clientX:20,clientY:20});assert.equal(el('#readout').textContent,'01')}
 function ended(){assert.equal(el('#readout').textContent,'00');const reason=el('#status').textContent;for(let n=0;n<25;n++)frame();el('canvas').onpointerdown({clientX:20,clientY:20});assert.equal(el('#readout').textContent,'00');assert.equal(el('#status').textContent,reason)}
 return{frame,score,ended,el,doc,dl,listeners,expire:()=>{for(const f of [...timers.values()])f()}};
}
{
 const run=single(), replay=run.el('replay');
 for(let round=0;round<2;round++){
   run.score();
   for(let i=1;i<6;i++){
     for(let n=0;n<8;n++)run.frame();
     run.el('canvas').onpointerdown({});
   }
   assert.equal(run.el('#readout').textContent,'06');
   assert(!replay.hidden&&!replay.disabled);
   if(!round){replay.onclick();assert.equal(run.el('#readout').textContent,'00');assert(replay.hidden)}
 }
 run.listeners['omni:stop']();replay.onclick();assert(replay.hidden);run.ended();
}
for(const args of [{names:['O1','O2'],hz:250},{names:['F3','F4'],hz:500,source:'sdk'},{names:['EARL','EARR'],hz:250,batch:200}]){
 const h=single(args);h.score();h.listeners['omni:stop']();h.ended();
}
const recover=single();recover.score();recover.frame({quality:'reject'});assert.match(recover.el('#status').textContent,/质量不足/);assert.equal(recover.el('#readout').textContent,'01');
recover.el('canvas').onpointerdown({});assert.equal(recover.el('#readout').textContent,'01');
for(let n=0;n<17;n++)recover.frame({}, {reverse:true});
assert.match(recover.el('#status').textContent,/虚拟信号/);recover.el('canvas').onpointerdown({});assert.equal(recover.el('#readout').textContent,'02');
for(const [n,update] of [
 ...['mV','µV','μV','',undefined].map(unit=>['incorrect unit '+String(unit),h=>h.frame({unit})]),
 ['source change',h=>h.frame({source:'sdk'})],['epoch change',h=>h.frame({epoch:'e2'})],
 ['rate change',h=>h.frame({hz:500,samples:{O1:Array(50).fill(2),O2:Array(50).fill(2)}})],
 ['site change',h=>h.frame({names:['O1','C3']})],['missing mapped site',h=>h.frame({samples:{O1:Array(25).fill(2)}})],
 ['pending unconfirmed channel names',h=>h.frame({names:['CH7','CH2']})],
 ['stop',h=>h.listeners['omni:stop']()],
 ['gap',h=>h.frame({cursor:9999})],['timeout',h=>h.expire()],
 ['unimplemented replay',h=>h.frame({source:'licensed-replay'})]
 ]){const h=single();h.score();update(h);h.ended();console.log(n,'terminal & score cleared PASS')}
console.log('Same identity quality pause/recovery and different confirmed sites/rates/ordered mappings: PASS (synthetic component evidence)');
const hidden=single();hidden.doc.hidden=true;hidden.dl.visibilitychange?.();hidden.score();
hidden.listeners['omni:stop']();hidden.ended();
console.log('Background signal continues until host stop: PASS');
// 2-role guard: independently declared sites/rates and aliases; no recipes/weights.
function multi(){
 let now=1700000000000,seq=0,c=[0,0],count=0,paused=0,stopped=0,ls={},dl={},newTimer=0,timers=new Map();
 const spec=(names,minHz)=>({kind:'sites',names,minHz,unit:'uV',reference:'device',quality:'valid',batchMs:100});
 const roles=[{roleId:'left',input:spec(['F3','F4'],250)},{roleId:'right',input:spec(['EARL','EARR'],500)}];
 const doc={hidden:false,addEventListener:(k,f)=>dl[k]=f};
 const env={window:{addEventListener:(k,f)=>ls[k]=f},document:doc,Date:{now:()=>now},setTimeout:(f,d)=>{let i=++newTimer;timers.set(i,f);return i},clearTimeout:i=>timers.delete(i),roles,onFrame:()=>count++,onPause:()=>paused++,onStop:()=>{stopped++;count=0}};
 vm.createContext(env);vm.runInContext(fs.readFileSync(path.join(folder,'multi-stream.js'),'utf8'),env);vm.runInContext('createOmniMultiStream({playerInputs:roles,onFrame,onPause,onStop})',env);
 function pair(mutate=()=>{},mPacket=()=>{}){
  now+=100;const r=roles.map((role,i)=>{let s=role.input,hz=s.minHz,n=hz/10;c[i]+=n;return {roleId:role.roleId,sourceId:'device'+i,sessionId:'session'+i,frame:{source:i?'sdk':'virtual',epoch:'ep'+i,cursor:c[i],timestamp:(now-i*20)/1000,names:s.names,hz,unit:'uV',reference:'device',quality:'valid',samples:Object.fromEntries(s.names.map(nm=>[nm,Array(n).fill(2)]))}}});
  mutate(r);const packet={schema:'omni.multi-frame.v1',cursor:++seq,timestamp:Math.min(...r.map(x=>x.frame.timestamp)),roles:r};mPacket(packet);
  ls['omni:multi-frame']({detail:packet});
 }
 return {pair,ls,dl,doc,counts:()=>[count,paused,stopped],expire:()=>{for(const f of [...timers.values()])f()}};
}
let m=multi();m.pair();assert.deepEqual(m.counts(),[1,0,0]);m.pair(r=>r[0].frame.quality='reject');assert.deepEqual(m.counts(),[1,1,0]);m.pair();assert.deepEqual(m.counts(),[2,1,0]);
assert.equal(m.ls['omni:frame'],undefined);
for(const mutate of [r=>r[0].frame.unit="mV",r=>delete r[1].frame.unit,r=>r[0].sourceId=r[1].sourceId,r=>r[0].sessionId='swap',r=>r[0].frame.epoch='changed',r=>r[0].frame.source='sdk',r=>r[0].frame.names=['CH1','F4'],r=>r[0].frame.timestamp-=.15,r=>r[0].frame.cursor+=25]){
 let h=multi();h.pair();h.pair(mutate);assert.equal(h.counts()[2],1);for(let i=0;i<5;i++)h.pair();assert.equal(h.counts()[0],0);
}
m.ls['omni:stop']();assert.equal(m.counts()[2],1);m.pair();assert.equal(m.counts()[0],0);
let bg=multi();bg.pair();bg.doc.hidden=true;bg.dl.visibilitychange?.();bg.pair();assert.deepEqual(bg.counts(),[2,0,0]);
bg.ls['omni:stop']();assert.equal(bg.counts()[2],1);
console.log('Optional multi-role adapter: mixed sites/rates, distinct roles, quality recovery, duplicate ID, identity/site/time/cursor change, background continuity, explicit stop: PASS');
