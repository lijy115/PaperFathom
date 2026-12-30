// Optional browser regression against a built Pages tree or its public deployment.
// Only the separate loopback scenario below simulates an intervening release.
const {chromium}=require('playwright')
const fs=require('node:fs'),assert=require('node:assert/strict')
const [target='site',channel='chrome',label]=process.argv.slice(2)
const local=!target.startsWith('https://')
if(local)assert.match(target,/^[\w-]+(?:\/[\w-]+)*$/)
const base=local?'http://127.0.0.1:8765/PaperFathom/':target
const dir=label&&'data/live/v251/'+label
const widths=[320,375,390,430,768,1024,1200,1280,1366,1440,1536,1920,2560]
if(dir){
 assert.match(label,/^[\w-]+$/)
 fs.mkdirSync(dir,{recursive:true})
}
async function verifyManifest(browser,script,css){
 const s=await browser.newPage({viewport:{width:390,height:844},timezoneId:'Asia/Shanghai'})
 const test='http://127.0.0.1:8732/PaperFathom/'
 const errors=[]
 s.on('pageerror',e=>errors.push(e.name))
 const older='2026-01-02T01:30:00Z',later='2026-01-02T02:30:00Z'
 const old='news-'+'a'.repeat(24),latest='news-'+'b'.repeat(24)
 const report=(id,date)=>({id,event:'event-'+id.slice(5),title:id,title_zh:'隔离测试',title_en:'Fixture',brief:'隔离筛选测试',brief_en:'Filter fixture',news_level:'E1',eligible:true,
  published_at:date,latest_report:date,event_at:date,date:date.slice(0,10),kind:'news',reports:[id],attribution:{org:'demo'},sources:['demo'],
  nature:'科研成果',desk:'人工智能',source_type:'research',url:'https://example.org/',heat:{24:26}})
 const first=report(old,older),next=report(latest,later)
 let changed=false
 await s.route('**/*',route=>{
  const file=route.request().url().slice(test.length).split('?')[0]
  if(file==='app.js')return route.fulfill({contentType:'text/javascript',body:script})
  if(file==='style.css')return route.fulfill({contentType:'text/css',body:css})
  if(file==='start.json')return route.fulfill({json:{sources:{demo:'Testing'},meta:{stamp:changed?later:older,news_hours:[older]},paperAliases:{},resourceAliases:{},resources:{},reading:'./reading.json',topics:{},axes:{A:{},B:{}},search:[]}})
  if(file==='reading.json')return route.fulfill({json:{news:changed?[next,first]:[first],issues:[],pulse:{events:[]}}})
  if(file==='flashes.json')return route.fulfill({json:{stamp:later,events:{[next.event]:later,[first.event]:older}}})
  if(file==='trending/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="../style.css"><body data-route="trending"><aside></aside><header></header><main></main><div id="toast"></div><script src="../app.js"></script>'})
  return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg"/>'})
 })
 try{
  await s.goto(test+'trending/?channel=research')
  await s.locator('.story').first().waitFor({timeout:5000})
  assert.equal(await s.locator('.story').count(),1)
  changed=true
  await s.evaluate(()=>checkFlashes())
  const prompt=s.locator('[data-act=load-flashes]')
  assert.match(await prompt.innerText(),/1 条新快讯/)
  assert.equal(await s.locator('.story').count(),1)
  await prompt.click()
  await s.locator('.story').nth(1).waitFor({timeout:5000})
  assert.equal(new URL(s.url()).searchParams.get('channel'),null)
  assert.equal(await s.locator('.story').first().getAttribute('data-event'),next.event)
  assert.deepEqual(errors,[])
 }finally{await s.close()}
 console.log('Isolated, in-memory manifest transition OK')
}
async function run(){
 const browser=await chromium.launch({channel})
 try{
 if(local)await verifyManifest(browser,fs.readFileSync(target+'/app.js','utf8'),fs.readFileSync(target+'/style.css','utf8'))
 const page=await browser.newPage({locale:'zh-CN',timezoneId:'Asia/Shanghai',viewport:{width:1440,height:980}})
 if(local){
  await page.route('**/*',r=>{
   const u=new URL(r.request().url())
   const asset=u.pathname.slice(new URL(base).pathname.length)
   if(u.origin!==new URL(base).origin||!/^[\w./-]*$/.test(asset)||asset.includes('..'))return r.abort()
   return r.fulfill({path:target+'/'+asset+(u.pathname.endsWith('/')?'index.html':'')})
  })
 }
 const errors=[]
 page.on('pageerror',e=>errors.push(e.name))
 page.on('response',r=>{if(r.status()>=400)errors.push(r.status()+' '+r.request().resourceType())})
 page.setDefaultTimeout(15000)
 const visit=async path=>{
  const r=await page.goto(base+path,{waitUntil:'domcontentloaded',timeout:45000})
  assert.equal(r.status(),200)
  await page.waitForSelector('body[data-ready] main h1')
  await page.evaluate(()=>scrollTo(0,0))
 }
 const $=s=>page.locator(s)
 const shot=async(name,selector)=>{
  if(!dir)return
  const path=dir+'/'+name+'.png'
  if(selector)return $(selector).screenshot({path})
  await page.screenshot({path})
 }
 const settle=()=>page.waitForSelector('body[data-ready]:not([aria-busy])')
 const click=async s=>{await $(s).first().click();await settle()}
 async function layout(route){
  for(const width of widths){
   await page.setViewportSize({width,height:width<600?855:980})
   const extra=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
   assert.ok(extra<=1,'overflow '+width+' '+route)
   if(route==='news'&&await $('.story').count()>2){
    const boxes=await $('.story').evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().toJSON()))
    if(width<936)assert.ok(boxes.every(b=>Math.abs(b.width-boxes[0].width)<2))
    else for(let i=1;i<boxes.length;i++){
     assert.ok(Math.abs(2*boxes[i].width+14-boxes[0].width)<2)
     if(i%2===0)assert.equal(boxes[i].y,boxes[i-1].y)
    }
    assert.ok(await $('.story-blurb').evaluateAll(items=>items.every(p=>p.textContent.trim()&&p.scrollHeight<=p.clientHeight+1)))
   }
   if(route==='live-feed'){
    const shape=await page.evaluate(()=>{
     const rect=s=>document.querySelector(s).getBoundingClientRect()
     const rail=rect('.feed-context'),feed=rect('.feed-stream')
     return {rail:rail.width,feed:feed.width,aligned:Math.abs(rail.y-rect('.flash-filter').y)<=1,open:!!rect('#feed-panels').height}
    })
    assert.equal(shape.open,width>=1200)
    if(shape.open){
     assert.ok(shape.aligned&&shape.feed>=640&&shape.rail>=260&&shape.rail<=300)
     if(width>=1440)assert.equal(shape.feed,824)
    }else assert.equal(shape.feed,shape.rail)
   }
   if(width===390){
    await shot('mobile-'+route)
    if(route==='live-feed'){
     assert.equal(await $('#flash-filters').isVisible(),true)
     assert.equal(await $('.desk-filter a').count(),8)
     await click('.context-switch summary')
     assert.ok(await $('.rail-digest').isVisible())
     await click('.context-switch summary')
     assert.equal(await $('.rhythm').isVisible(),false)
    }
   }
  }
  await page.setViewportSize({width:1440,height:980})
 }
 await visit('news/')
 assert.equal(await $('aside nav:first-of-type a').nth(3).innerText(),'实时快讯')
 const expected=await page.evaluate(()=>rankedStories(news).length)
 assert.ok(await page.evaluate(()=>[...document.querySelectorAll('.ranking .story')].every(e=>{
  const x=news.find(r=>r.event===e.dataset.event)
  return x.heat[24]!=null&&Date.now()-Date.parse(x.event_at)<86400000
 })))
 assert.equal(await $('.story').count(),expected)
 assert.equal(await $('.story .story-blurb').count(),expected)
 assert.equal(await $('main .periods').count(),0)
 await shot('top-stories')
 await layout('news')
 if(expected>=4){
  await $('.story.s3').evaluate(e=>e.scrollIntoView({block:'start'}))
  await shot('ranked-grid')
  if(expected===10)await shot('ranking','.ranking')
  await page.evaluate(()=>scrollTo(0,0))
 }
 const expectedGrid=await $('.story').count()
 if(!expectedGrid){
  await click('.title a[href*="mode=archive"]')
  await $('.report').first().waitFor()
 }
 const selector=expectedGrid?'.story [data-act=analysis]':'.report [data-act=quick]'
 await click(selector)
 const dialog='.event-reader '
 await $(dialog+'.evnote').waitFor()
 const key=await $(dialog+'[data-act=watch]').getAttribute('data-key')
 const targetEvent=await page.evaluate(id=>map[id].event,key)
 assert.equal(await $(dialog+'.alert').filter({hasText:'暂不可用'}).count(),0)
 if(expectedGrid)assert.ok(await $(dialog+'.evidence-links a').count())
 await shot('event-overview')
 await click(dialog+'[data-act=watch]')
 await click(dialog+'[data-act=save]')
 assert.equal(await $(dialog+'.following').count(),1)
 assert.equal(await $(dialog+'.star.on').count(),1)
 for(const tab of ['timeline','threads','history']){
  await click(dialog+'.event-tabs a[href*="tab='+tab+'"]')
  if(tab==='timeline'){
   assert.ok(await $(dialog+'.chron a[href^=https]').count())
   await click(dialog+'.by-source a:nth-child(2)')
   assert.ok(await $(dialog+'.chron li').count())
   await click(dialog+'.by-source a:first-child')
  }
  if(tab==='history'){
   await click(dialog+'.periods a[href*="hours=720"]')
   assert.equal(await $(dialog+'.periods .selected').innerText(),'30 d')
  }
  await $(dialog+'.event-tabs').evaluate(e=>e.scrollIntoView({block:'center'}))
  await shot('event-'+tab)
 }
 await page.goBack();await settle()
 await $('.event-reader').waitFor({state:'detached'})
 await page.goForward();await settle()
 await $(dialog+'.evnote').waitFor()
 await page.keyboard.press('Escape')
 await $('.event-reader').waitFor({state:'detached'})
 await visit('saved/?mode=watch')
 assert.equal(await $('.watch-list article').count(),1)
 await shot('tracked')
 await click('.watch-list h3 a')
 await $('.eventpage').waitFor()
 assert.ok(page.url().includes('/events/'+targetEvent+'/'))
 await click('.event-tools [data-act=watch]')
 assert.equal(await $('.event-tools .following').count(),0)
 await visit('trending/')
 assert.equal(await $('.hourly a').count(),24)
 assert.deepEqual(await $('.feed-context [data-panel]').evaluateAll(a=>a.map(n=>n.dataset.panel)),['activity','topics','top','continue','digest'])
 assert.equal(await $('.newsfeed .hourly,.flash-filter .hourly').count(),0)
 assert.equal(await $('.hourly a').evaluateAll(a=>a.reduce((n,x)=>n+Number(x.getAttribute('aria-label').match(/· (\d+) /)[1]),0)),Number(await $('.rhythm').getAttribute('data-total')))
 assert.equal(await $('.rail-top li').count(),Math.min(expected,5))
 assert.equal(await $('.topic-list a').count()<=8,true)
 assert.equal(await page.evaluate(()=>prefs.feedPosition),undefined)
 if(await $('.rail-story').count()){
  const lead=await $('.rail-story').first().getAttribute('data-key')
  await click('.rail-story')
  await $(dialog+'.evnote').waitFor()
  assert.equal(await $(dialog+'[data-act=watch]').getAttribute('data-key'),lead)
  await page.keyboard.press('Escape')
  await $('.event-reader').waitFor({state:'detached'})
  assert.equal(await page.evaluate(()=>prefs.feedPosition),undefined)
 }
 if(await $('.topic-list a').count()){
  const topic=$('.topic-list a').first(),n=Number(await topic.locator('b').innerText())
  const tag=new URL(await topic.getAttribute('href'),base).searchParams.get('tag')
  await click('.topic-list a')
  assert.equal(new URL(page.url()).searchParams.get('tag'),tag)
  assert.equal(await $('.story').count(),Math.min(20,n))
  assert.equal(await page.evaluate(key=>last.every(x=>eventTopics(x).has(key)),tag),true)
  await click('.clear-tag')
  assert.equal(new URL(page.url()).searchParams.has('tag'),false)
 }
 const total=await $('.newsfeed .story').count()
 if(total){
  const times=await $('.newsfeed time').evaluateAll(a=>a.map(t=>Date.parse(t.dateTime)))
  assert.deepEqual(times,[...times].sort((a,b)=>b-a))
  const firstEvent=await $('.newsfeed .story').first().getAttribute('data-event')
  await click('.newsfeed .story [data-act=analysis]')
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('pf1')).feedPosition.event),firstEvent)
  await $(dialog+'.evnote').waitFor()
  await page.keyboard.press('Escape')
  await $('.event-reader').waitFor({state:'detached'})
 }
 await page.evaluate(()=>scrollTo(0,0))
 await page.evaluate(()=>document.activeElement.blur())
 await shot('live-feed')
 await layout('live-feed')
 await $('.hourly a').nth(10).hover()
 await shot('activity')
 const bar=await $('.hourly a').evaluateAll(nodes=>nodes.findIndex(n=>n.querySelector('rect').getAttribute('height')>2))
 const chosen=$('.hourly a').nth(bar<0?0:bar)
 const tip=await chosen.getAttribute('aria-label')
 await chosen.click();await settle()
 assert.equal(await $('.hourly a.chosen').count(),1)
 assert.equal(await $('.rail-topics h2 small').innerText(),'1h')
 const count=Number(tip.match(/· (\d+) /)[1])
 assert.equal(await $('.newsfeed .story').count(),Math.min(count,20))
 await click('.hourly a.chosen')
 assert.equal(await $('.hourly a.chosen').count(),0)
 assert.equal(await $('.rail-topics h2 small').innerText(),'24h')
 assert.equal(await $('.channels,.feed-range,.wire-toggle,#other-desks,.flash-filter select,.flash-filter input[type=date],.periods').count(),0)
 await shot('controls','.flash-filter')
 assert.ok(await page.evaluate(()=>Math.abs(document.querySelector('.modes a').getBoundingClientRect().top-document.querySelector('#flash-filters').getBoundingClientRect().top)<5))
 for(let i=1;i<=8;i++){
  await click('.desk-filter a:nth-child('+i+')')
  assert.equal(await $('.desk-filter a.selected').count(),1)
  if(i===8&&await $('.story').count()){
   await shot('markets')
   await click('.story [data-act=analysis]')
   await $(dialog+'.evnote').waitFor()
   await shot('markets-ai')
   await page.keyboard.press('Escape')
   await $('.event-reader').waitFor({state:'detached'})
  }
 }
 await click('.desk-filter a:first-child')
 await click('.modes a:nth-child(3)')
 const search=$('#flash-filters input')
 for(const word of ['OpenAI','DeepMind','NVIDIA','机器之心','量子位','GitHub','世界模型','具身智能','医学影像','芯片','英伟达','NVDA','上证指数']){
  await search.fill(word);await search.press('Enter');await settle()
  assert.equal(new URL(page.url()).searchParams.get('mode'),'timeline')
  assert.equal(new URL(page.url()).searchParams.get('q'),word)
  const count=await $('.story').count()
  if(['英伟达','NVIDIA','NVDA'].includes(word)){
   assert.equal(count,await page.evaluate(()=>Math.min(20,news.filter(x=>eligible(x)&&/(英伟达|英偉達|nvidia|nvda)/i.test(wireText(x))).length)))
  }
  console.log(word,await $('.feed-count').innerText())
 }
 await page.goBack();await settle()
 assert.equal(await search.inputValue(),'NVDA')
 await page.goForward();await settle()
 assert.equal(await search.inputValue(),'上证指数')
 await click('.clear-query')
 assert.equal(await search.inputValue(),'')
 await click('.modes a:nth-child(4)')
 assert.equal(new URL(page.url()).searchParams.get('mode'),'attention')
 await click('.feed-count a')
 if(await $('.pager a').count()){
  await click('.pager a:last-child')
  assert.equal(new URL(page.url()).searchParams.get('page'),'2')
  const target=await $('.newsfeed .story').first().getAttribute('data-event')
  await click('.newsfeed .story [data-act=quick]')
  await $(dialog+'.evnote').waitFor()
  await page.keyboard.press('Escape')
  await $('.event-reader').waitFor({state:'detached'})
  await click('.pager a:first-child')
  await click('[data-act=resume-feed]')
  assert.equal(new URL(page.url()).searchParams.get('page'),'2')
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.event),target)
  await click('.feed-count a')
 }
 await click('header [data-act=lang]')
 assert.equal(await $('main h1').innerText(),'Live Feed')
 assert.deepEqual(await $('.feed-context h2').evaluateAll(a=>a.map(h=>[...h.childNodes].filter(x=>x.nodeType===3).map(n=>n.textContent).join('').trim())),['Activity','Trending Topics','Top Stories','Continue Reading','Daily Digest'])
 assert.equal(await $('.story-blurb').count(),total)
 await shot('news-en')
 await click('header [data-act=theme]')
 await click('header [data-act=theme]')
 assert.equal(await $('html').getAttribute('data-theme'),'moon')
 await shot('news-dark')
 assert.deepEqual(errors,[])
 console.log(channel,local?'local':'online','top',expected,'visible live',total,'responsive',widths.length,'widths × 2, dialogs, tabs, chart, navigation, follow and read OK')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.name,String(e.stack).match(/live\.cjs:\d+/g),String(e.message).split('\n')[0].replace(/https?:\S+|[A-Za-z]:[\\/]\S+/g,'target').slice(0,90));process.exitCode=1})
