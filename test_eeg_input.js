const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict')
const ctx={document:{createElement:()=>({items:[],add(){},append(x){this.items.push(x)},replaceChildren(){this.items=[]}})},Option:class{}}
vm.runInNewContext(fs.readFileSync(__dirname+'/skills/omni-eeg/scripts/mobile/mobile-input.js','utf8'),ctx)
let form
const frames=[],spec={regions:[{sites:['O1','O2']}],min_hz:250}
const push=ctx.omniInput(spec,{prepend:x=>form=x},x=>frames.push(x),()=>{})
const frame={source:'sdk',hz:250,names:['CH1','CH2','CH3'],rows:[[10,20,30]]}
push(frame)
assert.equal(frames.at(-1),null)
assert.equal(form.items.length,0)
const mapped=sites=>({...frame,montage:{evidence:'fixed',sites}})
push(mapped({O1:'CH3',O2:'CH3'}))
assert.equal(frames.at(-1),null)
push(mapped({O1:'CH3',O2:'CH1'}))
assert.equal(JSON.stringify(frames.at(-1).rows),'[[30,10]]')
push({...mapped({O1:'CH3',O2:'CH1'}),source:'virtual'})
assert.equal(frames.at(-1),null)
push({...frame,source:'virtual',montage:{evidence:'synthetic',sites:{O1:'CH1',O2:'CH2'}}})
assert.equal(JSON.stringify(frames.at(-1).rows),'[[10,20]]')
push({...frame,source:'virtual'})
assert.equal(frames.at(-1),null)
push(null);push(frame)
assert.equal(frames.at(-1),null)
console.log('Mobile channel mapping passed')
