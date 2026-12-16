const {chromium}=require('playwright-core')
const assert=require('node:assert')
;(async()=>{
if(!process.env.DATABASE_URL?.endsWith('/atlas_demo'))throw Error('Use the dedicated atlas_demo database')
const {spawn,execFileSync}=require('node:child_process')
let server
async function start(){
 server=spawn('python',['-m','uvicorn','main:app','--port','8199'],{windowsHide:true,stdio:'ignore'})
 for(let i=0;i<100;i++){
  await new Promise(resolve=>setTimeout(resolve,200))
  if(server.exitCode!==null)throw Error('Local server failed to start')
  try{if((await fetch('http://127.0.0.1:8199/')).ok)return}catch{}
 }
 throw Error('Server timed out')
}
async function stop(){
 if(server?.exitCode===null){
  const closed=new Promise(resolve=>server.once('exit',resolve))
  server.kill()
  await closed
 }
}
const b=await chromium.launch({executablePath:process.env.CHROME_PATH})
const p=await b.newPage({viewport:{width:1366,height:900}})
p.setDefaultTimeout(15000)
p.on('pageerror',e=>console.log(e.message))
p.on('response',r=>{if(!r.ok()&&r.status()!==304)console.log(r.url(),r.status())})
const click=name=>p.getByRole('button',{name,exact:true}).first().click()
const shot=async(name,width=1366)=>{
 await p.setViewportSize({width,height:900})
 await p.waitForTimeout(200)
 assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth))
 await p.screenshot({fullPage:name==='review',path:'docs/screenshots/'+name+'.jpg',quality:85})
}
try{
await start()
await p.goto('http://127.0.0.1:8199')
await p.click('.pitch button')
const username='saule'+Math.random().toString(36).slice(2,7)
await p.fill('#auth [name=username]',username)
await p.fill('#auth [name=password]',require('crypto').randomUUID())
await p.click('#submitAuth')
await p.waitForSelector('.scGoal')
await shot('onboarding'); await p.locator('.scGoal button').first().click()
await p.fill('.scGoal textarea','I am a second-year Computer Science student. Find summer research in Japan for summer 2027.')
await p.click('.scGoal button')
await p.fill('#workspace [name=degree_level]','bachelor')
await click('Continue')
await p.fill('[name=achievements]','Built an image classifier')
await click('Continue')
await click('Continue')
await click('Review my profile')
await p.waitForSelector('[name=preferred_countries]')
await shot('review',820)
await click('Start working for me')
await p.waitForSelector('.scResult',{timeout:60000})
await click('Atlas')
await p.waitForSelector('.scLog details summary')
await shot('scout')
await p.locator('.scLog details summary').first().click()
await p.locator('.scSteps').first().scrollIntoViewIfNeeded()
await p.screenshot({path:'docs/screenshots/activity.jpg',quality:85})
await p.locator('.scResult').filter({hasText:'UTokyo'}).locator('summary').first().click()
await p.locator('.scResult[open] .scBody summary').last().click()
await shot('evidence',390)
await click('Save to my plan')
await p.waitForSelector('button:has-text("View plan")',{state:'attached'})
await click('Today')
await p.waitForSelector('.scTask')
await shot('today',1366); await click('All tasks'); await p.waitForSelector('.scTask')
for(let i=0;i<4;i++){
 const r=p.waitForResponse(r=>r.request().method()==='PUT')
 await p.locator('.scTask input[type=checkbox]:not(:checked)').first().check()
 await r
 await p.waitForFunction(n=>document.querySelectorAll('.scTask input:checked').length===n,i+1)
 await p.waitForTimeout(240)
}
await click('Today')
await p.fill('.scAsk input','I received IELTS 7.5 yesterday')
await click('Ask Atlas')
await click('Confirm update')
await p.waitForSelector('text=Profile updated')
const bearer=await p.evaluate(()=>sessionStorage.token)
const list=await p.request.get('http://127.0.0.1:8199/api/scout/missions',{headers:{Authorization:'Bearer '+bearer}})
const first=(await list.json())[0]
await stop()
execFileSync('python',['-m','scout.run','--mission',String(first.id),'--no-llm'],{windowsHide:true})
await start()
await p.reload()
await p.waitForSelector('.scAsk')
await click('All tasks');await p.waitForSelector('.scTask',{state:'attached'}); console.log('done',await p.locator('.scTask input:checked').count())
await click('My plan')
await p.waitForSelector('#cards :text("Ready")')
await shot('ready')
const token=await p.evaluate(()=>sessionStorage.token)

const api=async(path,t=token)=>p.request.get('http://127.0.0.1:8199/api/'+path,{headers:{Authorization:'Bearer '+t}})
assert.equal((await (await api('profile')).json()).profile.ielts_score,7.5); const mission=(await (await api('scout/missions')).json())[0]
assert((await (await api('planner')).json()).listings.some(o=>o.ready&&o.title.includes('UTokyo')))
const other=await p.request.post('http://127.0.0.1:8199/api/register',{data:{username:'other'+username,password:require('crypto').randomUUID()}})
assert.equal((await api('scout/missions/'+mission.id,(await other.json()).token)).status(),404)
console.log('ready & isolated',mission.id)
}catch(e){console.log(e.message, (await p.innerText('body')).slice(-490));process.exitCode=1}
finally{await stop();await b.close()}
})()
