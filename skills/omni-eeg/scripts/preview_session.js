// Native adapters supply one authorized batch. Dual batches require synchronized windows.
function RelaxSession(plan,g,demand){
 const game=plan.schema==='omni.scene.v1'?CustomScene(plan):RelaxGame(plan.scene),n=plan.players
 let stamp=null,bound='',prev=[],armed=[],until=0,last=0,ended=false,dead=false,waiting=true
 function freeze(reason){
  waiting=true;painted=false;armed=[];until=0;game.cancel()
  return {reason}
 }
 function stop(reason){dead=true;return freeze(reason)}
 function feed(rows,start,now){
  if(dead||ended)return {reason:'本局已结束'}
  if(!Array.isArray(rows)||rows.length!==n)return stop('需要两台独立设备分别连接和校准')
  if(n===2){
   const [a,b]=rows
   if(!rows.every(x=>x&&typeof x.device==='string'&&x.device.trim()&&x.authorized===true&&Number.isFinite(x.window_end))||
      a.device===b.device||a.session===b.session||a.window_end!==b.window_end)
    return stop('需要两路独立且同步的设备会话')
  }
  // The Runtime can report its first status before the montage is bound.
  // Never bind this frame or advance the game until a complete window arrives.
  if(!bound&&n===1&&rows[0]?.schema==='omni.control.v1'&&
     ['sdk','brainflow','virtual'].includes(rows[0].source)&&
     ['unavailable','calibrating'].includes(rows[0].state))
   return freeze('正在校准，请保持稳定')
  if(rows.some(v=>!v||!['sdk','brainflow','virtual'].includes(v.source)||v.schema!=='omni.control.v1'||
     !Number.isInteger(v.hz)||v.hz<demand.minHz||v.hz>2000||JSON.stringify(v.positions)!==JSON.stringify(demand.names)||
     typeof v.session!=='string'||!v.session.trim()||!(typeof v.epoch==='string'&&v.epoch||Number.isInteger(v.epoch))||
     !Number.isInteger(v.generation)||!Number.isSafeInteger(v.event_id)||v.event_id<0))
    return stop('请核对信号来源、所需点位和采样率')
  const id=JSON.stringify(rows.map(v=>[v.device,v.session,v.source,v.hz,v.epoch,v.generation]))
  if(bound&&bound!==id)return stop('设备或校准已变化，请重新连接设备')
  bound=id
  if(now>=until)freeze()
  if(rows.some((v,i)=>v.event_id<prev[i]))return stop('事件顺序异常，请重新连接')
  const fresh=rows.every((v,i)=>v.event_id!==prev[i])
  prev=rows.map(v=>v.event_id)
  if(rows.some(v=>v.state==='calibrating'))return freeze('正在校准，请保持稳定')
  if(rows.some(v=>v.signal_quality!=='usable'||!Number.isFinite(v.value)||v.value<0||v.value>1||
    !['trigger','release','idle'].includes(v.state)||!Number.isFinite(v.remaining_ms)||v.remaining_ms<=now-start||v.remaining_ms>450))
   return freeze('信号不足，已暂停，请检查接触')
  if(!fresh)return {reason:waiting?'等待有效信号，请保持放松':painted?'运行中':'正在同步信号，请保持放松'}
  if(waiting&&!rows.every(v=>v.value<.58&&v.state!=='trigger'))return freeze('请先让信号回落')
  const clock=n===2?rows[0].window_end:now
  if(!waiting&&n===2&&(clock<=stamp||clock-stamp>450))return freeze('双路时间异常')
  const dt=waiting?0:(clock-stamp)/1000
  stamp=clock
  waiting=false;last=now;until=start+Math.min(...rows.map(v=>v.remaining_ms))
  const edges=rows.map((v,i)=>{
   if(v.value<.58)armed[i]=true
   if(armed[i]&&v.value>=.72&&v.state==='trigger'){armed[i]=false;return true}
   return false
  })
  // Integrate the preceding valid interval before applying the new edge.
  let result
  for(let left=dt;left>1e-8;left-=.025){
   result=game.step(g,Math.min(.025,left),previous,[])
   if(result.ending)break
  }
  previous=rows[0].value
  if(!result||!result.ending)result=game.step(g,0,previous,edges)
  if(dt>0)painted=true
  if(dt===0 && !result.ending && plan.schema==='omni.scene.v1')result.reason='正在同步信号，请保持放松'
  ended=!!result.ending
  return result
 }
 let previous=0,painted=false
 return {feed,freeze,closed:()=>dead||ended}
}
