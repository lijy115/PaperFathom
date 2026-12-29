// Browser-only regression. Run with an isolated Playwright profile against generated files.
'use strict'
const {chromium}=require('playwright')
const assert=require('node:assert/strict'),fs=require('node:fs')
const [dir='site',channel='chrome']=process.argv.slice(2)
assert.match(dir,/^[\w-]+(?:\/[\w-]+)*$/)
const base='http://127.0.0.1:8913/PaperFathom/'
const routes=['','daily/','news/','trending/','papers/latest/','papers/','papers/preprints/',
 'papers/conferences/','papers/journals/','papers/explore/','code/','saved/','feedback/','thanks/','mail/','daily/archive/']
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
async function run(){
 const browser=await chromium.launch({channel})
 try{
  const requests=[],errors=[]
  let fault=''
  const page=await browser.newPage({viewport:{width:1440,height:900}})
  page.setDefaultTimeout(12000)
  page.on('pageerror',e=>errors.push(e.name))
  async function intercept(r){
   const url=r.request().url()
   if(!url.startsWith(base))return r.abort()
   const s=new URL(url).pathname.slice(new URL(base).pathname.length)
   if(!/^[\w./-]*$/.test(s)||s.includes('..'))return r.abort()
   const path=dir+'/'+s+(s===''||s.endsWith('/')?'index.html':'')
   requests.push(s)
   if(fault==='offline'&&s.endsWith('.json'))return r.abort()
   if(fault==='timeout'&&s.includes('search-')){await wait(250);return r.abort('timedout')}
   if(fault==='missing'&&s.includes('search-'))return r.fulfill({status:404,body:''})
   if(fault==='slow'&&s==='news/')await wait(550)
   if(fault==='slow'&&s==='trending/')await wait(290)
   if(fault==='style'&&s==='style.css'||fault==='script'&&s==='app.js')await wait(400)
   if(fault==='stale'&&s==='code/'&&r.request().resourceType()==='fetch')
    return r.fulfill({contentType:'text/html',body:fs.readFileSync(path,'utf8').replace(/app\.js\?v=\w+/,'app.js?v=previous')})
   return r.fulfill({path})
  }
  await page.route('**/*',intercept)
  // Simulate a slow connection that delivers the JSON payload across parser turns.
  const split=await browser.newPage()
  split.on('pageerror',e=>errors.push(e.name))
  await split.addInitScript(()=>localStorage.setItem('pf1',JSON.stringify({lang:'en',theme:'moon'})))
  const server=require('node:http').createServer((req,res)=>{
   const html=fs.readFileSync(dir+'/papers/index.html','utf8')
   const cut=html.indexOf('id="snapshot"')+320
   res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'})
   res.write(html.slice(0,cut))
   setTimeout(()=>res.end(html.slice(cut)),220)
  })
  await new Promise(done=>server.listen(0,'127.0.0.1',done))
  try{
   const local='http://127.0.0.1:'+server.address().port+'/PaperFathom/'
   await split.route('**/*',r=>{
    if(r.request().resourceType()==='document')return r.continue()
    const path=new URL(r.request().url()).pathname.slice('/PaperFathom/'.length)
    if(!['style.css','app.js','mark.svg','preferences.js'].includes(path))return r.abort()
    return r.fulfill({path:dir+'/'+path})
   })
   await split.goto(local+'papers/')
   await split.waitForSelector('body[data-ready]')
   assert.equal(await split.locator('html').getAttribute('data-theme'),'moon')
   assert.equal(await split.locator('main h1').textContent(),'Papers')
  }finally{server.close();await split.close()}
  const plain=await browser.newPage({javaScriptEnabled:false})
  await plain.route('**/*',intercept)
  for(const path of routes){
   await plain.goto(base+path)
   assert.equal(await plain.locator('main h1').count(),1,path)
   assert.ok(await plain.locator('main').evaluate(m=>m.textContent.trim().length>10))
   assert.equal(await plain.locator('#snapshot').count(),1)
   assert.equal(await plain.locator('header #find').count(),1)
  }
  await plain.close()
  const ready=()=>page.waitForSelector('body[data-ready]:not([aria-busy])')
  for(fault of ['style','script','offline']){
   await page.goto(base+'papers/')
   await ready()
   assert.ok(await page.locator('.tile').count())
   assert.equal(await page.locator('#failure').count(),0)
  }
  for(fault of ['timeout','missing']){
   await page.goto(base+'papers/?A=A01')
   await page.waitForSelector('#failure')
   assert.ok(await page.locator('.tile').count())
   fault=''
   await page.locator('[data-act=retry]').click()
   await ready()
   assert.equal(await page.locator('#failure').count(),0)
   assert.equal(await page.locator('select[name=A]').inputValue(),'A01')
  }
  await page.goto(base)
  await ready()
  fault='slow'
  await page.evaluate(()=>{
   window.shellNodes=[document.querySelector('aside'),document.querySelector('#find input')]
   for(const section of ['news','trending','papers'])document.querySelector('[data-section='+section+']').click()
  })
  await page.waitForURL(base+'papers/latest/')
  await ready()
  await wait(650)
  assert.equal(page.url(),base+'papers/latest/')
  assert.ok(await page.evaluate(()=>shellNodes.every(n=>n.isConnected)))
  assert.equal(await page.locator('link[rel=canonical]').count(),1)
  assert.ok((await page.locator('link[rel=canonical]').getAttribute('href')).endsWith('/papers/latest/'))
  fault=''
  // Programmatic clicks also catch shifts normally excluded during the input grace period.
  await page.evaluate(()=>{
   window.shifts=[]
   new PerformanceObserver(list=>{
    for(const e of list.getEntries())if(!e.hadRecentInput)
     shifts.push([e.value,e.sources.map(s=>s.node?.nodeName)])
   }).observe({type:'layout-shift'})
  })
  const samples=[]
  for(let round=0;round<3;round++){
   for(const section of ['code','saved','home','daily','news','trending','papers']){
    const before=requests.length
    const elapsed=await page.evaluate(section=>new Promise((resolve,reject)=>{
     const a=document.querySelector('[data-section='+section+']')
     const start=performance.now()
     a.click()
     function painted(){
      if(performance.now()-start>5000)return reject(Error('navigation timeout'))
      const match=location.href===a.href&&a.classList.contains('active')&&document.body.dataset.ready
      if(match&&document.querySelector('main').offsetHeight)requestAnimationFrame(()=>resolve(performance.now()-start))
      else requestAnimationFrame(painted)
     }
     requestAnimationFrame(painted)
    }),section)
    if(round>0){
     samples.push(elapsed)
     assert.deepEqual(requests.slice(before).filter(x=>x.endsWith('.json')||x.endsWith('/')),[])
    }
   }
  }
  assert.ok(await page.evaluate(()=>shellNodes.every(n=>n.isConnected)))
  const shifts=await page.evaluate(()=>window.shifts)
  assert.ok(shifts.reduce((total,[delta])=>total+delta,0)<=0.05,JSON.stringify(shifts))
  await page.evaluate(()=>scrollTo(0,420))
  const pos=await page.evaluate(()=>scrollY)
  await page.locator('[data-section=daily]').click()
  await ready()
  await page.goBack()
  await ready()
  assert.ok(Math.abs(await page.evaluate(()=>scrollY)-pos)<=1)
  await page.goForward()
  await ready()
  assert.equal(page.url(),base+'daily/')
  fault='stale'
  await page.reload()
  await ready()
  await page.locator('[data-section=code]').click()
  await page.waitForURL(base+'code/')
  await ready()
  assert.ok(await page.evaluate(()=>!window.shellNodes))
  assert.deepEqual(errors,[])
  samples.sort((a,b)=>a-b)
  console.log(JSON.stringify({channel,documents:routes.length,transitions:samples.length,median:samples[7],max:samples.at(-1),errors}))
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.name,e.message.split('\n')[0].replace(/[A-Za-z]:[\\/].*/,'[local]'),String(e.stack).match(/performance\.cjs:\d+/g));process.exitCode=1})
