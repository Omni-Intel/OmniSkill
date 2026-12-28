// Embedded Omni Runtime. The only app-facing data is a validated batch of eight μV columns.
function runtimeMobile(consume, status, display){
 let active='', timer, started=0, latest=0, counter=0, tick=0, gain, seq, rate, previousTime
 let stream=[], expected=0, session, pending=new Map(), ackAt=0, watchdog
 const notify=(type,data='')=>{
   if(window.webkit?.messageHandlers?.omni)window.webkit.messageHandlers.omni.postMessage({type,data})
   else if(window.OmniNative)window.OmniNative.send(type,data)
   else if(type!=='stop')status('请用安装的手机应用连接蓝牙。')
 }
 const send=arr=>notify('write',btoa(String.fromCharCode(...arr)))
 const u16=(b,n)=>b[n]+256*b[n+1],u32=(b,n)=>u16(b,n)+65536*u16(b,n+2)
 const adc=(b,n)=>((b[n]<<24)|(b[n+1]<<16)|(b[n+2]<<8))>>8
 function crc(b){
  let c=65535
  for(const x of b){c^=x<<8;for(let i=0;i<8;i++)c=((c<<1)^((c&32768)?4129:0))&65535}
  return c
 }
 function checked(b){return crc(b.slice(0,-2))===u16(b,b.length-2)}
 function feedback(kind,a,b){
  const out=[186,67,1,kind]
  for(const v of [session,a,b])for(let i=0;i<4;i++)out.push((v>>>(8*i))&255)
  const c=crc(out);send([...out,c&255,c>>8])
 }
 function reset(){
  counter=0;seq=rate=previousTime=null
  consume(null)
 }
 function stop(reason='采集已停止'){
  clearInterval(timer);clearInterval(watchdog)
  active='';gain=null;session=null;expected=0;pending.clear();stream=[];notify('stop')
  reset();status(reason)
 }
 function deliver(rows){
  if(!rows.length||!rate||!active)return
  latest=Date.now()
  const start=counter;counter+=rows.length
  const montage=active==='virtual'?{evidence:'synthetic',reference:null,
   sites:{Fp1:'CH1',Fp2:'CH2',C3:'CH3',C4:'CH4',P3:'CH5',P4:'CH6',O1:'CH7',O2:'CH8'}}:undefined
  consume({schema:'omni.eeg.v1',source:active,montage,hz:rate,unit:'uV',rows,start,cursor:counter,names:Array.from({length:8},(_,i)=>'CH'+(i+1))})
 }
 function simulate(){
  stop();active='virtual';rate=250;tick=0;started=Date.now();status('虚拟八导 · 250 Hz')
  timer=setInterval(()=>{
   const rows=[]
   for(let j=0;j<25;j++){
    const t=(tick++)/250,a=10+6*Math.sin(.55*t)
    rows.push(Array.from({length:8},(_,i)=>a*Math.sin(20*Math.PI*t+i)+(20-a)*Math.sin(40*Math.PI*t+i)+3*(Math.random()-.5)))
   }
   deliver(rows)
  },100)
 }
 function decode(b,v,n,values=0){
  let pos=0,record,items=[]
  for(let i=0;i<n;i++){
   if(v===5&&i){
    if(pos+3>b.length)throw Error('压缩帧不完整')
    const residual=b[pos++]<<24>>24
    record={...record,seq:(record.seq+1)>>>0,time:(record.time+(4000>>((values>>4)&3))+residual)>>>0,raw:[...record.raw]}
    let widths=u16(b,pos);pos+=2
    for(let c=0;c<8;c++){
     const w=widths&3;widths>>=2
     if(pos+w>b.length)throw Error('压缩样本不完整')
     if(w===3)record.raw[c]=adc(b,pos)
     if(w===2)record.raw[c]+=u16(b,pos)<<16>>16
     if(w===1)record.raw[c]+=b[pos]<<24>>24
     if(Math.abs(record.raw[c]+.5)>8388607.5)throw Error('采样值超出范围')
     pos+=w
    }
   }else{
    const full=v===1, size=full?48:36
    const r=b.slice(pos,pos+size);pos+=size
    if(r.length!==size)throw Error('缺少样本')
    if(full){
     if(!checked(r)||r[0]!==165||r[1]!==90||r[2]!==1)throw Error('数据校验失败')
     if(r[3]!==1)continue
    }
    const offset=full?4:0
    record={seq:u32(r,offset),time:u32(r,offset+4),valid:(r[full?15:35]&3)===3,raw:Array.from({length:8},(_,c)=>adc(r,(full?16:11)+c*3))}
   }
   items.push(record)
  }
  if(pos!==b.length)throw Error('帧长度不匹配')
  return items
 }
 function frames(items){
  let rows=[]
  for(const x of items){
   if(!x.valid||seq!==null&&((seq+1)>>>0)!==x.seq){
    reset();rows=[];if(!x.valid)continue
   }
   if(previousTime!==null&&!rate){
    const us=(x.time-previousTime)>>>0
    const found=[250,500,1000].find(h=>Math.abs(us-1e6/h)<.2*1e6/h)
    if(found)rate=found
   }
   seq=x.seq;previousTime=x.time
   if(rate)rows.push(x.raw.map((v,k)=>v*4500000/(gain[k]*8388607)))
  }
  deliver(rows)
 }
 function packet(b){
  const v=b[2],flags=b[3],id=u32(b,4),block=u32(b,8),n=b[16],gap=!!(flags&4)
  if(session!==id){session=id;expected=0;pending.clear();reset()}
  if(block<expected){feedback(1,expected-1,0);return}
  if(![1,2,5].includes(v)||n>11||(!gap&&!n)||pending.size>128)throw Error('当前固件或传输状态不支持，请重新连接')
  if(v===5&&!gap&&((flags&~49)||b[17]||u32(b,20)!==u32(b,12)))throw Error('压缩帧头异常')
  const decoded=gap?null:decode(b.slice(20,-2),v,n,flags)
  pending.set(block,decoded)
  if(block>expected){feedback(2,expected,block-1);return}
  while(pending.has(expected)){
   const items=pending.get(expected)
   if(items)frames(items);else reset()
   pending.delete(expected++)
  }
  if(Date.now()-ackAt>60||expected===1){feedback(1,expected-1,0);ackAt=Date.now()}
 }
 function input(kind,data){
  if(kind==='device'){display(data);return}
  if(kind==='notice'){status(data);return}
  if(kind==='error'){stop(data);return}
  if(active!=='sdk')return
  if(kind==='ready'){send([99]);status('正在核对设备通道配置…');return}
  const b=Array.from(atob(data),x=>x.charCodeAt(0))
  if(kind==='config'){
   if(b[0]!==188||b[1]!==67||gain)return
   if(b.length!==18||b[2]!==1||b.reduce((r,x)=>r^x,0)!==0||b[5]!==255||b[16]!==1||
       !b.slice(8,16).every(x=>[1,2,4,6,8,12,24].includes(x))){stop('请核对固件及八导增益配置');return}
   gain=b.slice(8,16);send([98]);status('八导已连接，等待样本…');return
  }
  if(kind!=='data'||!gain)return
  stream.push(...b)
  try{
   while(stream.length>=2){
    const raw=stream[0]===165&&stream[1]===90
    if(!raw&&(stream[0]!==177||stream[1]!==75)){stream.shift();continue}
    if(stream.length<20)return
    const len=raw?48:22+u16(stream,18)
    if(len>512)throw Error('无法识别当前数据格式')
    if(stream.length<len)return
    const one=stream.splice(0,len)
    if(!checked(one)){reset();if(session!==null&&!raw)feedback(2,expected,expected);continue}
    if(raw)frames(decode(one,1,1));else packet(one)
   }
  }catch(e){stop(e.message)}
 }
 function connect(id){
  stop();active='sdk';latest=0;started=Date.now();status('连接中…');notify('connect',id)
  watchdog=setInterval(()=>{
   if(latest&&Date.now()-latest>1500){reset();status('信号已中断')}
   if(Date.now()-(latest||started)>(latest?8000:20000))stop('设备未返回有效数据，请检查型号和连接。')
  },500)
 }
 window.omniEvent=input
 return {simulate,connect,stop,scan(){stop('扫描中…');notify('scan')}}
}
