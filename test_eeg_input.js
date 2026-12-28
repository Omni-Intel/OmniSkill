const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict')
const ctx={document:{createElement:()=>({items:[],add(){},append(x){this.items.push(x)},replaceChildren(){this.items=[]}})},Option:class{}}
vm.runInNewContext(fs.readFileSync(__dirname+'/skills/omni-eeg/scripts/mobile/mobile-input.js','utf8'),ctx)
let form
const frames=[],spec={regions:[{sites:['O1','O2']}],min_hz:250}
const push=ctx.omniInput(spec,{prepend:x=>form=x},x=>frames.push(x),()=>{})
const frame={source:'sdk',hz:250,names:['CH1','CH2','CH3'],rows:[[10,20,30]]}
push(frame)
assert.equal(frames.at(-1),null)
const [,a,b,save]=form.items
a.items[0].value=b.items[0].value='CH3'
save.onclick();push(frame)
assert.equal(frames.at(-1),null)
b.items[0].value='CH1'
save.onclick();push(frame)
assert.equal(JSON.stringify(frames.at(-1).rows),'[[30,10]]')
push({...frame,source:'virtual'})
assert.equal(frames.at(-1),null)
push(null);push(frame)
assert.equal(frames.at(-1),null)
console.log('Mobile channel mapping passed')
