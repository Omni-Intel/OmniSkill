// Author-side defensive adapter. Trusted Wave grants/validates the actual device and lease.
// A run's identity survives calibration resets; stop is terminal. New run requires a fresh host.
(() => {
  const names=weights.names, history=names.map(()=>[]), status=document.querySelector('#status');
  const batch=weights.batchMs||100, timeout=Math.max(450,2*batch);
  let binding=null,cursor=null,stamp=null,last=null,timer=null,closed=false;
  const sameKeys=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join(',')===keys;
  function pause(reason) {
    clearTimeout(timer); history.forEach(x=>{x.length=0}); last=null;
    scene.stop(); status.textContent=reason;
  }
  function terminate(reason='授权已结束，请重新选择设备并授权') {
    if(closed)return;closed=true;pause(reason);
    if(typeof scene.terminate==='function')scene.terminate();
  }
  function watch(){clearTimeout(timer);timer=setTimeout(()=>terminate('信号中断，本局结束，请重新授权'),timeout);}
  window.addEventListener('omni:stop',()=>terminate());
  document.addEventListener('visibilitychange',()=>{if(document.hidden)terminate('已切换到后台，本局结束，请重新授权');});
  window.addEventListener('omni:frame', event => {
    if(closed||document.hidden)return;
    const f=event.detail,now=Date.now()/1000;
    try{
      if(!sameKeys(f,'cursor,epoch,hz,names,quality,reference,samples,source,timestamp,unit')||
         typeof f.source!=='string'||! /^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(f.source)||typeof f.epoch!=='string'||!f.epoch||
         !Number.isInteger(f.hz)||f.hz<weights.minHz||f.hz<50||f.hz>1000||
         !Number.isInteger(batch)||batch<20||batch>1000||(f.hz*batch)%1000||
         f.unit!=='uV'||f.reference!==(weights.reference||'device')||
         !Array.isArray(f.names)||f.names.length!==names.length||names.length>8||
         names.some((n,i)=>n!==f.names[i])||
         !sameKeys(f.samples,[...names].sort().join(','))||
         !Number.isSafeInteger(f.cursor)||!Number.isFinite(f.timestamp)||
         now-f.timestamp>Math.min(1,timeout/1000)||f.timestamp-now>.2) {
        terminate('设备、点位、采样、来源或时效不匹配，本局结束，请重新授权');return;
      }
      const size=f.hz*batch/1000,id=JSON.stringify([f.source,f.epoch,f.hz,f.names,f.reference,f.unit]);
      if(binding!==null&&id!==binding){terminate('设备或授权来源已改变，本局结束，请重新授权');return;}
      if(f.cursor!== (cursor===null?size:cursor+size)||(stamp!==null&&f.timestamp<=stamp)){
        terminate('样本缺失、重放或倒序，本局结束，请重新授权');return;
      }
      binding=id;cursor=f.cursor;stamp=f.timestamp;
      // Quality rejection pauses only this same bound run; never discards binding.
      if(f.quality!=='valid'||names.some(n=>!Array.isArray(f.samples[n])||f.samples[n].length!==size||!f.samples[n].every(Number.isFinite))){
        pause('本次信号质量不足，等待新的有效窗口');watch();return;
      }
      watch();
      names.forEach((n,i)=>{const list=history[i];list.push(...f.samples[n]);if(list.length>f.hz)list.splice(0,list.length-f.hz);});
      if(history[0].length!==f.hz)return;
      let output;
      try{output=predict(history,f.hz);if(!Array.isArray(output)||!output.length||!output.every(Number.isFinite))throw Error();}
      catch{pause('计算拒识，等待新的有效窗口');watch();return;}
      const dt=last===null?0:f.timestamp-last;
      if(dt<0||dt>timeout/1000){terminate('计算窗口过期，本局结束，请重新授权');return;}
      scene.update(output,dt);last=f.timestamp;
      status.textContent=(f.source==='sdk'?'真实设备':f.source==='virtual'?'虚拟信号':f.source==='replay'?'公开回放':f.source)+' · '+f.hz+' Hz · '+history.length+' 通道';
    }catch{terminate('输入或作品处理异常，本局结束，请重新授权');}
  });
})();
