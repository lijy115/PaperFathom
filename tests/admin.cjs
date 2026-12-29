// Start with tests/admin_fixture.py. Never run mutations against a live board.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const channel=process.env.PF_BROWSER||'chrome',port=Number(process.env.PF_TEST_PORT)
const base='http://127.0.0.1:'+port+'/',dir='data/live/v231/admin/'
const widths=[320,375,390,430,768,1024,1280,1366,1440,1536,1920,2048,2560,3440]
let stage='initialization'

async function exercise(page){
 const code=fs.readFileSync(0,'utf8').trim()
 assert.ok(code.length>0)
 const isolated=r=>r.status()===200&&r.headers()['x-pf-fixture']==='isolated'
 assert.ok(isolated(await page.request.get(base,{maxRedirects:0})))
 let authorized=false,fixture=false,errors=0,deletes=0,data
 const op=req=>req.url()===base+'api'&&req.method()==='POST'&&req.postDataJSON().op
 await page.route('**/*',async route=>{
  const req=route.request()
  if(req.url().split('#')[0]===base&&req.method()==='GET'){
   const response=await route.fetch({maxRedirects:0})
   authorized=isolated(response)
   return authorized?route.fulfill({response}):route.abort()
  }
  const action=op(req)
  if(!authorized||!req.url().startsWith(base)||
     (req.method()!=='GET'&&(!action||(!fixture&&!['login','load'].includes(action))))){
   errors++
   return route.abort()
  }
  if(action==='delete')deletes++
  await route.continue()
 })
 page.on('pageerror',()=>errors++)
 page.on('console',m=>{if(m.type()==='error')errors++})
 const $=s=>page.locator(s),card=id=>$('#list article[data-id="'+id+'"]')
 const act=(id,key)=>card(id).locator('[data-action="'+key+'"]').click()
 const row=id=>data.posts.find(r=>r.id===id)
 const shot=name=>page.screenshot({path:dir+channel+'-'+name+'.png',animations:'disabled'})
 const overflow=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
 const go=async view=>{
  stage=view
  await $('#nav [data-view="'+view+'"]').click()
  await overflow()
 }
 const response=key=>page.waitForResponse(r=>op(r.request())===key)
 async function sync(key,click){
  stage=key
  const [loaded,result]=await Promise.all([response('load'),key==='load'?null:response(key),click()])
  if(result)assert.ok(result.ok())
  assert.ok(loaded.ok())
  data=await loaded.json()
  assert.equal(data.environment,'isolated')
  assert.ok(data.posts.every(r=>!('fingerprint' in r)&&!('proof' in r)))
  assert.ok(data.actions.every(r=>!('content' in r)))
  await page.waitForSelector('#app[aria-busy=true]',{state:'hidden'})
  await overflow()
 }
 page.setDefaultTimeout(15000)
 await sync('login',()=>page.goto(base+'#'+code))
 await $('[data-metric=public]').waitFor()
 assert.ok(page.url()===base)
 assert.equal(data.posts.length,110)
 assert.equal(row(2).issue_number,1)
 assert.equal(row(3).parent,2)
 assert.ok(await page.evaluate(()=>!localStorage.length&&!sessionStorage.length))
 fixture=true
 fs.mkdirSync(dir,{recursive:true})
 await sync('load',()=>$('#refresh').click())
 for(const [key,count] of Object.entries({public:102,issues:2,review:2,hidden:1,visitors:3,pending:2})){
  assert.equal(await $('[data-metric="'+key+'"] strong').innerText(),String(count))
 }
 await shot('overview')
 await $('[data-metric=public]').click()
 await card(110).waitFor()
 assert.ok((await card(110).innerText()).includes('长文本记录'))
 assert.ok((await card(110).textContent()).includes('<b>'))
 assert.equal(await card(110).locator('.text b').count(),0)
 await act(110,'details')
 assert.equal(await card(110).locator('.text').textContent(),row(110).content)
 await $('#back').click()
 await $('#next').click()
 await card(110).waitFor({state:'detached'})
 await $('#prev').click()
 await card(110).waitFor()
 await go('messages')
 await $('#search').fill('海风')
 await card(1).waitFor()
 assert.match(await card(1).innerText(),/深度阅读建议/)
 await $('#search').fill('深度阅读建议')
 await card(1).waitFor()
 await $('#search').fill('')
 await $('#sort').selectOption('oldest')
 await card(1).waitFor()
 await shot('messages')
 await sync('hide',()=>act(1,'hide'))
 assert.equal(row(1).visibility,'hidden')
 await go('hidden')
 await shot('hidden')
 await sync('restore',()=>act(1,'restore'))
 assert.equal(row(1).visibility,'public')
 await go('issues')
 await shot('issues')
 await $('#status').selectOption('pending')
 await $('#search').fill('#1')
 await card(2).waitFor()
 assert.equal(await card(7).count(),0)
 await $('#search').fill('')
 await $('#status').selectOption({index:0})
 await sync('status',()=>card(2).locator('select[data-status]').selectOption('progress'))
 assert.equal(row(2).status,'progress')
 assert.equal(row(1).status,null)
 await act(2,'reply')
 const reply='已记录筛选建议，感谢反馈。'
 await card(2).locator('textarea').fill(reply)
 await shot('reply')
 await sync('reply',()=>act(2,'send'))
 assert.ok(data.posts.some(r=>r.official&&r.parent===2&&r.content===reply.normalize('NFKC')))
 await act(2,'details')
 await card(3).waitFor()
 await card(2).locator('details summary').click()
 assert.match(await card(2).locator('details').innerText(),/处理中/)
 await $('#back').click()
 await go('review')
 await shot('review')
 for(const id of [4,5])await card(id).locator('[data-select]').check()
 await sync('restore',()=>$('#batch-restore').click())
 assert.ok([4,5].every(id=>row(id).visibility==='public'))
 await go('replies')
 await shot('replies')
 for(const id of [3,5])await card(id).locator('[data-select]').check()
 await sync('hide',()=>$('#batch-hide').click())
 assert.ok([3,5].every(id=>row(id).visibility==='hidden'))
 await go('hidden')
 await sync('restore',()=>act(3,'restore'))
 assert.equal(row(3).visibility,'public')
 assert.equal(row(5).visibility,'hidden')
 await go('replies')
 await act(3,'delete')
 await $('#confirm[open]').waitFor()
 assert.ok(await $('#cancel').evaluate(n=>n===document.activeElement))
 await $('#cancel').click()
 assert.equal(deletes,0)
 await act(3,'delete')
 await sync('delete',()=>$('#destroy').click())
 assert.ok(!row(3)&&row(2)&&row(5))
 assert.ok(data.backups.some(b=>b.verified))
 await go('issues')
 await act(7,'delete')
 await $('#confirm[open]').waitFor()
 assert.match(await $('#effect').innerText(),/ID 7.*1 条关联回复.*0 个赞/)
 await shot('confirm')
 await sync('delete',()=>$('#destroy').click())
 assert.equal(deletes,2)
 assert.ok(!row(7)&&!row(8)&&row(2))
 assert.ok(data.backups.length>=2)
 await go('backups')
 await sync('backup',()=>$('#backup').click())
 await sync('verify',()=>$('[data-action=verify]').first().click())
 assert.ok(data.backups.some(b=>b.verified))
 await shot('backups')
 await go('log')
 await shot('log')
 await $('#operation').selectOption('status')
 await $('#search').fill('2')
 assert.ok(data.actions.some(a=>a.action==='status'&&a.post===2&&a.value==='progress'))
 assert.equal(await $('#list .entry').count(),1)
 assert.match(await $('#list .entry').innerText(),/ID 2.*Issue #1/)
 await go('overview')
 await page.setViewportSize({width:390,height:844})
 await $('#menu').click()
 await $('#nav [data-view=overview]').click()
 await $('#shade').waitFor({state:'hidden'})
 await shot('mobile')
 await page.setViewportSize({width:1440,height:940})
 await $('#theme').click()
 await $('html[data-theme=moon]').waitFor()
 await shot('dark')
 await $('#theme').click()
 for(const view of ['overview','messages','issues','replies','review','hidden','log','backups']){
  await go(view)
  for(const width of widths){
   stage=view+' '+width
   await page.setViewportSize({width,height:width<600?844:940})
   await overflow()
  }
 }
 stage='logout'
 const [out]=await Promise.all([response('logout'),$('#logout').click()])
 assert.ok(out.ok())
 assert.equal(errors,0)
 console.log(channel,'isolated admin passed, layouts',8*widths.length)
}

async function run(){
 assert.ok(Number.isInteger(port)&&port>0&&port<=65535&&['chrome','msedge'].includes(channel))
 const browser=await chromium.launch({channel})
 try{
  await exercise(await browser.newPage({viewport:{width:1440,height:940},colorScheme:'light',
   locale:'zh-CN',timezoneId:'Asia/Shanghai',serviceWorkers:'block'}))
 }finally{await browser.close()}
}
run().catch(error=>{
 // Never print URLs containing the single-use code or local stack paths.
 console.error('Admin check failed',stage,error.name,error.stack?.match(/admin\.cjs:\d+[:\d]*/g))
 process.exitCode=1
})
