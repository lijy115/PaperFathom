// Optional UI regression (Playwright + installed Chrome). Use an isolated profile.
const {chromium}=require('playwright'), assert=require('node:assert/strict')
const fs=require('node:fs')
const base=process.argv[2]||'http://127.0.0.1:8765/'
const dir=process.argv[3]||'data/screens'
async function documents(browser,dir){
 const ctx=await browser.newContext({locale:'zh-CN',timezoneId:'Asia/Shanghai'})
 const page=await ctx.newPage()
 const network=[]
 const boardReads=[]
 page.on('pageerror',e=>network.push(e.message))
 page.on('response',r=>{if(r.status()>=400&&r.request().resourceType()!=='document')network.push(r.status()+' '+r.url())})
 page.on('request',r=>{
  const url=new URL(r.url())
  if(page.url()===base+'feedback/'&&r.method()==='GET'&&r.resourceType()==='fetch'&&url.pathname==='/posts'){
   boardReads.push(url.origin)
   return
  }
  if(url.origin!==new URL(base).origin||!url.pathname.startsWith(new URL(base).pathname))network.push(url.pathname)
 })
 const data=await (await ctx.request.get(base+'catalog.json')).json()
 const shell=await (await ctx.request.get(base+'start.json')).json()
 const paper=data.rows.find(r=>r.ai?.abstract_zh),id=paper.id,news=data.rows.find(r=>r.kind==='news')
 const issue=data.issues.at(-1).day
 const resource=Object.keys(shell.resourceAliases)[0],rid=shell.resourceAliases[resource]
 const alias=Object.keys(shell.paperAliases)[0]
 const direct='papers/'+id+'/'
 const ready=()=>page.waitForSelector('body[data-ready] h1',{timeout:20000})
 const visit=async route=>{await page.goto(base+route);await ready();assert.equal(page.url(),base+route)}
 await visit('')
 await page.evaluate(({id,issue,resource})=>localStorage.setItem('pf1',JSON.stringify({
   saved:[id,resource,'#/daily/'+issue],queue:[id],recent:[resource],read:[resource],progress:{[issue]:0.28},
   theme:'system',lang:'zh',interests:['A01']})),{id,issue,resource})
 const jobs={'home':'','papers':'papers/',['paper/'+id]:direct,['papers/'+id]:direct,
  'news':'news/',['news/'+news.id]:'news/'+news.id+'/',venues:'venues/',code:'code/',
  ['resource/'+resource]:'code/'+rid+'/',['resource/'+rid]:'code/'+rid+'/',daily:'daily/',
  ['daily/'+issue]:'daily/'+issue+'/','daily/archive':'daily/archive/',favorites:'saved/',saved:'saved/',
  mail:'mail/',thanks:'thanks/',feedback:'feedback/',search:'search/',
  'papers?mode=matrix':'papers/?mode=matrix','papers?sort=priority&page=2':'papers/?sort=priority&page=2'}
 const query=new URLSearchParams({q:'医学影像 + CT & MRI/Δ'}).toString()
 jobs['search?'+query]='search/?'+query
 for(const [old,url] of Object.entries(jobs)){
  await page.goto(base+'#/'+old,{waitUntil:'commit'})
  await page.waitForURL(base+url,{timeout:20000,waitUntil:'domcontentloaded'})
  await ready()
  assert.equal(page.url(),base+url)
  if(old==='feedback'){
   const origin=await page.locator('meta[name=board-api]').evaluateAll(m=>m[0]?.content)
   if(origin){
    assert.match(origin,/^https:\/\/paperfathom-board\.[a-z0-9-]+\.workers\.dev$/)
    await page.waitForSelector('#posts > *')
   }
   assert.deepEqual(boardReads,origin?[origin]:[])
  }
  assert.ok((await page.title()).includes('PaperFathom'))
  assert.equal(await page.locator('a[href^="#/"]').count(),0)
 }
 await page.goto(base+'home')
 await page.waitForURL(base)
 await ready()
 await page.goto(base+'home/')
 await page.waitForURL(base)
 if(alias){
  await page.goto(base+'papers/'+alias+'/')
  await page.waitForURL(base+'papers/'+shell.paperAliases[alias]+'/')
  await ready()
 }
 await visit('saved/')
 const prefs=await page.evaluate(()=>JSON.parse(localStorage.getItem('pf1')))
 assert.deepEqual(prefs.saved,[id,resource,issue])
 assert.deepEqual([prefs.queue,prefs.read,prefs.interests],[[id],[resource],['A01']])
 assert.ok(prefs.progress[issue]>0)
 assert.equal(await page.locator('article .star.on').count(),3)
 await visit('papers/?q='+encodeURIComponent('图像')+'&sort=priority&page=2')
 assert.match(await page.locator('.pager b').innerText(),/^2 \//)
 const result=page.url()
 await page.locator('article h3 a').first().click()
 await ready()
 const next=page.url()
 assert.ok(next.includes('/papers/paper-'))
 await page.goBack()
 await ready()
 assert.equal(page.url(),result)
 await page.goForward()
 await ready()
 assert.equal(page.url(),next)
 await page.reload()
 await ready()
 await page.goto(base+direct+'#record')
 await ready()
 assert.equal(new URL(page.url()).hash,'#record')
 await page.setViewportSize({width:1440,height:900})
 await visit('daily/'+issue+'/')
 await page.evaluate(()=>scrollTo(0,0))
 await page.screenshot({path:dir+'/issue.png'})
 const pub=page.locator('.daily a[href*="/papers/paper-"]').first()
 const tab=await ctx.newPage()
 await tab.goto(new URL(await pub.getAttribute('href'),base).href)
 await tab.waitForSelector('body[data-ready] .detail')
 assert.ok(await tab.locator('link[rel="canonical"]').count())
 await tab.close()
 await visit(direct)
 await ctx.grantPermissions(['clipboard-read','clipboard-write'])
 await page.locator('[data-act=share]').click()
 assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),base+direct)
 await page.evaluate(()=>scrollTo(0,0))
 await page.waitForFunction(()=>!document.querySelector('#toast').textContent)
 await page.screenshot({path:dir+'/permanent.png'})
 for(const width of [320,375,390,430,768,1024,1366,1440,1920]){
  await page.setViewportSize({width,height:820})
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'detail overflow '+width)
 }
 for(const bad of ['#/paper/..','#/papers/%2E%2E%2Fhome','#/resource/%2F%2Fevil.example','#/https://example.org']){
  await page.goto(base+bad)
  await ready()
  assert.equal(new URL(page.url()).pathname,new URL(base).pathname)
 }
 for(const bad of ['daily/2099-02-31/','papers/missing/','code/missing/','news/missing/']){
  const response=await page.goto(base+bad)
  assert.equal(response.status(),404)
  assert.match(await page.locator('main h1').innerText(),/找到/)
 }
 assert.deepEqual(network,[])
 const plain=await browser.newPage({javaScriptEnabled:false})
 const edited=data.rows.find(x=>x.editorial)
 if(edited){
  await plain.goto(base+'papers/'+edited.id+'/')
  const text=await plain.locator('main').innerText()
  assert.ok(text.includes('PaperFathom 校订')&&text.includes(edited.editorial.abstract_zh.slice(0,30)))
 }
 for(const [route,body] of [[direct,paper.title_zh],['news/'+news.id+'/',news.title_zh||news.title],
     ['code/'+rid+'/','关联论文'],['daily/'+issue+'/',issue],['daily/archive/',issue],['papers/','学术论文']]){
  const response=await plain.goto(base+route)
  assert.equal(response.status(),200)
  const visible=await plain.locator('main').innerText()
  assert.ok(visible.includes(body))
  assert.equal(await plain.locator('main h1').count(),1)
  if(route===direct){
   assert.ok(visible.includes(paper.authors[0])&&visible.includes(paper.ai.abstract_zh.slice(0,30)))
   assert.ok((await plain.locator('main a').evaluateAll(nodes=>nodes.map(n=>n.href))).includes(paper.url))
  }
 }
 if(data.meta.quality){
  const population=data.rows.filter(x=>x.kind==='paper')
  assert.equal(shell.summary.papers,population.filter(x=>x.level>=2).length)
  const archived=population.find(x=>x.level===0&&x.status!=='notice'&&x.doi)
  if(archived){
   await visit('papers/'+archived.id+'/')
   assert.ok(await page.locator('meta[name=robots][content^=noindex]').count())
   const star=page.locator('section.detail > .star').first()
   if(await star.evaluate(x=>x.classList.contains('on'))){
    assert.equal(archived.id,id)
    await star.click()
    await page.waitForSelector('section.detail > .star:not(.on)')
   }
   await star.click()
   await page.waitForSelector('section.detail > .star.on')
   await visit('saved/')
   assert.ok(await page.locator('a[href*="'+archived.id+'"]').count())
   await visit('papers/?q='+encodeURIComponent(archived.doi))
   assert.equal(await page.locator('a[href*="'+archived.id+'"]').count(),0)
  }
  for(const [k,val,name] of [['A','A03','world'],['B','B02','medical'],['B','B03','remote']]){
   await visit('papers/?'+k+'='+val)
   const n=population.filter(x=>x.level>=2&&x[k==='B'?'domains':'directions'].includes(val)).length
   assert.equal(Number((await page.locator('.results b').innerText()).split(' ')[0]),n)
   await page.screenshot({path:dir+'/'+name+'.png'})
  }
  for(const depth of [0,1,2,3,4]){
   const n=population.filter(x=>x.level>=2&&x.quality.depth===depth).length
   await visit('papers/?depth='+depth)
   assert.equal(parseInt(await page.locator('.results b').innerText()),n)
  }
  for(const flag of ['conference','journal','full','rated','seven','readable']){
   await visit('papers/?qualification='+flag)
   const n=population.filter(x=>x.level>=2&&(flag==='readable'?x.quality.readable:flag==='full'?x.evidence>='E2':flag==='seven'?x.quality?.Q?.score!=null:flag==='rated'?x.grade!=='U':x.venue_kind===flag)).length
   assert.equal(Number((await page.locator('.results b').innerText()).split(' ')[0]),n)
  }
  if(shell.collections){
   await page.setViewportSize({width:1440,height:900})
   const capture=async name=>page.screenshot({path:dir+'/'+name+'.png',animations:'disabled'})
   for(const key of ['venues/cvpr','venues/cvpr/2026','venues/miccai','venues/miccai/2026','venues/tpami','papers/topics/vision-foundation','papers/topics/world-models','papers/topics/medical-3d','papers/topics/hyperspectral','papers/topics/mllm']){
    if(!shell.collections[key])continue
    await visit(key+'/')
    assert.equal(await page.locator('main article').count(),shell.collections[key].count)
    await capture(key.startsWith('venues/cvpr/')?'cvpr-year':key.split('/').pop())
    await page.locator('main a[href*="collection="]').first().click()
    await page.waitForSelector('body[data-ready] .results')
    assert.equal(parseInt(await page.locator('.results b').innerText()),shell.collections[key].count)
    await page.goBack()
    await ready()
   }
   const target=population.find(x=>x.deep&&x.quality.Q.score!=null)
   if(target){
    const uri='papers/'+target.id+'/'
    await visit(uri)
    await page.locator('#reading').scrollIntoViewIfNeeded()
    assert.equal(await page.locator('#reading meter').count(),14)
    await capture('seven')
    await page.locator('#reading details').last().scrollIntoViewIfNeeded()
    await capture('deep')
    await plain.goto(base+uri)
    assert.ok((await plain.locator('main').innerText()).includes(target.deep.reviews[0].gap))
   }
   for(const mode of ['focus','trends','graph','matrix&pair=VA']){
    await visit('papers/?mode='+mode)
    if(mode==='graph')await page.locator('#research-map').scrollIntoViewIfNeeded()
    await capture(mode.split('&')[0]+'-v15')
    if(mode==='graph'){
     assert.ok(await page.locator('#research-map a').count()>1)
     assert.ok(await page.locator('#research-map .fact a').count()>0)
     assert.ok(await page.locator('#research-map a').count()<=50)
     const relation=page.locator('#research-map .fact a[href*="field="]').first()
     const value=new URL(await relation.getAttribute('href'),base).searchParams.get('value')
     await relation.click()
     await page.waitForSelector('body[data-ready] .results')
     assert.equal(new URL(page.url()).searchParams.get('value'),value)
     assert.ok(parseInt(await page.locator('.results b').innerText())>0)
     await page.goBack()
     await ready()
     assert.ok((await page.locator('#research-map').boundingBox()).height>=300)
     await page.locator('#plus').click()
     assert.notEqual(await page.locator('#research-map').getAttribute('viewBox'),'0 0 640 390')
     await page.locator('#reset-view').click()
     await page.locator('#research-map a').first().click()
     await page.waitForURL(/center=paper-/)
     await page.goBack()
     await ready()
    }
    if(mode.startsWith('matrix')&&await page.locator('.grid-scroll td a').count()){
     const cell=page.locator('.grid-scroll td a').first(),n=Number(await cell.innerText())
     await cell.click()
     await page.waitForSelector('body[data-ready] .results')
     assert.equal(parseInt(await page.locator('.results b').innerText()),n)
     await page.goBack()
    }
    for(const width of [320,375,390,430,768,1024,1366,1440,1920]){
     await page.setViewportSize({width,height:900})
     assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),mode+' '+width)
    }
    await page.setViewportSize({width:1440,height:900})
   }
   assert.deepEqual(network,[])
  }
  const featured=population.find(x=>x.level>=3)
  if(featured){
   await visit('papers/'+featured.id+'/')
   await page.locator('.detail .why').first().scrollIntoViewIfNeeded()
   await page.screenshot({path:dir+'/reason.png'})
  }
 }
 await plain.close()
 await ctx.close()
 console.log('PASS legacy',Object.keys(jobs).length,'home aliases, identity, anchor, deep paths, search, state, 404, JS off')
}

