/* Optional generic guard for trusted native omni.multi-frame.v1.
 * Native host owns mapping and independent authorization. Author owns models and result UI.
 * Never collect, synthesize, persist or duplicate either player's raw data. */
function createOmniMultiStream({playerInputs,onFrame,onPause,onStop}) {
  const keys=(x,s)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join(',')===s;
  const ident=x=>typeof x==='string'&&x.trim().length>0&&x.length<=128;
  if(!Array.isArray(playerInputs)||playerInputs.length<2||playerInputs.length>8||
     ![onFrame,onPause,onStop].every(x=>typeof x==='function'))throw Error('Invalid multi input contract');
  const ids=playerInputs.map(x=>x.roleId);
  if(new Set(ids).size!==ids.length||!ids.every(ident))throw Error('Invalid role IDs');
  const specs=playerInputs.map(x=>x.input),batch=specs[0]?.batchMs;
  if(!Number.isInteger(batch)||batch<20||batch>1000||
     specs.some(s=>!s||s.kind!=='sites'||!Array.isArray(s.names)||!s.names.length||s.names.length>8||
                  new Set(s.names).size!==s.names.length||!s.names.every(n=>ident(n)&&!/^[Cc][Hh][0-9]+$/.test(n))||
                  !Number.isInteger(s.minHz)||s.minHz<50||s.minHz>1000||
                  s.batchMs!==batch||s.unit!=='uV'||s.quality!=='valid'||!ident(s.reference)))
    throw Error('Current host cannot authorize this input declaration');
  const ttl=Math.max(450,batch*2),tracks=ids.map(()=>({binding:null,cursor:null,stamp:null}));
  let serial=0,closed=false,timer=null;
  function stop(reason='授权已结束，请双方重新授权'){if(closed)return;closed=true;clearTimeout(timer);onStop(reason);}
  function watch(){clearTimeout(timer);timer=setTimeout(()=>stop('任一路断流，整局结束'),ttl);}
  window.addEventListener('omni:stop',()=>stop());
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop('已切到后台，整局结束');});
  window.addEventListener('omni:multi-frame', e=>{
    if(closed||document.hidden)return;
    try{
      const p=e.detail,now=Date.now()/1000;
      if(!keys(p,'cursor,roles,schema,timestamp')||p.schema!=='omni.multi-frame.v1'||p.cursor!==serial+1||
         !Number.isFinite(p.timestamp)||!Array.isArray(p.roles)||p.roles.length!==ids.length||
         p.roles.some((r,i)=>!keys(r,'frame,roleId,sessionId,sourceId')||r.roleId!==ids[i]||!ident(r.sourceId)||!ident(r.sessionId))||
         new Set(p.roles.map(r=>r.sourceId)).size!==ids.length||new Set(p.roles.map(r=>r.sessionId)).size!==ids.length) throw Error('角色、来源或授权不独立');
      const mapped=p.roles.map((r,i)=>{
        const f=r.frame,s=specs[i],t=tracks[i];
        if(!keys(f,'cursor,epoch,hz,names,quality,reference,samples,source,timestamp,unit')||
           typeof f.source!=='string'||! /^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(f.source)||!ident(f.epoch)||!Number.isInteger(f.hz)||f.hz<s.minHz||f.hz>1000||
           f.hz*batch%1000||f.unit!==s.unit||f.reference!==s.reference||
           !Array.isArray(f.names)||f.names.length!==s.names.length||s.names.some((n,j)=>n!==f.names[j])||
           !keys(f.samples,[...s.names].sort().join(','))||
           !Number.isSafeInteger(f.cursor)||!Number.isFinite(f.timestamp)||
           now-f.timestamp>Math.min(1,ttl/1000)||f.timestamp-now>.2)throw Error('设备、点位、来源或采样不符');
        const size=f.hz*batch/1000,id=JSON.stringify([r.sourceId,r.sessionId,f.source,f.epoch,f.hz,f.names,f.reference]);
        if(t.binding!==null&&id!==t.binding)throw Error('身份变化');
        if(f.cursor!==(t.cursor===null?size:t.cursor+size)||(t.stamp!==null&&f.timestamp<=t.stamp))throw Error('断流或倒序');
        return {r,f,id,size,valid:f.quality==='valid'&&s.names.every(n=>Array.isArray(f.samples[n])&&f.samples[n].length===size&&f.samples[n].every(Number.isFinite))};
      });
      const times=mapped.map(x=>x.f.timestamp);
      if(Math.abs(p.timestamp-Math.min(...times))>1e-6||Math.max(...times)-Math.min(...times)>batch/2000+1e-6)throw Error('采样窗口不同步');
      serial=p.cursor;mapped.forEach((x,i)=>Object.assign(tracks[i],{binding:x.id,cursor:x.f.cursor,stamp:x.f.timestamp}));watch();
      if(mapped.some(x=>!x.valid)){onPause('同一授权身份的一方信号质量不足，暂停双方');return;}
      onFrame(p);
    }catch(err){stop((err.message||'多路输入异常')+'，整局结束，请双方重新授权');}
  });
  return {stop};
}
if(typeof module!=='undefined')module.exports=createOmniMultiStream;
