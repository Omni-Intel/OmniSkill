'use strict';
// Headless product entry component test. For temporary Mac QA homes only.
// --hold sends "playing" and "released" JSON markers. Send a newline after
// each marker to advance. The browser and preview process stay open meanwhile.
const assert = require('node:assert/strict')
const {spawn}=require('node:child_process')
const fs=require('node:fs'),path=require('node:path'),readline=require('node:readline')
const {chromium}=require('playwright')
const file=path.resolve(process.argv[2]||'')
const home=fs.realpathSync(process.env.HOME)
assert(process.platform==='darwin' && home.startsWith('/private/tmp/') &&
 home===process.env.OMNI_QA_HOME,'Use an isolated HOME and matching OMNI_QA_HOME')
const project=fs.statSync(file).isDirectory()
const args=project?[path.join(file,'runtime_app.py')]:
 [path.join(__dirname,'skills/omni-eeg/scripts/brain'),'platform','preview',file]
const sim=process.argv.includes('--second')?'virtual2':'virtual'
const lines=process.argv.includes('--hold')?readline.createInterface({input:process.stdin})[Symbol.asyncIterator]():null
const sleep=t=>new Promise(done=>setTimeout(done,t))
const report=m=>console.log(JSON.stringify(m))
async function run(){
 const child=spawn('python3',['-ISB',...args,'--no-browser'],{stdio:['ignore','pipe','inherit']})
 let browser,page,errors=[],calls=[]
 try{
  const out=readline.createInterface({input:child.stdout})[Symbol.asyncIterator]()
  const {value:local}=await out.next()
  assert(/^http:\/\/127\.0\.0\.1:\d+\/#[\w-]{40,}$/.test(local),'Preview startup failed')
  browser=await chromium.launch({channel:'chrome',headless:true})
  page=await browser.newPage({viewport:{width:860,height:965}})
  page.on('pageerror',e=>errors.push(e.name))
  page.on('console',m=>{if(m.type()==='error')errors.push('console error')})
  page.on('request',r=>{
   if(!r.url().startsWith(local.split('#')[0]))errors.push('nonlocal request')
   if(r.method()==='POST')calls.push(r.postData())
  })
  await page.goto(local)
  await page.waitForSelector('#devices',{timeout:6000})
  assert.deepEqual(calls,['load'])
  assert(!page.url().includes('#'))
  assert.equal(await page.inputValue('#source'),'')
  assert(await page.isDisabled('#connect'))
  if(process.argv.includes('--scan')){
   await page.click('#scan')
   await page.getByText('重新检查权限',{exact:true}).waitFor()
   assert.deepEqual(calls,['load','scan'])
  }
  await page.click('#alternatives summary')
  await page.selectOption('#source',sim)
  await page.click('#connect')
  await page.waitForSelector('#quality')
  assert(await page.isDisabled('#start')&&!calls.includes('allow'))
  assert((await page.innerText('#sites')).includes('O1')&&(await page.innerText('#sites')).includes('O2'))
  await page.check('#consent')
  assert(!calls.includes('allow'))
  await page.click('#start')
  await page.waitForFunction(()=>document.querySelector('#progress').textContent==='运行中',undefined,{timeout:12000})
  if(project)await page.frameLocator('iframe').getByText(/有效动作/).waitFor({timeout:5000})
  await page.click('#pause')
  assert.equal(await page.innerText('#progress'),'已暂停')
  await page.click('#pause')
  await page.waitForFunction(()=>document.querySelector('#progress').textContent==='运行中',undefined,{timeout:12000})
  assert.equal(calls.filter(op=>op==='allow').length,1)
  report({stage:'playing',project,source:sim,events:calls.filter(c=>c==='event').length})
  if(lines)await lines.next()
  if(process.argv.includes('--finish')){
   await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('分'),undefined,{timeout:40000})
  }else await page.click('#exit')
  await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('已断开连接'),undefined,{timeout:10000})
  const sent=calls.length
  await sleep(1000)
  assert.equal(calls.length,sent)
  assert.equal(calls.at(-1),'stop')
  assert.equal(child.exitCode,null)
  assert.equal(await page.inputValue('#source'),'')
  assert(!await page.isChecked('#consent'))
  assert.deepEqual(errors,[])
  report({stage:'released',pageOpen:true,processAlive:true,events:calls.filter(c=>c==='event').length})
  if(lines)await lines.next()
  assert.equal(child.exitCode,null)
  assert(await page.isVisible('#devices'))
  await page.goto('about:blank')
  for(let i=0;i<40&&child.exitCode===null;i++)await sleep(100)
  assert.equal(child.exitCode,0)
  report({stage:'closed',clean:true})
 }catch(err){
  const notice=page?await page.locator('#notice').textContent({timeout:1000}).catch(()=>null):null
  report({stage:'failed',errors,notice,calls:calls.slice(-8),type:err.name,
   line:err.stack.split('\n').find(s=>s.includes('at run ('))})
  process.exitCode=1
 }finally{
  if(browser)await browser.close()
  if(child.exitCode===null)child.kill()
  if(lines)process.stdin.destroy()
 }
}
run()