async function edition(browser,dir){
 const ctx=await browser.newContext({locale:'zh-CN',timezoneId:'Asia/Shanghai'})
 const page=await ctx.newPage(),errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.setDefaultTimeout(18000)
 const shell=await (await ctx.request.get(base+'start.json')).json()
 const i=shell.issues[0],daily=base+'daily/'
 const ready=()=>page.waitForSelector('body[data-ready] .issue-stats')
 await page.goto(daily)
 await ready()
 assert.ok((await page.locator('.issue-stats').innerText()).includes(i.day))
 const sourceKeys=Object.keys(shell.sources)
 const available=sourceKeys.filter(k=>{
  const state=shell.meta.health[k]
  return state?.statuses?.ok>0&&!(state.statuses.failed||state.statuses.partial||state.statuses.pending||state.gaps||state.limited)&&
   (!state.state||['empty','unchanged','normal'].includes(state.state))
 })
 assert.ok((await page.locator('header .health').textContent()).endsWith(available.length+'/'+sourceKeys.length))
 assert.equal(await page.locator('.issue-metrics a').count(),4)
 for(const [width,height] of [[1440,900],[390,844],[320,720]]){
  await page.setViewportSize({width,height})
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false)
  await page.screenshot({path:dir+'/daily-'+width+'.png'})
 }
 await page.setViewportSize({width:1366,height:768})
 const numbers={}
 for(const k of ['indexed','picks','resources','fulltext',...(i.stats.frontier?['frontier','versions']:[])]){
  const el=page.locator('.metric-'+k)
  if(!await el.isVisible())await page.locator('.issue-stats summary').click()
  const a=page.locator('.metric-'+k),expected=i.stats[k].length
  const n=String(expected||i.stats.status==='success'?expected:'—')
  assert.equal(await a.locator('b').innerText(),n)
  numbers[k]=n
  await a.click()
  await page.waitForSelector('body[data-ready] .results b, body[data-ready] .guide')
  assert.equal(new URL(page.url()).searchParams.get('issue'),i.day)
  assert.equal(new URL(page.url()).searchParams.get('metric'),k)
  if(n!=='—')assert.equal(parseInt(await page.locator('.results b').innerText()),expected)
  else assert.ok((await page.locator('main').innerText()).includes('统计仍在补充'))
  await page.goBack()
  await ready()
 }
 await page.goto(base)
 await page.waitForSelector('body[data-ready] .stats')
 if(i.day===await page.evaluate(()=>new Date(Date.now()+28800000).toISOString().slice(0,10)))
  assert.equal(await page.locator('.stats .papers strong').innerText(),numbers.indexed)
 await page.screenshot({path:dir+'/landing.png'})
 await page.goto(daily+i.day+'/')
 await ready()
 if(i.digest&&i.digest.columns.front?.length){
  const read=page.locator('.storyline.front a').first()
  await read.click()
  await page.waitForSelector('dialog .guidebox h1')
  await page.goBack()
  await page.waitForSelector('dialog',{state:'detached'})
  assert.equal(page.url(),daily+i.day+'/')
  assert.ok(await read.evaluate(el=>el===document.activeElement))
  await page.goForward()
  await page.waitForSelector('dialog .guidebox h1')
  await page.keyboard.press('Escape')
  await page.waitForSelector('dialog',{state:'detached'})
 }
 if(await page.locator('.scope a').count()>1){
  await page.locator('.scope a').nth(1).click()
  await page.waitForURL(/direction=/)
  await page.reload()
  await ready()
  await page.locator('.scope a').first().click()
 }
 await page.locator('[data-act=lang]').click()
 for(let j=0;j<2;j++)await page.locator('[data-act=theme]').click()
 await page.screenshot({path:dir+'/daily-en-dark.png'})
 assert.equal(await page.locator('html').getAttribute('lang'),'en')
 assert.equal(await page.locator('html').getAttribute('data-theme'),'moon')
 const noscript=await browser.newContext({javaScriptEnabled:false})
 const staticPage=await noscript.newPage()
 await staticPage.goto(daily+i.day+'/')
 assert.equal(await staticPage.locator('.issue-metrics a').count(),4)
 for(const [k,n] of Object.entries(numbers)){
  const el=staticPage.locator('a[href*="metric='+k+'"]')
  if(!await el.first().isVisible())await staticPage.locator('details summary').first().click()
  assert.ok((await el.first().innerText()).endsWith(' '+n))
 }
 await noscript.close()
 assert.deepEqual(errors,[])
 console.log('PASS issue',i.day,numbers)
 await ctx.close()
}

