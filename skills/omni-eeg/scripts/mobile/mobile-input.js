// Accept only the source's current layout. Never reuse a previous connection's wiring.
function omniInput(spec, panel, consume, status) {
 const sites = spec.regions.flatMap(group => group.sites)
 const info = document.createElement('p')
 panel.prepend(info)
 let key = ''
 function reset(message='') {
  key = ''
  info.textContent = message
  consume(null)
  if(message)status(message)
 }
 return frame => {
  if(!frame)return reset()
  if(!Number.isFinite(frame.hz)||frame.hz<spec.min_hz||new Set(frame.names).size!==frame.names.length||frame.stale)
   return reset('采样率不足、通道重复或数据过期')
  if(!sites.length&&!spec.reference)return consume(frame)
  const layout=frame.montage
  const evidence=frame.source==='virtual'?'synthetic':frame.source==='sdk'?'fixed':null
  if(!evidence||layout?.evidence!==evidence||!layout.sites)return reset('等待设备上报电极位置')
  const columns=Object.values(layout.sites)
  const names=sites.length?sites.map(s=>layout.sites[s]):frame.names
  if(new Set(columns).size!==columns.length||[...columns,...names].some(n=>!frame.names.includes(n)))
   return reset('设备位置缺失或重复')
  if(spec.reference&&layout.reference!==spec.reference)return reset('参考方式不匹配')
  const next=JSON.stringify([frame.source,frame.session_id,frame.epoch,frame.names,frame.hz,layout])
  if(key!==next||frame.gap)reset()
  key=next
  const indices=names.map(n=>frame.names.indexOf(n))
  const rows=frame.rows.map(row=>indices.map(i=>row[i]))
  if(rows.some(row=>row.some(x=>!Number.isFinite(x))))return reset('通道数据无效')
  info.textContent=(evidence==='synthetic'?'模拟位置':'设备上报')+' · '+sites.map((s,i)=>names[i]+' '+s).join(' / ')
  consume({...frame,rows,names:names.slice(),positions:sites.slice()})
 }
}
