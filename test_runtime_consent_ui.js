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
  const calls=[]
  let accepted=false
  const ctx={document,window:{},location:{search:'?app=fish',hash:'#fixture'},URLSearchParams,
    Option:class{constructor(text,value){Object.assign(this,{text,value})}},
    confirm:text=>{assert.match(text,/所有本机应用/);return accepted},
    AbortSignal,fetch:async(path,request)=>{
      calls.push(JSON.parse(request.body));return {ok:true,json:async()=>({})}
    }}
  const script=read('runtime_view.html').split('<script>')[1].split('</script>')[0]
  vm.runInNewContext(script.replace('draw();controls();poll()','draw();controls()'),ctx)
  const apps=['other','fish'].map((id,i)=>({id,name:i?'小鱼':'其他',status:'pending'}))
  ctx.update({apps,initial:'virtual'})
  assert.ok(!script.includes('/decision'))
  await get('start').onclick()
  assert.equal(calls[0].app,undefined)
  get('real').onclick()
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
