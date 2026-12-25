const fs=require('node:fs'),assert=require('node:assert/strict')
const html=fs.readFileSync(__dirname+'/skills/omni-eeg/scripts/runtime_view.html','utf8')
const script=html.split('<script>')[1].split('</script>')[0]
new Function(script)
const {guiChannel,autoRange,channelTrace}=new Function(script.slice(script.indexOf('function guiChannel'),script.indexOf('function draw()'))+';return {guiChannel,autoRange,channelTrace}')()
for(const hz of [250,500,1000]){
 const tone=(i,f)=>Math.sin(2*Math.PI*f*i/hz)
 const x=Array.from({length:5*hz},(_,i)=>30000+700*tone(i,50)+15*tone(i,10)+100*Math.cos(2*Math.PI*i*100/hz))
 const copy=x.slice(),run=guiChannel(hz),filtered=x.map(v=>run(v)[0])
 const trace=channelTrace(x,hz,true,filtered,200,{})
 assert(trace.mains&&!trace.rail)
 const rms=Math.sqrt(filtered.slice(-hz).reduce((s,v)=>s+v*v,0)/hz)
 assert(Math.abs(rms-15/Math.sqrt(2))<.1)
 assert.deepEqual(copy,x)
 x[0]=187500
 assert(channelTrace(x,hz,true,filtered,0,{}).rail)
 assert(!channelTrace(x,hz,false,null,0,{}).rail)
}
const axis={}
assert.equal(autoRange(axis,110,0),200)
assert.equal(autoRange(axis,10,1),200)
assert.equal(autoRange(axis,10,2001),20)
if(process.argv[2]){
 let last,run,count=0,worst=0
 for(const line of fs.readFileSync(process.argv[2],'utf8').trim().split('\n')){
  const [hz,x,y,dc]=line.split(' ').map(Number)
  if(last!==hz){last=hz;run=guiChannel(hz)}
  const [a,b]=run(x)
  worst=Math.max(worst,Math.abs(a-Math.fround(y)),Math.abs(b-Math.fround(dc)))
  count++
 }
 console.log({count,worst})
 assert(count===17500&&worst<.001)
}
