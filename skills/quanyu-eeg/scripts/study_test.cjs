// Exercise the shipped UI in a clean account. Never use production records.
const fs=require('fs'),path=require('path'),os=require('os'),cp=require('child_process'),assert=require('assert/strict')
let chromium
for(const folder of [__dirname,path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]){
 try{chromium=require(require.resolve('playwright',{paths:[folder]})).chromium;break}catch{}
}
if(!chromium){console.error('找不到 Playwright。可让 Codex 用内置浏览器逐步测试，或确认后安装浏览器测试依赖。');process.exit(2)}
const home=fs.mkdtempSync(path.join(os.tmpdir(),'qy-week-')),env={...process.env,HOME:home,CODEX_HOME:path.join(home,'.codex')},brain=path.join(__dirname,'brain')
const folder=path.join(home,'.quanyu-eeg/agent')
let server,browser,page,url,file
function serverURL(){
 server=cp.spawn('/usr/bin/python3',['-I','-B',brain,'study','open','--no-open'],{env,stdio:['ignore','pipe','inherit']})
 return new Promise((ok,fail)=>{server.once('exit',()=>fail(Error('启动失败')));server.stdout.once('data',d=>ok(d.toString().trim()))})
}
const click=t=>page.getByRole('button',{name:t}).first().click()
const see=t=>page.getByText(t,{exact:false}).first().waitFor()
const read=()=>JSON.parse(fs.readFileSync(file))
function dayBack(){
 const p=read()
 function shift(t){let d=new Date(t);d.setDate(d.getDate()-1);return d}
 p.study=shift(new Date(p.study+'T12:00:00')).toLocaleDateString('sv-SE')
 for(const r of p.rows)r.measured=Math.floor(shift(r.measured*1000)/1000)
 fs.writeFileSync(file,JSON.stringify(p))
}
async function resume(){
 await page.goto(url);await click('继续实验')
}
async function run(){
 const chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
 url=await serverURL()
 assert.equal((await fetch(url.split('#')[0]+'step',{method:'POST',body:'{}'})).status,403)
 browser=await chromium.launch({headless:true,...(fs.existsSync(chrome)?{executablePath:chrome}:{})})
 page=await browser.newPage({viewport:{width:390,height:844}})
 page.setDefaultTimeout(30000)
 const errors=[];page.on('pageerror',e=>errors.push(e))
 await page.goto(url);await click('新建七天实验');await see('开始模拟')
 file=path.join(folder,fs.readdirSync(folder).find(x=>x.startsWith('lab-demo-')))
 for(let day=1;day<=7;day++){
  if(day>1){dayBack();await page.reload();await click('继续实验');await see('开始模拟')}
  for(let round=1;round<=2;round++){
   await click('开始模拟');await see('核对评分')
   if(day===2&&round===1){
     server.kill();url=await serverURL();await resume();await see('核对评分')
     console.log('PASS process restart at pending round')
   }
   if(day===3&&round===1){
     await click('核对评分');await see('请填')
     page.once('dialog',dialog=>dialog.accept());await click('重做本轮');await click('开始模拟');await see('核对评分')
   }
   await page.fill('#rating',read().pending.side==='A'?'4':'2')
   await page.fill('#count',String(day+round))
   await click('核对评分');await click('确认保存')
   await see(round===1?'开始模拟':day===7?'检查训练数据':'刷新进度')
  }
  assert.equal(read().rows.length,day*2)
  assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true)
  console.log('PASS day',day,await page.locator('#stage').innerText())
 }
 await click('检查训练数据');await click('取消训练');await see('已取消')
 await click('检查训练数据');await see('继续训练')
 await page.reload();await click('继续实验');await click('继续训练')
 await see('仅在本机模拟部署');await click('仅在本机模拟部署');await click('回放验证');await see('调用成功')
 assert.equal(read().model.tests,10)
 await page.locator('summary').click();await see('没找到设备')
 assert.deepEqual(errors,[])
 console.log('PASS review, cancel, restart, fit, local deploy, replay, help',await page.locator('#body').innerText())
 if(process.argv[2])await page.screenshot({path:process.argv[2],fullPage:true})
}
run().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{server?.kill();await browser?.close();fs.rmSync(home,{force:true,recursive:true})})
