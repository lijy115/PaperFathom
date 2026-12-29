// Run from the project root with an existing build directory as the first argument.
// Every browser request is intercepted. The only writable store is in-memory SQLite.
const {chromium}=require('playwright')
const {spawn}=require('node:child_process')
const {createInterface}=require('node:readline')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const path=require('node:path')
const channel=process.env.PF_BROWSER||'chrome',folder='data/live/v231/ownership/'
const site='http://127.0.0.1:8794',worker='http://127.0.0.1:8795',board=site+'/PaperFathom/feedback/'
let stage='setup'

function fixture(){
 const child=spawn(process.execPath,['tests/board.mjs','--ownership-fixture'],{stdio:['pipe','pipe','ignore'],windowsHide:true})
 const pending=[]
 createInterface({input:child.stdout}).on('line',line=>{
  const next=pending.shift()
  if(!next)return
  clearTimeout(next.timer)
  try{next.resolve(JSON.parse(line))}catch{next.reject(Error('fixture protocol'))}
 })
 const call=req=>new Promise((resolve,reject)=>{
  pending.push({resolve,reject,timer:setTimeout(()=>reject(Error('fixture timeout')),10000)})
  child.stdin.write(JSON.stringify(req)+'\n')
 })
 const admin=async payload=>{
  const query={admin:true,method:'GET',path:'/admin?view=dashboard'}
  const snapshot=await call(query)
  assert.equal(snapshot.status,200)
  if(!payload)return snapshot.body
  const res=await call({admin:true,method:'POST',path:'/admin',payload:{...payload,revision:snapshot.body.revision}})
  assert.equal(res.status,200)
 }
 return {call,admin,close:()=>child.stdin.end()}
}

function assets(){
 const dir=process.argv[2]||'site'
 assert.ok(!path.isAbsolute(dir)&&!dir.includes('..'))
 const read=name=>fs.readFileSync(name,'utf8')
 let html=read(path.join(dir,'feedback/index.html'))
 const api=html.match(/name="board-api" content="([^"]+)"/)?.[1]
 assert.ok(api,'A configured feedback build is required.')
 html=html.replaceAll(api,worker).replace(/data-sitekey="[^"]+"/,'data-sitekey="isolated"')
 return new Map([
  ['/PaperFathom/feedback/',['text/html',html]],
  ['/PaperFathom/app.js',['text/javascript',read('web/app.js')]],
  ['/PaperFathom/style.css',['text/css',read('web/style.css')]],
  ['/PaperFathom/mark.svg',['image/svg+xml',read('web/mark.svg')]],
  ['/PaperFathom/start.json',['application/json',read(path.join(dir,'start.json'))]]
 ])
}

async function visitor(browser,db,files){
 const ctx=await browser.newContext({viewport:{width:1440,height:970},serviceWorkers:'block',
  locale:'zh-CN',timezoneId:'Asia/Shanghai',colorScheme:'light'})
 const user={errors:0,drop:false,posts:0,blocked:0}
 await ctx.addInitScript(()=>{
  window.turnstile={
   render(_,options){
    if(options.action!=='feedback'||options.sitekey!=='isolated')throw Error('unexpected verification')
    queueMicrotask(()=>options.callback('test-only'))
    return 1
   },remove(){}
  }
 })
 await ctx.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url()),method=req.method()
  const file=files.get(url.pathname)
  if(url.origin===site&&file&&method==='GET')return route.fulfill({contentType:file[0]+'; charset=utf-8',body:file[1]})
  if(url.origin!==worker||url.pathname!=='/posts'||!['OPTIONS','GET','POST'].includes(method)){
   user.blocked++
   return route.abort()
  }
  const headers={'Access-Control-Allow-Origin':site,'Access-Control-Allow-Headers':'Content-Type, X-PF-Visitor',
   'Access-Control-Allow-Methods':'GET, POST, OPTIONS','Cache-Control':'no-store'}
  if(method==='OPTIONS')return route.fulfill({headers,status:204})
  const visitor=req.headers()['x-pf-visitor']
  if(!/^[a-f0-9]{64}$/.test(visitor)||req.url().includes(visitor))user.errors++
  if(user.key&&user.key!==visitor)user.errors++
  user.key=visitor
  const payload=method==='POST'?req.postDataJSON():undefined
  if(payload){
   user.posts++
   if(payload.challenge!=='test-only')user.errors++
  }
  const result=await db.call({method,path:url.pathname+url.search,payload,visitor})
  if(result.status!==200&&!(result.status===409&&user.race&&payload?.id===user.race))user.errors++
  if(JSON.stringify(result.body).includes(visitor))user.errors++
  if(user.drop&&payload?.action==='edit'&&result.status===200){
   user.drop=false
   return route.abort('connectionfailed')
  }
  return route.fulfill({headers,status:result.status,json:result.body})
 })
 const page=await ctx.newPage()
 page.setDefaultTimeout(8000)
 page.on('pageerror',()=>user.errors++)
 page.on('console',m=>{
  if(m.type()==='error'&&!m.text().includes('net::ERR_CONNECTION_FAILED')&&!(user.race&&m.text().includes('409')))user.errors++
 })
 user.page=page
 user.open=async suffix=>{
  await page.goto(board+(suffix||''))
  await page.waitForSelector('#posts > *')
  assert.ok(user.key&&!page.url().includes(user.key))
  assert.ok(await page.evaluate(()=>!localStorage.getItem('pf1')?.includes(localStorage.getItem('pf-visitor-v1'))))
 }
 user.request=(payload,query='')=>db.call({method:payload?'POST':'GET',path:'/posts'+query,visitor:user.key,
  payload:payload?{challenge:'test-only',...payload}:undefined})
 return user
}

