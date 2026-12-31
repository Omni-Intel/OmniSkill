// Offline DOM fixture. No device, navigation, or browser action.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict')
const html = fs.readFileSync(__dirname+'/skills/omni-eeg/scripts/device_picker.html','utf8')
const js = html.split('<script>')[1].split('</script>')[0].split('const controls=')[0]
const elements = {}
function element(){
  return {append(){}, setAttribute(){}, replaceChildren(){this.rows=[]},
    insertRow(){const cells=[];this.rows.push(cells);return {insertCell(){const cell={};cells.push(cell);return cell}}}}
}
const ctx=vm.createContext({document:{createElement:element,getElementById:id=>elements[id]??=element()}})
vm.runInContext(js,ctx)
for(const source of ['sdk','virtual','replay']){
  for(const count of [8,64]){
    const channels=Array.from({length:count},(_,i)=>({name:'CH'+(i+1),site:i===6?'O1':i===7?'O2':'X'+i,valid:true,quality:'良好'}))
    const device={id:'test',source,label:'fixture',channels,hz:500}
    ctx.data={requirement:{sites:['O1','O2'].map(site=>({site,required:true})),minHz:500},active:[],devices:[device]}
    const render=()=>vm.runInContext("view=data;chosen='test';render()",ctx)
    render()
    assert.match(elements.required.textContent,/声明.*CH7 → O1、CH8 → O2.*500 Hz/)
    assert.equal(elements.rows.rows.length,count)
    for(let i=0;i<count;i++)assert.equal(elements.rows.rows[i][0].textContent,channels[i].name)
    const actual=channels.map(r=>({...r}))
    actual[6].site='O2';actual[7].site='O1'
    ctx.data.current={...device,channels:actual,unit:'uV',confirmed:true,connected:true,ready:true}
    render()
    assert.match(elements.required.textContent,/实测.*CH8 → O1、CH7 → O2/)
    assert.match(elements.info.textContent,/单位 uV/)
    for(const unit of ['mV','µV','μV','',undefined]){
      ctx.data.current.unit=unit
      render()
      assert.match(elements.match.textContent,/信号单位.*需要 uV/)
      assert.doesNotMatch(elements.next.textContent,/已连接/)
    }
    ctx.data.current.unit='uV'
    ctx.data.current.hz=250;actual[7].site=null;ctx.data.current.ready=false
    render()
    assert.match(elements.match.textContent,/缺少 O1.*采样率不足/)
  }
}
console.log('PASS offline HTML mapping: SDK, virtual, replay fixtures, 8/64, reordered, missing and rate')