async function go(){
 const browser=await chromium.launch({channel:process.env.PF_BROWSER||'chrome',headless:true})
 try{
  fs.mkdirSync(dir,{recursive:true})
  await edition(browser,dir)
  if(process.env.PF_EDITION_ONLY)return
  await documents(browser,dir)
  if(process.env.PF_DOCS_ONLY)return
  const page=await browser.newPage({locale:'zh-CN',timezoneId:'Asia/Shanghai'})
  const errors=[]
  const assets=[]
  page.on('request',r=>assets.push(r.url()))
  page.on('pageerror',e=>errors.push(e.name+': '+e.message))
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,140))})
  page.on('response',r=>{if(r.status()>=400)errors.push(r.status()+' '+r.url())})
  page.setDefaultTimeout(15000)
  const widths=[[3440,1440],[2560,1440],[2048,1152],[1536,864],[1920,1080],[1440,900],[1366,768],[1024,768],[768,1024],[430,932],[414,896],[1280,800],[390,844],[375,812],[360,800],[320,720]]
  async function visit(k){
   const [name,query]=k.split('?')
   const href=base+(name==='home'?'':name+'/')+(query?'?'+query:'')
   const response=await page.goto(href,{timeout:45000})
   assert.equal(response.status(),200)
   await page.waitForSelector('body[data-ready] main h1')
   assert.equal(page.url(),href)
   assert.equal(await page.locator('main h1').count(),1)
   assert.equal(await page.locator('a[href^="#/"]').count(),0)
  }
  await page.setViewportSize({width:1440,height:900})
  for(const [k,f] of [['trending?platform=GitHub','github'],['trending?platform=Hugging+Face&type=models','hub-models'],['trending?platform=Hacker+News','hn'],['news?q='+encodeURIComponent('工业智能'),'industry']]){
   await visit(k)
   if(await page.locator('article').count())await shot(f)
  }
  await visit('trending')
  assert.equal(await page.locator('.periods a').count(),0)
  assert.equal(await page.locator('.hourly a').count(),24)
  assert.equal(await page.locator('.flash-filter .modes a').count(),4)
  await visit('trending?mode=hot')
  assert.equal(await page.locator('.periods a').count(),7)
  if(await page.locator('.signal').count()){
   const a=page.locator('.signal h3 a').first()
   const href=await a.getAttribute('href')
   await a.click()
   await page.waitForSelector('body[data-ready] .detail')
   await shot('trending-detail')
   await page.locator('.detail .star').click()
   await visit('saved?kind=trending')
   assert.equal(await page.locator('.signal h3 a').first().getAttribute('href'),href)
   await page.locator('.signal .star').first().click()
  }
  await page.locator('aside .brand').click()
  await page.waitForSelector('.stats')
  assert.equal(page.url(),base)
  assets.length=0
  await page.goto(base,{waitUntil:'networkidle',timeout:30000})
  console.log((await page.locator('body').innerText()).slice(0,230),errors)
  await page.waitForSelector('.stats')
  assert.ok(!assets.some(x=>x.endsWith('/start.json'))&&!assets.some(x=>x.endsWith('/catalog.json')||x.includes('/records/')))
  await page.locator('.brand img').evaluate(img=>img.decode())
  assert.ok(await page.locator('.brand img').evaluate(img=>img.naturalWidth>0))
  const featured=page.locator('main a[href*="/papers/paper-"]').first()
  if(await featured.count()){
   await featured.click()
   await page.waitForSelector('dialog .guidebox h1')
   await page.goBack()
   await page.waitForSelector('dialog',{state:'detached'})
   assert.ok(await featured.evaluate(el=>el===document.activeElement))
  }
  async function shot(name){await page.screenshot({path:dir+'/'+name+'.png',animations:'disabled'})}
  async function checkRail(){
   const rail=await page.locator('aside').evaluate(el=>{
    const main=el.querySelector('nav:first-of-type'),aux=el.querySelector('nav.bottom')
    const links=[...aux.querySelectorAll('a')],bounds=aux.getBoundingClientRect()
    const line=parseFloat(getComputedStyle(aux).borderTopWidth)
    return {
     top:main.firstElementChild.getBoundingClientRect().top-el.querySelector('.brand').getBoundingClientRect().bottom,
     line,before:bounds.top-main.lastElementChild.getBoundingClientRect().bottom,
     after:links[0].getBoundingClientRect().top-bounds.top-line,
     heights:links.map(a=>a.getBoundingClientRect().height)
    }
   })
   assert.equal(rail.top,page.viewportSize().height>=740?40:9)
   assert.equal(rail.line,1)
   assert.ok(rail.before>=24&&rail.before<=28,'Saved to divider: '+rail.before)
   assert.ok(rail.after>=12&&rail.after<=16,'Divider to GitHub: '+rail.after)
   assert.equal(rail.heights.length,4)
   assert.ok(rail.heights.every(h=>h>=40&&h<=44))
  }
  async function checkShortRail(){
   const viewport=page.viewportSize()
   await page.setViewportSize({...viewport,height:440})
   await checkRail()
   assert.ok(await page.locator('aside').evaluate(el=>{
    const last=el.querySelector('nav.bottom a:last-child')
    el.scrollTop=el.scrollHeight
    const visible=el.scrollTop>0&&last.getBoundingClientRect().bottom<=el.getBoundingClientRect().bottom
    el.scrollTop=0
    return visible
   }),'Feedback remains reachable in a short viewport')
   await page.setViewportSize(viewport)
  }
  for(const k of ['home','papers','news','trending','venues','code','daily','saved','thanks','mail','feedback','feedback?type=issue','papers/latest','papers/preprints','papers/conferences','papers/journals','papers?mode=matrix','daily/archive']){
   await visit(k)
   for(const [w,h] of widths){
    await page.setViewportSize({width:w,height:h})
    await page.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok))))
    await page.waitForFunction(()=>!document.querySelector('main[aria-busy]'))
    const extra=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
    if(w>1000){
     if(k==='home')await checkRail()
     const [a,b]=await Promise.all(['aside','.page'].map(sel=>page.locator(sel).boundingBox()))
     assert.ok(Math.abs(a.x-(w-b.x-b.width))<2,'centered frame at '+w)
     assert.ok(a.width>=190&&a.width<=200&&Math.abs(b.x-a.x-a.width-20)<1,'rail geometry at '+w)
    }
    if(extra>1)errors.push('overflow '+k+' '+w+' +'+extra)
    if(w===1440&&['home','papers','news','trending','daily','code','venues','daily/archive'].includes(k))await shot(k.replace('daily/',''))
    if(w===1440&&k==='papers?mode=matrix')await shot('matrix')
    if(w===390&&['home','papers','daily','trending'].includes(k))await shot('mobile-'+k)
   }
   console.log('layout',k,widths.length,errors.slice(-2))
  }
  await page.setViewportSize({width:360,height:800})
  await visit('daily')
  await page.waitForSelector('.toc button')
  await page.locator('.toc button').last().click()
  assert.ok(await page.evaluate(()=>scrollY>50))
  await visit('news')
  async function chooseRankedOrArchive(){
   const ranked=page.locator('.story')
   if(await ranked.count()){
    assert.equal(await ranked.locator('.story-blurb').count(),await ranked.count())
    return ranked.first()
   }
   await page.getByText('本窗口暂无合格事件',{exact:true}).waitFor()
   await page.locator('.title a[href*="mode=archive"]').click()
   await page.waitForSelector('.report')
   return page.locator('.report').first()
  }
  const firstStory=await chooseRankedOrArchive()
  const currentNews=page.url()
  await firstStory.locator('[data-act=quick]').click()
  const popup=page.locator('dialog.event-reader')
  await popup.locator('.event-tabs a[href*="tab=timeline"]').click()
  const totalReports=await popup.locator('.chron li').count()
  assert.ok(totalReports>0)
  await popup.locator('.by-kind a').nth(1).click()
  const filtered=await popup.locator('.chron li').count()
  assert.ok(filtered>0&&filtered<=totalReports)
  await popup.locator('.event-tabs a[href*="tab=history"]').click()
  await popup.locator('.periods a').first().click()
  assert.equal(await popup.locator('.periods .selected').innerText(),'1 h')
  const wasSaved=await popup.locator('.star').getAttribute('class')
  await popup.locator('.star').click()
  assert.notEqual(await popup.locator('.star').getAttribute('class'),wasSaved)
  await popup.locator('.star').click()
  await page.keyboard.press('Escape')
  await popup.waitFor({state:'detached'})
  assert.equal(await firstStory.locator('.star').getAttribute('class'),wasSaved)
  assert.equal(page.url(),currentNews)
  await page.locator('article h3 a').first().click()
  await page.waitForSelector('body[data-ready] .detail')
  await page.setViewportSize({width:1440,height:900})
  await shot('news-detail')
  await page.setViewportSize({width:360,height:800})
  await visit('code')
  await page.locator('article h3 a').first().click()
  await page.waitForSelector('body[data-ready] .detail')
  await visit('papers?mode=matrix')
  await page.waitForSelector('.rank')
  assert.equal(await page.locator('.matrix a').count(),30)
  const count=await page.locator('.matrix a').first().innerText()
  await page.locator('.matrix a').first().click()
  await page.waitForSelector('body[data-ready] .results b')
  assert.equal((await page.locator('.results b').innerText()).split(' ')[0],count)
  await visit('papers?mode=matrix&days=90')
  await page.waitForSelector('.rank')
  assert.equal(await page.locator('.bars a').count(),90)
  const first=await page.locator('.rank b').first().innerText()
  await page.locator('.rank').first().click()
  await page.waitForSelector('body[data-ready] .results b')
  assert.equal((await page.locator('.results b').innerText()).split(' ')[0],first)
  await page.locator('.mobile').click()
  await checkRail()
  await checkShortRail()
  assert.equal(await page.locator('nav:first-of-type a').count(),7)
  assert.equal(await page.locator('nav.bottom a').count(),4)
  assert.deepEqual(await page.locator('aside nav:first-of-type a').allInnerTexts(),['总览','今日日报','热点新闻','实时快讯','学术论文','开源资源','我的收藏'])
  await page.locator('nav a[href$="/daily/"]').click()
  await page.waitForSelector('.discovery a[href$="/daily/archive/"]')
  assert.equal(await page.locator('.discovery a').count(),2)
  await page.locator('.mobile').click()
  await page.locator('aside [data-section=papers]').click()
  const checkPapers=async (slug,labels=['最新','发现','预印','会议','期刊','探索'])=>{
   const path='papers/'+(slug?slug+'/':'')
   await page.waitForURL(base+path)
   await page.waitForSelector('body[data-ready] main [data-paper-nav]')
   assert.deepEqual(await page.locator('[data-paper-tab]').allInnerTexts(),labels)
   assert.equal(await page.locator('[data-paper-tab].selected[aria-current=page]').getAttribute('data-paper-tab'),slug)
   assert.equal(await page.locator('aside .active[aria-current=page]').getAttribute('data-section'),'papers')
  }
  await checkPapers('latest')
  await page.waitForSelector('#stream-date')
  await page.locator('[data-paper-tab=""]').click()
  await checkPapers('')
  await page.goBack()
  await checkPapers('latest')
  await page.goForward()
  await checkPapers('')
  await page.reload()
  await checkPapers('')
  await page.locator('select[name=A]').selectOption('A01')
  await page.waitForURL(/A=A01/);await page.waitForSelector('body[data-ready]')
  await page.locator('select[name=B]').selectOption('B02')
  await page.waitForURL(/B=B02/);await page.waitForSelector('body[data-ready]')
  const title=await page.locator('article h3 a').first().innerText()
  await page.locator('article .star').first().click()
  await page.locator('article h3 a').first().click()
  await page.waitForSelector('body[data-ready] .detail')
  await page.reload()
  await page.waitForSelector('body[data-ready] .detail')
  assert.equal(await page.locator('h1').innerText(),title)
  await page.locator('[data-act=read]').click()
  await page.goBack()
  await page.waitForSelector('body[data-ready] select[name=B]')
  assert.equal(await page.locator('select[name=B]').inputValue(),'B02')
  await page.setViewportSize({width:1440,height:900})
  await visit('saved')
  await page.waitForSelector('.star.on')
  assert.equal(await page.locator('article h3 a').first().innerText(),title)
  await shot('saved')
  await visit('papers')
  await page.waitForSelector('body[data-ready] .gallery .tile')
  await checkPapers('')
  for(const group of ['latest','preprints','conferences','journals','explore']){
   await page.locator('.discovery a[href$="/papers/'+group+'/"]').click()
   // Static navigation can be visible before the publication index is hydrated.
   await page.waitForSelector('body[data-ready] .discovery .selected[href$="/papers/'+group+'/"]')
   assert.equal(await page.locator('aside nav:first-of-type a').count(),7)
   if(group==='latest'){
    const day=await page.locator('#stream-date').inputValue()
    const count=await page.evaluate(d=>papers.filter(x=>x.indexedDay===d).length,day)
    assert.equal(parseInt(await page.locator('.results b').innerText()),count)
   }
   if(['preprints','conferences','journals'].includes(group)){
    const n=await page.evaluate(k=>papers.filter(p=>p.publication===k).length,group.slice(0,-1))
    assert.equal(parseInt(await page.locator('.results b').innerText()),n)
    assert.equal(await page.locator('main h1.sr-only').count(),1)
    const toggle=page.locator('.strip button')
    if(await toggle.isVisible()){
     await toggle.click()
     await page.waitForSelector('.strip button[aria-expanded=true]')
     assert.equal(await page.locator('#outlet-list a[inert]').count(),0)
     await toggle.click()
     assert.ok(await page.locator('#outlet-list a[inert]').count())
    }
   }
   if(group==='preprints'){
    await page.locator('#outlet-list a[href*="venue=arXiv"]').first().click()
    await page.waitForURL(/venue=arXiv/);await page.waitForSelector('body[data-ready]')
    for(const label of await page.locator('.tile > small:first-of-type').allTextContents())assert.match(label,/arXiv/)
   }
   if(group==='journals'){
    await page.locator('.outlets a[href*="rank=Q1"]').first().click()
    await page.waitForURL(/rank=Q1/);await page.waitForSelector('body[data-ready]')
    for(const label of await page.locator('.tile > small:first-of-type').allTextContents())assert.match(label,/Q1/)
   }
  }
  await visit('papers')
  await page.waitForSelector('body[data-ready] .gallery .tile')
  const firstTile=page.locator('.tile .read-paper').first()
  const address=await firstTile.evaluate(a=>a.pathname)
  await firstTile.click()
  await page.waitForSelector('.reader .guidebox #record')
  assert.ok(page.url().endsWith(address))
  await page.keyboard.press('ArrowRight')
  await page.waitForFunction(s=>!location.pathname.endsWith(s),address)
  await page.keyboard.press('ArrowLeft')
  await page.waitForFunction(s=>location.pathname.endsWith(s),address)
  await page.waitForSelector('.reader .guidebox #record')
  await page.keyboard.press('Escape')
  await page.waitForSelector('.reader',{state:'detached'})
  await page.goForward()
  await page.waitForSelector('.reader .guidebox')
  await page.locator('.reader .close-reader').click()
  await page.waitForSelector('.reader',{state:'detached'})
  await page.locator('[data-act=display]').click()
  await page.waitForSelector('article .cite')
  await visit('papers?analysis=completed&sort=priority')
  await page.waitForSelector('body[data-ready] .results')
  if(await page.locator('article .reading').count()){
   await page.locator('.interests summary').click()
   await page.locator('[data-act=interest]').first().click()
   assert.equal(await page.locator('[data-act=interest].chosen').count(),1)
   await page.locator('.interests summary').click()
   await shot('reading-list')
   await page.locator('article h3 a').first().click()
   await page.waitForSelector('.detail .ai')
   assert.ok((await page.locator('.detail details p').first().innerText()).length>50)
   await shot('analysis')
   await page.locator('.detail details').first().evaluate(x=>x.scrollIntoView({block:'center'}))
   await shot('translation')
   await page.locator('#evidence').evaluate(x=>x.scrollIntoView({block:'center'}))
   await shot('assessment')
   await page.setViewportSize({width:360,height:800})
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
   await page.setViewportSize({width:1440,height:900})
   await visit('papers?evidence=E2')
   await page.waitForSelector('body[data-ready] .results')
   if(await page.locator('article h3 a').count()){
    await page.locator('article h3 a').first().click()
    await page.waitForSelector('.review details')
    await page.locator('.review details summary').first().click()
    await page.locator('.review').evaluate(el=>el.scrollIntoView({block:'center'}))
    await shot('full-review')
   }
   await visit('papers?q='+encodeURIComponent('图像'))
   await page.waitForSelector('body[data-ready] .results')
   assert.ok(await page.locator('article').count()>0)
   await visit('papers?analysis=completed&level=4')
   await page.waitForSelector('body[data-ready] .results')
   assert.ok(await page.locator('article .reading').count()>0)
   assert.equal(await page.locator('select[name=level]').inputValue(),'4')
   await visit('papers?analysis=title_only')
   await page.waitForSelector('body[data-ready] .results')
   if(await page.locator('article h3 a').count()){
    await page.locator('article h3 a').first().click()
    await page.waitForSelector('.detail .basis-note')
    assert.ok((await page.locator('.detail .ai').innerText()).includes('仅依据题名'))
    assert.equal(await page.locator('.detail details:not(.review details)').count(),0)
   }
   await visit('papers?analysis=edited')
   await page.waitForSelector('body[data-ready] .results')
   if(await page.locator('article h3 a').count()){
    await page.locator('article h3 a').first().click()
    await page.waitForSelector('body[data-ready] .detail details')
    assert.equal(await page.locator('.detail .ai').count(),0)
    assert.ok((await page.locator('.detail details summary').first().innerText()).includes('校订稿'))
    await shot('edited')
   }
   console.log('Verified AI details, preferences and Chinese search')
  }
  await visit('saved')
  await page.waitForSelector('.star.on')
  const before=await page.evaluate(()=>JSON.parse(localStorage.getItem('pf1')))
  assert.ok(before.saved.length&&before.read.length)
  const [exp]=await Promise.all([page.waitForEvent('download'),page.locator('[data-act=export]').click()])
  const data=JSON.parse(fs.readFileSync(await exp.path(),'utf8'))
  assert.deepEqual(data.saved,before.saved)
  const accepted=new Promise((resolve,reject)=>page.once('dialog',d=>d.accept().then(resolve,reject)))
  data.saved.push('unresolved-test-record')
  const pick=page.waitForEvent('filechooser')
  await page.locator('[data-act=import]').click()
  await (await pick).setFiles({name:'library.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))})
  await accepted
  await page.waitForFunction(()=>JSON.parse(localStorage.getItem('pf1')).saved.includes('unresolved-test-record'))
  await page.reload()
  await page.waitForSelector('.star.on')
  assert.deepEqual(await page.evaluate(()=>JSON.parse(localStorage.getItem('pf1')).saved),data.saved)
  await page.locator('article h3 a').first().click()
  await page.waitForSelector('body[data-ready] #record')
  await shot('detail')
  await page.context().grantPermissions(['clipboard-read','clipboard-write'])
  await page.locator('[data-act=copy]').click()
  assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/https?:/)
  await visit('papers?mode=matrix&series=B02')
  await page.waitForSelector('.bars a')
  const point=page.locator('.bars a').last(), expected=(await point.getAttribute('title')).split(' · ').at(-1)
  await point.click()
  await page.waitForSelector('body[data-ready] .results b')
  assert.equal((await page.locator('.results b').innerText()).split(' ')[0],expected)
  await visit('daily/archive')
  await page.waitForSelector('article a')
  await visit('code')
  await page.waitForSelector('select[name=resource]')
  await page.locator('select[name=resource]').selectOption('models')
  await page.waitForURL(/resource=models/);await page.waitForSelector('body[data-ready]')
  assert.ok(await page.locator('article, .empty').count())
  await visit('papers')
  await page.waitForSelector('[data-act=density]')
  await page.locator('[data-act=density]').click()
  await page.waitForSelector('body.compact')
  await page.locator('[data-act=density]').click()
  await visit('papers?q=NoSuchRecord_000000000')
  await page.waitForSelector('.empty')
  await visit('papers?page=2')
  await page.waitForSelector('.pager')
  assert.ok((await page.locator('.pager b').innerText()).startsWith('2 /'))
  await page.locator('#find input').fill('vision -excluded')
  await page.locator('#find input').press('Enter')
  await page.waitForURL(/\/search\//)
  await page.waitForSelector('body[data-ready] article h3')
  await page.locator('[data-act=lang]').click()
  await page.locator('[data-act=theme]').click()
  await page.locator('[data-act=theme]').click()
  await page.setViewportSize({width:1366,height:768})
  await visit('home')
  await page.waitForSelector('.hero')
  await shot('dark')
  await page.locator('aside [data-section=papers]').click()
  await checkPapers('latest',['Latest','Discover','Preprints','Conferences','Journals','Explore'])
  await page.reload()
  await checkPapers('latest',['Latest','Discover','Preprints','Conferences','Journals','Explore'])
  await visit('home')
  await checkRail()
  await checkShortRail()
  assert.deepEqual(await page.locator('aside nav:first-of-type a').allInnerTexts(),['Overview','Daily Digest','Top Stories','Live Feed','Papers','Open Source','My Library'])
  assert.equal(await page.locator('html').getAttribute('lang'),'en')
  assert.equal(await page.locator('html').getAttribute('data-theme'),'moon')
  assert.deepEqual(errors,[])
  await visit('papers')
  await page.waitForSelector('article')
  if(await page.locator('.gallery').count())await page.locator('[data-act=display]').click()
  await page.locator('article .cite summary').first().click()
  for(const [act,ext] of [['bib','.bib'],['ris','.ris']]){
   const [download]=await Promise.all([page.waitForEvent('download'),page.locator('[data-act='+act+']').first().click()])
   assert.ok(download.suggestedFilename().endsWith(ext))
  }
  await page.locator('[data-act=queue]').first().click()
  await visit('saved?mode=queue')
  await page.waitForSelector('article')
  await visit('daily')
  await page.waitForSelector('[data-act=md]')
  const [md]=await Promise.all([page.waitForEvent('download'),page.locator('[data-act=md]').click()])
  assert.ok(md.suggestedFilename().endsWith('.md'))
  await visit('feedback')
  await page.waitForSelector('#letter')
  const compose=page.locator('#compose')
  const submit=compose.locator('button[type=submit]')
  const boardEnabled=await page.locator('meta[name=board-api]').count()>0
  async function checkEditor(kind,max){
   await page.waitForSelector('#compose[data-kind="'+kind+'"]')
   assert.deepEqual(await compose.locator('input, textarea, select').evaluateAll(nodes=>nodes.map(n=>[n.id,n.required])),[['nickname',false],['letter',true]])
   assert.equal(await compose.locator('#subject').count(),0)
   assert.match(await page.locator('#letters').innerText(),new RegExp(' / '+max+'$'))
  }
  await checkEditor('message',1000)
  assert.equal(await page.locator('main a[href*="/issues"]').count(),0)
  assert.ok(await submit.isDisabled())
  assert.ok(await page.locator('#erase').isHidden())
  await page.fill('#letter','视觉研究'.repeat(250))
  assert.equal(await page.locator('#letters').innerText(),'1000 / 1000')
  assert.equal(await submit.isEnabled(),boardEnabled)
  assert.ok(await page.locator('#erase').isVisible())
  await page.locator('#compose .tabs a').last().click()
  await checkEditor('issue',2000)
  assert.equal(await page.locator('#letters').innerText(),'0 / 2000')
  assert.ok(await submit.isDisabled())
  await page.fill('#letter','   ')
  assert.ok(await submit.isDisabled())
  await page.fill('#letter','视觉研究'.repeat(500))
  assert.equal(await page.locator('#letters').innerText(),'2000 / 2000')
  assert.equal(await submit.isEnabled(),boardEnabled)
  await page.fill('#letter','视觉研究'.repeat(500)+'🌊')
  assert.equal(await page.locator('#letters').innerText(),'2001 / 2000')
  assert.ok(await submit.isDisabled())
  const feed=page.locator('.board-feed')
  assert.equal(await feed.locator('.pills, a[href*="status="]').count(),0)
  assert.equal(await feed.locator('.tabs').count(),1)
  assert.deepEqual(await feed.locator('.tabs a [data-total]').evaluateAll(nodes=>nodes.map(n=>n.dataset.total)),['all','message','issue'])
  assert.equal(await feed.locator('.tabs a.selected [data-total]').getAttribute('data-total'),'issue')
  assert.deepEqual(await feed.locator('#post-sort option').evaluateAll(nodes=>nodes.map(n=>n.value)),['','replies','popular'])
  for(const unsafe of ['private'+'@'+'example.org','<b>unsafe</b>']){
   await page.fill('#letter',unsafe)
   assert.ok(await submit.isDisabled())
   assert.match(await page.locator('#letters').innerText(),(await page.evaluate(()=>document.documentElement.lang)).startsWith("en")?/sensitive text/:/敏感/)
   assert.equal(await page.locator('.writeup b').count(),0)
  }
  await page.fill('#letter','Draft 🌊')
  assert.equal(await submit.isEnabled(),boardEnabled)
  assert.equal(await page.locator('#letters').innerText(),'7 / 2000')
  await page.locator('#compose .tabs a').first().click()
  await checkEditor('message',1000)
  assert.equal(await page.locator('#letter').inputValue(),'视觉研究'.repeat(250))
  await page.click('#erase')
  assert.equal(await page.locator('#letter').inputValue(),'')
  assert.ok(await page.locator('#erase').isHidden())
  await page.locator('#compose .tabs a').last().click()
  await checkEditor('issue',2000)
  assert.equal(await page.locator('#letter').inputValue(),'Draft 🌊')
  assert.equal(await submit.isEnabled(),boardEnabled)
  if(!await page.locator('meta[name=board-api]').count())assert.match(await page.locator('#board-state').innerText(),(await page.evaluate(()=>document.documentElement.lang)).startsWith("en")?/board is offline/:/尚未连接/)
  await page.reload()
  await page.waitForSelector('#letter')
  assert.equal(await page.locator('#letter').inputValue(),'')
  const oldIssue=new URL('feedback/?type=issue&filter=issue&status=resolved&sort=popular',base)
  const start=assets.length
  await page.goto(oldIssue.href)
  await checkEditor('issue',2000)
  oldIssue.searchParams.delete('status')
  assert.equal(page.url(),oldIssue.href)
  assert.equal(await feed.locator('#post-sort').inputValue(),'popular')
  assert.equal(await feed.locator('.pills').count(),0)
  if(await page.locator('meta[name=board-api]').count()){
   await page.waitForSelector('#posts > *')
   const reads=assets.slice(start).map(u=>new URL(u)).filter(u=>u.pathname==='/posts')
   assert.ok(reads.length>0)
   assert.ok(reads.every(u=>u.searchParams.get('type')==='issue'&&!u.searchParams.has('status')))
  }
  await feed.locator('a:has([data-total=message])').click()
  assert.equal(await feed.locator('#post-sort').inputValue(),'popular')
  assert.equal(await feed.locator('a.selected [data-total]').getAttribute('data-total'),'message')
  await feed.locator('#post-sort').selectOption('replies')
  assert.equal(new URL(page.url()).searchParams.get('sort'),'replies')
  assert.equal(new URL(page.url()).searchParams.has('status'),false)
  await visit('feedback?tab=updates')
  await page.locator('.logbook details').filter({hasText:'V1.10.0'}).locator('summary').click()
  await page.waitForSelector('.logbook a[href*="/releases/tag/V1.10.0"]')
  await page.goto(base+'news/?mode=hot&hours=720')
  await page.waitForSelector('body[data-ready] main h1')
  assert.equal(new URL(page.url()).searchParams.has('hours'),false)
  await chooseRankedOrArchive()
  await page.waitForSelector('article')
  await page.locator('article h3 a').first().click()
  await page.waitForSelector('body[data-ready] section.detail')
  assert.deepEqual(errors,[])
  const broken=await browser.newPage()
  await broken.route('**/start.json',r=>r.abort())
  await broken.goto(base)
  await broken.waitForSelector('body[data-ready] .stats')
  await broken.goto(base+'papers/?q=test')
  await broken.waitForSelector('main [data-paper-nav]')
  await broken.getByText('目录加载失败').waitFor({timeout:8000})
  await broken.unroute('**/start.json')
  await broken.locator('[data-act=retry]').click()
  await broken.waitForSelector('body[data-ready] .results')
  await broken.close()
  console.log('PASS browser interactions, no overflow or console errors')
 }finally{await browser.close()}
}
go().catch(e=>{console.error(e.message.slice(0,700),String(e.stack).match(/browser.cjs:\d+:\d+/g));process.exitCode=1})
