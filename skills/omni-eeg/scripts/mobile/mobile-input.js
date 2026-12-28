// The export step embeds a validated declaration. Keep wiring only for this stream.
function omniInput(spec, panel, consume, status) {
 const sites = spec.regions.flatMap(group => group.sites)
 const form = document.createElement('div')
 panel.prepend(form)
 let key = '', confirmed = null, revision = 0
 function reset() {
  confirmed = null
  revision++
  key = ''
  form.replaceChildren()
  consume(null)
 }
 function configure(frame) {
  reset()
  const version = revision, columns = frame.names.slice()
  key = JSON.stringify([frame.source,frame.hz,frame.names])
  const info = document.createElement('p')
  info.textContent = frame.source === 'virtual' ? '模拟位置仅供测试' : '按本次接线选择采集位置，换线后重新确认'
  form.append(info)
  const inputs = sites.map(site => {
   const label = document.createElement('label'), input = document.createElement('select')
   label.textContent = site+' '
   input.add(new Option('请选择',''))
   for(const name of frame.names)input.add(new Option(name,name))
   label.append(input)
   form.append(label)
   return input
  })
  const reference = document.createElement('input')
  reference.placeholder = '填写实际参考方式'
  if(spec.reference)form.append(reference)
  const save = document.createElement('button')
  save.textContent = '确认本次映射'
  form.append(save)
  form.onchange = () => { confirmed = null; consume(null) }
  save.onclick = () => {
   if(version !== revision)return
   confirmed = null
   consume(null)
   const names = inputs.map(input => input.value)
   if(names.includes('') || new Set(names).size !== names.length){
    info.textContent = '请为每个位置选择不同的通道'
    return
   }
   if(spec.reference && reference.value.trim() !== spec.reference){
    info.textContent = '参考方式不匹配'
    return
   }
   confirmed = names.length ? names : columns
   info.textContent = (frame.source === 'virtual' ? '模拟位置' : '已确认')+' · '+confirmed.join(' / ')
  }
 }
 return frame => {
  if(!frame)return reset()
  if(frame.hz < spec.min_hz || new Set(frame.names).size !== frame.names.length || frame.stale){
   reset();status('采样率不足、通道重复或数据过期');return
  }
  if(!sites.length && !spec.reference)return consume(frame)
  if(key !== JSON.stringify([frame.source,frame.hz,frame.names]))configure(frame)
  if(!confirmed){status('请在设置中确认电极位置与参考方式');return}
  const indices = confirmed.map(name => frame.names.indexOf(name))
  const rows = frame.rows.map(row => indices.map(i => row[i]))
  if(rows.some(row => row.some(x => !Number.isFinite(x)))){consume(null);status('通道数据无效');return}
  const montage = {sites:Object.fromEntries(sites.map((s,i)=>[s,confirmed[i]])),
   reference:spec.reference,evidence:frame.source==='virtual'?'synthetic':'confirmed'}
  consume({...frame,rows,names:confirmed.slice(),positions:sites.slice(),montage})
 }
}
