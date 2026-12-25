(()=>{
const button=document.querySelector('#settings')
const panel=document.createElement('div')
panel.innerHTML=`<div style="display:flex;justify-content:space-between;align-items:center"><strong>Omni Runtime · 设备设置</strong><button id="back">返回应用</button></div>
<p>第一次用？先选择虚拟设备体验。要连接自己的八导设备，请打开蓝牙，确认它没有被其他程序占用。</p>
<p id="policy"></p><button id="revoke">撤销真机读取权限</button>
<p><button id="demo">使用虚拟设备</button> <button id="scan">扫描蓝牙设备</button></p>
<select id="targets" aria-label="蓝牙设备" style="background:#192735;color:white;padding:12px;max-width:100%"><option value="">请选择全域八导设备</option></select>
<p><button id="device">连接并采集</button> <button id="stop">停止采集</button></p>
<p id="notice" role="status">等待选择设备</p>
<canvas width="700" height="380" id="scope" style="background:#0c151f;width:100%;height:auto"></canvas>
<p>仅前台采集，切到后台会停止。数据仅在本机处理，不自动保存脑电文件。</p>`
panel.style.cssText='position:fixed;inset:0;background:#13202e;color:#def1f7;z-index:200;padding:24px 18px;overflow:auto;line-height:1.7;font:15px/1.7 system-ui'
panel.hidden=true;document.body.append(panel)
const find=id=>panel.querySelector('#'+id)
for(const b of panel.querySelectorAll('button'))b.style.cssText='padding:11px 14px;border:1px solid #466071;background:#16463f;color:#ddfff5;border-radius:10px;font-size:15px'
const list=find('targets')
let granted=false,connecting=false
try{granted=localStorage.getItem('omni-consent')==='raw-v1'}catch{}
const status=t=>{find('notice').textContent=t}
let history=[]
function deliver(frame){
 if(frame&&frame.source!=='virtual'){
  if(frame.source!=='sdk'||!connecting)return
  if(!granted){
   granted=true
   try{localStorage.setItem('omni-consent','raw-v1')}catch{}
   policy()
  }
 }
 history=frame?history.concat(frame.rows).slice(-2*frame.hz):[]
 if(!panel.hidden||!frame){
  const c=find('scope'),g=c.getContext('2d')
  g.clearRect(0,0,c.width,c.height)
  for(let k=0;k<8;k++){
   const y=26+46*k
   g.fillStyle='#9cb1bd';g.font='16px system-ui';g.fillText('CH'+(k+1),8,y+6)
   if(history.length===0)continue
   const mean=history.reduce((v,r)=>v+r[k],0)/history.length
   g.strokeStyle=k%2?'#7bbefa':'#7ee8c6';g.beginPath()
   history.forEach((v,i)=>g.lineTo(690-(history.length-1-i)*635/(2*frame.hz),y-Math.max(-21,Math.min(21,(v[k]-mean)*.32))))
   g.stroke()
  }
  if(frame)status((frame.source==='sdk'?'蓝牙真机':'虚拟设备')+' · '+frame.hz+' Hz · '+frame.cursor+' 样本')
 }
 window.onOmniSamples(frame)
}
const rt=runtimeMobile(deliver,status,device=>{
 if(!Array.from(list.options).some(o=>o.value===device.id))list.add(new Option(device.name+' · '+device.id,device.id))
})
function policy(){
 find('policy').textContent=granted?'已允许本应用读取真机原始脑电。虚拟设备无需授权。':'虚拟设备无需授权。首次连接真机即允许本应用在本机读取本次和以后的原始脑电，可随时撤销。'
 find('device').textContent=granted?'连接并采集':'连接并允许读取'
 find('revoke').hidden=!granted
}
policy()
button.onclick=()=>panel.hidden=false
find('back').onclick=()=>panel.hidden=true
find('revoke').onclick=()=>{
 granted=false
 try{localStorage.removeItem('omni-consent')}catch{}
 if(connecting){connecting=false;rt.stop('真机读取已撤销')}
 policy()
}
find('demo').onclick=()=>{connecting=false;rt.simulate()}
find('scan').onclick=()=>{connecting=false;list.length=1;rt.scan()}
find('device').onclick=()=>{
 if(!list.value)return status('请先扫描并选择设备。')
 connecting=true
 rt.connect(list.value)
}
find('stop').onclick=()=>{connecting=false;rt.stop()}
window.pauseOmni=()=>{connecting=false;rt.stop('已暂停，请在设置中重新启动。')}
document.addEventListener('visibilitychange',()=>{if(document.hidden)window.pauseOmni()})
deliver(null)
})()
