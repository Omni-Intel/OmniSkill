// Numeric interpreter only. No DOM, host callbacks, property lookups or dynamic code.
function CustomScene(p){
 function check(ok){if(!ok)throw Error('无效场景')}
 const color=c=>typeof c==='string'&&/^#[0-9a-fA-F]{6}$/.test(c)
 check(p.schema==='omni.scene.v1'&&p.players===1&&color(p.background)&&Array.isArray(p.state)&&p.state.length<=32&&Array.isArray(p.layers)&&p.layers.length&&p.layers.length<=96)
 check(Object.keys(p).sort().join()==='background,finish,layers,players,protocol,schema,score,state')
 check(JSON.stringify(p.protocol)==='["omni.ready.v1","omni.frame.v1","omni.finish.v1"]')
 let budget=2048,t=0,slots=p.state.map(()=>0),frame
 function compile(x,d=0){
  check(--budget>=0&&d<=16)
  if(Number.isFinite(x)&&Math.abs(x)<=1e6)return ()=>x
  if(typeof x==='string'){
   const index=['dt','time','value','edge'].indexOf(x)
   if(index>=0)return ()=>frame[index]
   check(/^s(0|[1-9][0-9]?)$/.test(x)&&Number(x.slice(1))<slots.length)
   return ()=>slots[Number(x.slice(1))]
  }
  check(Array.isArray(x)&&x.length>=2&&x.length<=4)
  const ops=[
   ['sin','cos','abs','floor'],['+','-','*','/','%','>','<','>=','<=','==','min','max'],['select']
  ]
  check(ops[x.length-2].includes(x[0]))
  const args=x.slice(1).map(child=>compile(child,d+1))
  return ()=>{
   const a=args[0](),b=args[1]?args[1]():0
   let r=0
   switch(x[0]){
    case 'select':return a?b:args[2]()
    case '+':r=a+b;break
    case '-':r=a-b;break
    case '*':r=a*b;break
    case '/':r=b?a/b:0;break
    case '%':r=b?a%b:0;break
    case '>':return +(a>b)
    case '<':return +(a<b)
    case '>=':return +(a>=b)
    case '<=':return +(a<=b)
    case '==':return +(a===b)
    case 'sin':return Math.sin(a)
    case 'cos':return Math.cos(a)
    case 'abs':return Math.abs(a)
    case 'floor':return Math.floor(a)
    case 'min':return Math.min(a,b)
    case 'max':return Math.max(a,b)
   }
   return Number.isFinite(r)?Math.max(-1e6,Math.min(1e6,r)):0
  }
 }
 const updates=p.state.map(x=>compile(x)),score=compile(p.score),finish=compile(p.finish)
 const layers=p.layers.map(l=>{
  check(Array.isArray(l)&&l.length===7&&['circle','rect','text'].includes(l[0])&&color(l[1])&&typeof l[2]==='string'&&l[2].length<=60&&!/[<>\x00-\x1f]|:\/\//.test(l[2]))
  return [l[0],l[1],l[2],...l.slice(3).map(x=>compile(x))]
 })
 function step(g,dt,value,edges){
  t+=dt;frame=[dt,t,value,+!!edges[0]]
  if(dt||edges[0])slots=updates.map(f=>f())
  const points=Math.max(0,Math.floor(score()))
  // A zero-duration edge updates state only. Never paint it as a paused frame.
  if(dt===0)return {points,time:t,ending:finish()?'已完成':t>=1800?'达到时限':''}
  g.save();g.scale(g.canvas.width/340,g.canvas.height/200)
  g.fillStyle=p.background;g.fillRect(0,0,340,200)
  for(const [shape,ink,label,x,y,w,h] of layers){
   g.fillStyle=ink
   const X=x(),Y=y(),W=Math.max(0,Math.min(680,w())),H=Math.max(0,Math.min(400,h()))
   if(Math.abs(X)>1024||Math.abs(Y)>1024)continue
   if(shape==='rect')g.fillRect(X,Y,W,H)
   if(shape==='circle'){g.beginPath();g.arc(X,Y,W,0,Math.PI*2);g.fill()}
   if(shape==='text'&&W>0&&H>0){g.textAlign='center';g.font=Math.min(40,Math.max(8,H))+'px sans-serif';g.fillText(label.replace(/\{score\}/g,String(points)),X,Y,Math.max(1,W))}
  }
  g.restore()
  return {points,time:t,ending:finish()?'已完成':t>=1800?'达到时限':''}
 }
 return {step,cancel(){}}
}