const card=(p,id)=>p.locator('#posts [data-id="'+id+'"]').first()
const menu=(p,id)=>p.locator('[data-board=menu][data-post="'+id+'"]')
const option=(p,name)=>p.locator('#owner-menu [data-board="'+name+'"]')
const shot=async(p,name)=>{
 await p.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))
 assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
 await p.screenshot({path:folder+channel+'-visitor-'+name+'.png',animations:'disabled'})
}
async function write(p,action,click){
 const [res]=await Promise.all([
  p.waitForResponse(r=>r.url().startsWith(worker+'/posts')&&r.request().method()==='POST'&&
   r.request().postDataJSON().action===action,{timeout:9000}),click()
 ])
 assert.equal(res.status(),200)
 return res.json()
}
async function compose(p,kind,text){
 await p.locator('#nickname').fill('海风')
 await p.locator('#letter').fill(text)
 const saved=await write(p,kind,()=>p.locator('#compose [type=submit]').click())
 await menu(p,saved.id).waitFor()
 return saved.id
}
async function edit(p,id,text,drop=false){
 await menu(p,id).click()
 await option(p,'edit').click()
 const form=p.locator('form[data-edit]')
 await form.locator('textarea').fill(text)
 const click=()=>form.locator('button[type=submit]').click()
 if(drop)await click()
 else await write(p,'edit',click)
 await form.waitFor({state:'hidden'})
}
async function remove(p,id,inspect=false){
 await menu(p,id).click()
 await option(p,'delete').click()
 const dialog=p.locator('dialog#own-delete[open]')
 await dialog.waitFor()
 if(inspect){
  assert.ok(await dialog.locator('button[value=cancel]').evaluate(n=>n===document.activeElement))
  await shot(p,'confirm')
  await p.keyboard.press('Escape')
  await dialog.waitFor({state:'hidden'})
  await menu(p,id).click()
  await option(p,'delete').click()
 }
 await write(p,'delete_own',()=>dialog.locator('button[value=delete]').click())
 await dialog.waitFor({state:'hidden'})
}

