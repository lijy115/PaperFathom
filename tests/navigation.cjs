// Sample each painted frame from document startup through hydration, not only settled screenshots.
const {chromium}=require('playwright'),assert=require('node:assert/strict')
const [dir,channel='chrome',mode='check']=process.argv.slice(2)
assert.match(dir,/^[\w/-]+$/)
const base='http://127.0.0.1:8726/PaperFathom/'
async function run(){
 const browser=await chromium.launch({channel})
 try {
 const page=await browser.newPage({viewport:{width:1440,height:900}})
 page.setDefaultTimeout(30000)
 let slow=false
 const errors=[]
 page.on('pageerror',e=>errors.push(e.name))
 await page.route('**/*',async r=>{
  const u=new URL(r.request().url()),asset=u.pathname.slice(new URL(base).pathname.length)
  if(!u.href.startsWith(base)||!/^[\w./-]*$/.test(asset)||asset.includes('..'))return r.abort()
  if(slow&&(asset==='start.json'||r.request().resourceType()==='fetch'))await new Promise(f=>setTimeout(f,350))
  return r.fulfill({path:dir+'/'+asset+(u.pathname.endsWith('/')?'index.html':'')})
 })
 await page.addInitScript(()=>{
  window.framesSeen=[]
  let initial,firstTab
  const tick=()=>{
   const side=document.querySelector('aside')
   const links=side?.querySelectorAll('nav a')
   if(links?.length===11&&side.offsetWidth){
    initial??=links[0]
    const pos=e=>{const {x,y}=e.getBoundingClientRect();return [x,y]}
    const values=[...pos(side),...pos(side.querySelector('.brand')),...pos(side.querySelector('.brand img')),...pos(side.querySelector('.bottom'))]
    for(const a of links){
     const icon=a.querySelector('svg'),label=a.querySelector('.nav-label')||[...a.childNodes].find(n=>n.nodeType===3&&n.textContent.trim())
     const r=document.createRange();r.selectNodeContents(label)
     values.push(...pos(a),a.offsetWidth,a.offsetHeight,...(icon?pos(icon):[-1,-1]),...pos(r))
    }
    const tabs=document.querySelectorAll('[data-paper-tab]')
    if(tabs.length)firstTab??=tabs[0]
    const positions=Array.from(tabs).flatMap(a=>[...pos(a),a.offsetWidth,a.offsetHeight])
    framesSeen.push({positions,tabReplaced:!!firstTab&&firstTab!==tabs[0],values,replaced:initial!==links[0],dark:document.documentElement.dataset.theme==='moon',active:side.querySelectorAll('.active').length})
   }
   if(framesSeen.length<1000)requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)
 })
 let tabRef,tabShift=0,tabFrames=0,frames=0,visits=0,worst=0,replaced=0,iconsMissing=0,flash=0,shift=0,ref
 const sample=async()=>{
  await page.waitForSelector('body[data-ready]')
  await page.evaluate(()=>new Promise(f=>requestAnimationFrame(()=>requestAnimationFrame(()=>f()))))
  const snaps=await page.evaluate(()=>framesSeen.splice(0))
  visits++;frames+=snaps.length
  assert.ok(snaps.length)
  ref??=snaps.at(-1).values
  for(const s of snaps){
   if(mode!=='baseline'&&s.positions.length){
    tabRef??=s.positions
    assert.equal(s.positions.length,24)
    assert.ok(!s.tabReplaced)
    tabFrames++
    s.positions.forEach((n,i)=>{tabShift=Math.max(tabShift,Math.abs(n-tabRef[i]))})
   }
   if(s.replaced)replaced++
   if(s.values.includes(-1))iconsMissing++
   if(slow&&!s.dark)flash++
   s.values.forEach((n,i)=>{
    if(n>=0)worst=Math.max(worst,Math.abs(n-ref[i]))
    if(i>=8&&(i-8)%8>=6)shift=Math.max(shift,Math.abs(n-ref[i]))
   })
  }
 }
 await page.goto(base);await sample()
 for(const second of [false,true]){
  if(second){
   await page.evaluate(()=>{const pf=JSON.parse(localStorage.pf1||'{}');localStorage.pf1=JSON.stringify({...pf,lang:'en',theme:'moon'})})
   slow=true;ref=null;tabRef=null
   await page.reload();await sample()
  }
  for(const i of [1,2,3,4,5,6,8,9,10,0]){
   const a=page.locator('aside nav a').nth(i)
   await a.click()
   await page.waitForURL(await a.evaluate(e=>e.href))
   await sample()
   if(i===4&&mode!=='baseline'){
    assert.equal(page.url(),base+'papers/latest/')
    for(const slug of ['','preprints','conferences','journals','explore','latest']){
     await page.locator('[data-paper-tab="'+slug+'"]').click()
     await page.waitForURL(base+'papers/'+(slug?slug+'/':''))
     await sample()
     assert.equal(await page.locator('[data-paper-tab].selected[aria-current=page]').getAttribute('data-paper-tab'),slug)
    }
   }
  }
  const git=page.locator('aside nav a').nth(7)
  assert.equal(await git.getAttribute('href'),'https://github.com/lijy115/PaperFathom')
  const pop=page.waitForEvent('popup')
  await git.click()
  await (await pop).close()
  await page.goBack();await sample();await page.goForward();await sample()
  await page.evaluate(()=>{const links=document.querySelectorAll('aside nav a');for(const i of [2,1,3,6])links[i].click()})
  await page.locator('body[data-route=saved][data-ready]').waitFor();await sample()
  await page.reload();await sample()
 }
 console.log(JSON.stringify({channel,visits,frames,worst,shift,tabFrames,tabShift,iconsMissing,replaced,flash,errors}))
 if(mode!=='baseline'){
  assert.ok(worst<=1)
  assert.ok(tabFrames>0&&tabShift<=1)
  assert.deepEqual([iconsMissing,replaced,flash,errors.length],[0,0,0,0])
 }
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.name,e.message.split('\n')[0].replace(/(?:\w:[\\/]|file:).*/,'[local]'));process.exitCode=1})
