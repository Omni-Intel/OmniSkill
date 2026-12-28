// Isolated browser + real Runtime + synthetic samples only. No system installation.
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),crypto=require('node:crypto')
const {spawn}=require('node:child_process')
const home=fs.mkdtempSync(path.join(os.tmpdir(),'omni-access-'))
const script=path.join(__dirname,'skills/omni-eeg/scripts')
const child=spawn(process.env.OMNI_PYTHON||'python3',['-IB','-c',`
import sys,webbrowser
sys.path.insert(0,sys.argv[1])
from runtime_view import open_view
webbrowser.open=lambda url:print(url,flush=True)
open_view()
`,script],{env:{...process.env,HOME:home},stdio:['ignore','pipe','inherit']})
let browser
;(async()=>{
 const url=await new Promise((ok,fail)=>{
    const timer=setTimeout(()=>fail(Error('startup')),12000)
    child.stdout.on('data',buf=>{
      const u=buf.toString().split('\n').find(l=>l.startsWith('http://127.0.0.1:'))
      if(u){clearTimeout(timer);ok(new URL(u))}
    })
 })
 const info=JSON.parse(fs.readFileSync(path.join(home,'.quanyu-eeg/links/service.json')))
 const get=(route,token,body)=>fetch(url.origin+route,{method:body?'POST':'GET',headers:token?{'Authorization':'Bearer '+token,'X-Discovery':info.discovery}:{},body:body&&JSON.stringify(body)})
 browser=await chromium.launch({channel:'chrome'})
 const p=await browser.newPage({viewport:{width:1360,height:960}})
 p.setDefaultTimeout(7500)
 p.on('dialog',async d=>d.accept())
 await p.goto(url.href)
 await p.waitForFunction(()=>location.hash==='')
 await p.click('#virtual')
 await p.click('#start')
 await p.waitForFunction(()=>!document.querySelector('#stop').disabled)
 assert.equal((await get('/v1/console',null,{ticket:url.hash.slice(1)})).status,403)
 assert.equal((await get('/v1/eeg')).status,403)
 const raw=crypto.randomBytes(32).toString('hex'),events=crypto.randomBytes(32).toString('hex')
 for(const [name,scope,token] of [['日记','raw',raw],['星图','control',events]]){
   const res=await get('/v1/link',token,{name,scope})
   assert.equal((await res.json()).status,'pending')
   const row=p.locator('#grants p').filter({hasText:name})
   await row.getByText('允许本次').click()
   await row.getByText('撤销').waitFor()
 }
 if(process.env.QA_SHOT)await p.screenshot({path:process.env.QA_SHOT,fullPage:true})
 assert.equal((await get('/v1/eeg',raw)).status,200)
 assert.equal((await get('/v1/eeg',events)).status,403)
 assert.equal((await get('/source',raw,{mode:'stop'})).status,403)
 await p.locator('#grants p').filter({hasText:'日记'}).getByText('撤销').click()
 await p.locator('#grants p').filter({hasText:'日记'}).waitFor({state:'detached'})
 assert.equal((await get('/v1/eeg',raw)).status,403)
 assert.equal((await get('/v1/control',events)).status,200)
 await p.click('#stop')
 await p.waitForFunction(()=>document.querySelector('#start').disabled===false)
 assert.equal((await get('/v1/control',events)).status,403)
 console.log('PASS local console, one-use entry, raw/control split, independent revoke, stop')
})().catch(e=>{console.error(e.message.split('Call log')[0]);process.exitCode=1}).finally(async()=>{
 child.kill()
 await browser?.close()
 fs.rmSync(home,{recursive:true,force:true})
})