async function exercise(browser,db){
 const files=assets()
 const a=await visitor(browser,db,files),b=await visitor(browser,db,files)
 const A=a.page,B=b.page
 const record=async(user,id)=>(await user.request(null,'?id='+id)).body.rows[0]
 const old='隔离验收 · 希望增加医学影像专题。',changed='隔离验收 · 希望增加医学影像与遥感专题。🌊\n方便按方向查找论文。'
 stage='identities'
 await a.open()
 const id=await compose(A,'message',old)
 await card(A,id).locator('[data-me]').waitFor()
 await card(A,id).locator('.anon-avatar').waitFor()
 await b.open()
 assert.ok(a.key!==b.key)
 assert.equal(await menu(B,id).count(),0)
 const first=await record(a,id)
 assert.ok(first.mine&&first.tag&&!(await record(b,id)).mine)
 stage='same nickname and two tabs'
 const second=await compose(B,'message','隔离验收 · 增加会议日历。')
 const sameName=await record(b,second)
 assert.ok(sameName.mine&&sameName.tag!==first.tag&&sameName.nickname===first.nickname)
 for(const action of ['edit','delete_own']){
  const denied=await b.request({action,id,...(action==='edit'?{content:'修改'}:{})})
  assert.ok([403,404,409].includes(denied.status))
 }
 assert.deepEqual(await record(a,id),first)
 const tab=await B.context().newPage()
 tab.setDefaultTimeout(8000)
 await tab.goto(board)
 const tabs=[B,tab]
 for(const [index,p] of tabs.entries()){
  await menu(p,second).click()
  await option(p,'edit').click()
  await p.locator('form[data-edit] textarea').fill('隔离验收 · 会议日历 '+index)
 }
 b.race=second
 const outcomes=await Promise.all(tabs.map(async p=>{
  const [response]=await Promise.all([
   p.waitForResponse(r=>r.url().startsWith(worker+'/posts')&&r.request().method()==='POST'),
   p.locator('form[data-edit] [type=submit]').click()
  ])
  return response.status()
 }))
 assert.deepEqual(outcomes.sort(),[200,409])
 assert.ok((await record(b,second)).edited_at)
 await tab.close()
 await b.open()
 b.race=null
 await remove(B,second)
 await b.open()
 assert.equal(await card(B,second).count(),0)
 stage='visitor and official reply'
 await write(B,'like',()=>B.locator('[data-board=like]').first().click())
 await B.waitForFunction(()=>document.querySelector('[data-board=like]')?.innerText.includes('1'))
 await B.locator('[data-board=reply]').first().click()
 const replyForm=B.locator('form[data-reply]')
 await replyForm.locator('textarea').fill('隔离验收 · 我也希望按方向浏览。')
 const reply=await write(B,'reply',()=>replyForm.locator('[type=submit]').click())
 await menu(B,reply.id).waitFor()
 const official='隔离验收 · 已收到建议。'
 await db.admin({action:'reply',id,content:official})
 await a.open()
 await card(A,id).getByText(official.normalize('NFKC')).waitFor()
 assert.equal(await menu(A,reply.id).count(),0)
 assert.equal(await menu(A,id).count(),1)
 assert.equal((await record(a,id)).reply_count,2)
 stage='inbox'
 await A.locator('[data-inbox]').click()
 await A.locator('[data-alert]').first().waitFor()
 assert.equal(await A.locator('[data-alert]').count(),2)
 await shot(A,'inbox')
 await A.locator('[data-mark]').first().click()
 await A.locator('[data-read-all]').click()
 await a.open()
 assert.ok(await A.locator('[data-unread]').first().isHidden()||Number(await A.locator('[data-unread]').first().innerText())===0)
 stage='mine'
 await A.locator('[data-mine]').click()
 await A.waitForURL(/filter=mine/)
 await menu(A,id).waitFor()
 await shot(A,'mine')
 await B.locator('[data-mine]').click()
 await B.waitForURL(/filter=mine/)
 await menu(B,reply.id).waitFor()
 assert.equal(await menu(B,id).count(),0)
 stage='menu'
 await menu(A,id).press('Enter')
 await option(A,'edit').waitFor()
 await shot(A,'menu')
 await A.keyboard.press('Escape')
 await option(A,'edit').waitFor({state:'hidden'})
 await menu(A,id).click()
 await A.locator('#nickname').click()
 await option(A,'edit').waitFor({state:'hidden'})
 stage='cancel and validation'
 await menu(A,id).click()
 await option(A,'edit').click()
 const editor=A.locator('form[data-edit]'),field=editor.locator('textarea'),save=editor.locator('[type=submit]')
 assert.equal(await field.inputValue(),first.content)
 assert.ok(await save.isDisabled())
 await field.fill('   ')
 assert.ok(await save.isDisabled())
 await field.fill('海'.repeat(1001))
 assert.ok(await save.isDisabled()||Array.from(await field.inputValue()).length===1000)
 await field.fill(changed)
 await field.scrollIntoViewIfNeeded()
 await shot(A,'editor')
 await A.locator('[data-board=cancel-edit]').click()
 assert.equal(a.posts,1)
 assert.ok((await record(a,id)).can_edit)
 stage='edit and persistence'
 await edit(A,id,changed)
 await card(A,id).locator('[data-edited]').first().waitFor()
 assert.ok((await card(A,id).textContent()).includes('医学影像与遥感'))
 await shot(A,'edited')
 const after=await record(a,id)
 assert.equal(after.created_at,first.created_at)
 assert.equal(after.tag,first.tag)
 assert.equal(after.reply_count,2)
 assert.equal(after.like_count,1)
 assert.ok(after.edited_at&&!after.can_edit)
 await a.open()
 await menu(A,id).click()
 assert.equal(await option(A,'edit').count(),0)
 await option(A,'copy').waitFor()
 await option(A,'delete').waitFor()
 await A.keyboard.press('Escape')
 await b.open()
 assert.ok((await card(B,id).innerText()).includes('医学影像与遥感'))
 assert.ok((await record(b,id)).replies.some(r=>r.mine&&r.tag!==first.tag))
 stage='ownership enforcement'
 assert.equal((await a.request({action:'edit',id,content:'再次编辑'})).status,409)
 stage='mobile reply and lost response'
 await B.setViewportSize({width:390,height:844})
 await menu(B,reply.id).click()
 await option(B,'edit').waitFor()
 const bounds=await B.locator('#owner-menu').boundingBox()
 assert.ok(bounds&&bounds.x>=0&&bounds.y>=0&&bounds.x+bounds.width<=391&&bounds.y+bounds.height<=845)
 await shot(B,'mobile')
 await B.keyboard.press('Escape')
 b.drop=true
 await edit(B,reply.id,'隔离验收 · 建议追加多模态。',true)
 await card(B,reply.id).locator('[data-edited]').waitFor()
 assert.equal(b.drop,false)
 await b.open()
 assert.ok((await card(B,reply.id).innerText()).includes('多模态'))
 assert.equal((await record(a,id)).reply_count,2)
 stage='delete with replies'
 await remove(A,id,true)
 await a.open()
 assert.equal(await card(A,id).count(),0)
 assert.equal(await A.locator('[data-total=all]').innerText(),'0')
 await A.locator('#past-threads a[href*="filter=deleted"]').click()
 await card(A,id).locator('[data-deleted]').first().waitFor()
 await b.open('?post='+id)
 await menu(B,reply.id).waitFor()
 const shell=await record(b,id)
 assert.ok(shell.deleted&&!shell.content&&!shell.nickname&&!shell.tag&&!shell.like_count)
 assert.equal(shell.replies.length,2)
 assert.ok(shell.replies.some(r=>r.official))
 assert.equal(await card(B,id).locator('[data-board=like]').count(),0)
 await B.setViewportSize({width:1440,height:970})
 await shot(B,'deleted')
 assert.equal((await a.request()).body.notifications.length,0)
 stage='delete reply only'
 await remove(B,reply.id)
 await b.open('?post='+id)
 assert.equal(await card(B,reply.id).count(),0)
 const intact=await record(b,id)
 assert.equal(intact.reply_count,1)
 assert.ok(intact.replies[0].official)
 stage='issue moderation'
 await a.open('?type=issue')
 const issue=await compose(A,'issue','隔离验收 · 论文详情中的来源链接需要核对。')
 await db.admin({action:'status',id:issue,value:'resolved'})
 const proposed='隔离验收 · 来源链接建议 https://example.org/papers'
 const saved=await record(a,issue)
 await a.open('?post='+issue)
 await edit(A,issue,proposed)
 await card(A,issue).locator('[data-pending-edit]').waitFor()
 await shot(A,'pending')
 assert.equal((await record(b,issue)).content,saved.content)
 assert.ok(!(await record(a,issue)).edited_at)
 assert.ok((await a.request()).body.notifications.some(r=>r.post===issue&&r.value==='resolved'))
 await db.admin({action:'reject_edit',id:issue})
 await a.open('?post='+issue)
 assert.equal(await A.locator('[data-pending-edit]').count(),0)
 assert.ok((await record(a,issue)).can_edit)
 await edit(A,issue,proposed+'/new')
 await card(A,issue).locator('[data-pending-edit]').waitFor()
 await db.admin({action:'approve_edit',id:issue})
 await a.open('?post='+issue)
 await card(A,issue).locator('[data-edited]').waitFor()
 const approved=await record(a,issue)
 assert.ok(approved.content.endsWith('/new')&&!approved.can_edit)
 assert.equal(approved.status,'resolved')
 assert.equal(approved.issue_number,saved.issue_number)
 await A.locator('[data-act=lang]').click()
 await A.locator('html[lang=en] [data-edited]').first().waitFor()
 assert.match(await card(A,issue).innerText(),/Edited/)
 for(let i=0;i<2;i++)await A.locator('[data-act=theme]').click()
 await A.locator('html[data-theme=moon] [data-edited]').first().waitFor()
 await shot(A,'english-dark')
 for(const width of [320,375,390,430,768,1024,1440]){
  await A.setViewportSize({width,height:844})
  assert.ok(await A.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'responsive '+width)
 }
 stage='delete issue without replies'
 await remove(A,issue)
 await a.open()
 const last=(await a.request()).body
 assert.equal(last.notifications.length,0)
 assert.equal(last.rows.length,0)
 assert.equal((last.counts.message||0)+(last.counts.issue||0),0)
 assert.equal(last.counts.deleted,1)
 const audit=await db.admin()
 assert.ok(!JSON.stringify(audit).includes('医学影像与遥感'))
 assert.ok(audit.posts.some(r=>r.id===id&&r.deleted_at))
 assert.equal(a.blocked+b.blocked,0)
 assert.equal(a.errors+b.errors,0)
 console.log(channel,'PASS isolated owners, edit, moderation, notifications, deletion, layout')
}

async function run(){
 assert.ok(['chrome','msedge'].includes(channel))
 fs.mkdirSync(folder,{recursive:true})
 const browser=await chromium.launch({channel})
 const db=fixture()
 try{await exercise(browser,db)}finally{await browser.close();db.close()}
}
run().catch(error=>{
 console.error('Ownership check failed',stage,error.name,error.stack?.match(/ownership\.cjs:\d+[:\d]*/g))
 process.exitCode=1
})
