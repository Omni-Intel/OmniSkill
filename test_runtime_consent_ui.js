// Run with node test_runtime_consent_ui.js. No browser, account or hardware.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict')
const read = name => fs.readFileSync(__dirname+'/skills/omni-eeg/scripts/'+name,'utf8')
function fixture(){
  const nodes = {}
  const element = () => ({
    style:{},classList:{toggle(){}},setAttribute(){},textContent:'',dataset:{},value:'',options:[],children:[],
    querySelector:selector=>get(selector.slice(1)),querySelectorAll:()=>[],
    append(...children){this.children.push(...children)},
    get childElementCount(){return this.children.length},
    replaceChildren(...items){this.children=items;this.options=items;this.value=items[0]?.value||''},
    add(o){this.options.push(o)},
    getContext(){return new Proxy({},{get:()=>()=>{}})}
  })
  const get = id => nodes[id] ||= element()
  return {get,document:{createElement:element,body:element(),getElementById:get,
    querySelector:selector=>get(selector.slice(1)),addEventListener(){}}}
}
async function desktop(){
  const {get,document}=fixture()
  const calls=[],choices=[]
  let accepted=false
  const ctx={document,window:{},location:{search:'?app=fish',hash:'#fixture'},URLSearchParams,
    Option:class{constructor(text,value){Object.assign(this,{text,value})}},
    confirm:text=>{assert.match(text,/应用必须单独申请读取/);return accepted},
    AbortSignal,fetch:async(path,request)=>{
      if(path==="/v1/selection"){choices.push(JSON.parse(request.body).source);return {ok:true,json:async()=>({})}}
      calls.push(JSON.parse(request.body));return {ok:true,json:async()=>({})}
    }}
  const script=read('runtime_view.html').split('<script>')[1].split('</script>')[0]
  vm.runInNewContext(script.replace('draw();controls();poll()','draw();controls()'),ctx)
  assert.match(read('runtime_view.html'),/id="loopPlayback" checked/)
  assert.ok(!read('runtime_view.html').includes('saveLayout'))
  const layout={epoch:'1',names:['CH1','CH2'],montage:{evidence:'fixed',sites:{O1:'CH2',O2:'CH1'}}}
  ctx.showLayout({source:'sdk'},layout)
  assert.deepEqual(get('layoutFields').children.map(c=>c.textContent),['CH1 · O2','CH2 · O1'])
  ctx.showLayout({source:'sdk'},{...layout,epoch:'2',montage:null})
  assert.match(get('layoutHelp').textContent,/未上报/)
  assert.ok(get('layoutFields').children.every(c=>c.textContent.endsWith('未上报')))
  const apps=['other','fish'].map((id,i)=>({id,name:i?'小鱼':'其他',status:'pending'}))
  ctx.update({apps,message:'请选择数据来源'})
  assert.ok(get('selectrow').hidden && get('virtualBox').hidden)
  await get('virtual').onclick()
  assert.deepEqual(choices,['virtual'])
  assert.equal(calls.length,0)
  assert.ok(!get('virtualBox').hidden && !get('selectrow').hidden)
  assert.ok(!script.includes('/decision'))
  await get('start').onclick()
  assert.equal(calls[0].app,undefined)
  await get('real').onclick()
  assert.deepEqual(choices,['virtual','real'])
  get('devices').value='fixture'
  get('devices').selectedOptions=[{text:'fixture'}]
  get('devices').onchange()
  assert.ok(!read('runtime_view.html').includes('id="reader"'))
  assert.equal(get('start').textContent,'连接并采集')
  await get('start').onclick()
  assert.equal(calls.length,1)
  accepted=true
  await get('start').onclick()
  assert.equal(calls[1].app,undefined)
  assert.equal(calls[1].confirm,true)
  assert.equal(calls[1].id,'fixture')
  ctx.update({impedanceSupported:true})
  assert.equal(get('ohms').hidden,false)
  assert.equal(get('contacts').children.length,8)
  ctx.confirm=()=>false
  await get('measure').onclick()
  assert.equal(calls.length,2)
  ctx.confirm=()=>true
  await get('measure').onclick()
  assert.deepEqual(calls[2],{id:'fixture',confirm:true})
  ctx.update({impedanceSupported:true,impedance:{state:'running',label:'mock',progress:2}})
  for(const id of ['measure','start','scan','quit'])assert.equal(get(id).disabled,true)
  const channels=Array.from({length:8},(_,k)=>k===5?{state:'clipped'}:{state:'measured',kohm:12.5})
  ctx.update({impedanceSupported:true,impedance:{state:'done',channels,threshold:300,label:'mock',finished:200,id:'new'}})
  assert.equal(get('contacts').children[5].children[0].textContent,'饱和')
  assert.match(get('contacts').children[0].children[0].textContent,/12.5 kΩ/)
  assert.equal(get('devices').value,'new')
  assert.equal(get('start').disabled,false)
  get('kind').value='cyton'
  get('kind').onchange()
  assert.equal(get('ohms').hidden,true)
  get('virtual').onclick()
  assert.equal(get('ohms').hidden,true)
}
function mobile(){
  const storage=new Map()
  const localStorage={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}
  function launch(){
    const {get,document}=fixture()
    let emit,last
    const ctx={document,localStorage,window:{onOmniSamples:f=>last=f},runtimeMobile:f=>{
      emit=f;return {simulate:()=>f({source:'virtual',rows:[],hz:250}),connect:()=>f(null),stop:()=>f(null)}
    }}
    vm.runInNewContext(read('mobile/mobile-settings.js'),ctx)
    get('targets').value='fixture'
    return {get,sample:()=>emit({source:'sdk',rows:[[1]],hz:250}),last:()=>last}
  }
  const a=launch()
  a.get('demo').onclick()
  assert.equal(a.last().source,'virtual')
  a.get('device').onclick()
  assert.equal(storage.size,0)
  a.get('stop').onclick()
  a.sample()
  assert.equal(storage.size,0)
  a.get('device').onclick()
  a.sample()
  assert.equal(storage.size,0)
  assert.equal(a.last().source,"sdk")
  const b=launch()
  assert.ok(!read('mobile/mobile-settings.js').includes('omni-consent'))
  b.get('device').onclick()
  b.get('stop').onclick()
  b.sample()
  assert.equal(b.last(),null)
  assert.equal(storage.size,0)
  b.get('demo').onclick()
  assert.equal(b.last().source,'virtual')
}
desktop().then(()=>{mobile();console.log('Desktop and mobile consent UI checks passed')})
