// Local-only D1 contract test with real SQLite transactions. No production credentials.
import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import {createServer} from 'node:http'
import assert from 'node:assert/strict'
import worker from '../backend/worker.mjs'
const db=new DatabaseSync(':memory:')
const schema=readFileSync(new URL('../backend/schema.sql',import.meta.url),'utf8')
db.exec(schema)
db.exec(schema)
const DB={
 prepare(sql){
  let args=[]
  return {bind(...params){args=params;return this},
   all(){const results=db.prepare(sql).all(...args);return {results,meta:{changes:db.prepare('SELECT changes() n').get().n}}},
   run(){return {meta:db.prepare(sql).run(...args)}}}
 },
 batch(statements){
  db.exec('BEGIN IMMEDIATE')
  try{const out=statements.map(s=>s.all());db.exec('COMMIT');return out}
  catch(err){db.exec('ROLLBACK');throw err}
 }
}
const env={DB,ORIGIN:'https://lijy115.github.io',RATE_SECRET:crypto.randomUUID(),ADMIN_SECRET:crypto.randomUUID(),TURNSTILE_SECRET:crypto.randomUUID()}
globalThis.fetch=async (url,opts)=>{
 assert.equal(url,'https://challenges.cloudflare.com/turnstile/v0/siteverify')
 const code=opts.body.get('response')
 if(code==='outage')throw new Error('offline')
 if(code==='reused')return Response.json({success:false,'error-codes':['timeout-or-duplicate']})
 return Response.json({success:['test-only','wrong-action','wrong-host','expired'].includes(code),
  challenge_ts:new Date(Date.now()-(code==='expired'?310000:0)).toISOString(),
  action:code==='wrong-action'?'login':'feedback',hostname:code==='wrong-host'?'other.invalid':new URL(env.ORIGIN).hostname})
}
const call=async(path,b,status=200,{admin=false,ip='local',origin=env.ORIGIN}={})=>{
 const headers={'Content-Type':'application/json','CF-Connecting-IP':ip}
 if(admin)headers.Authorization='Bearer '+env.ADMIN_SECRET
 else headers.Origin=origin
 const res=await worker.fetch(new Request('https://board.invalid'+path,{method:b?'POST':'GET',headers,body:b?JSON.stringify({challenge:'test-only',...b}):null}),env)
 assert.equal(res.status,status,path+' '+b?.action)
 return res.json()
}
if(process.argv.includes('--admin-fixture')){
 // This in-memory fixture has no network transport or production bindings.
 const {createInterface}=await import('node:readline')
 const insert=db.prepare('INSERT INTO posts VALUES(?,?,?,?,?,?,?,?,?,?,?, ?,?)')
 for(let id=1;id<=110;id++){
  const number=({2:1,7:2})[id]||null,parent=({3:2,5:2,8:7,9:1})[id]||null
  const time=new Date(Date.now()-(110-id)*1000).toISOString()
  const content=({1:'深度阅读建议',2:'论文筛选建议',3:'希望支持更多条件',4:'推荐来源 https://example.org/',
   5:'参考 https://example.org/',6:'隐藏演练',7:'移动端检索',8:'小屏查看',9:'已加入讨论。',
   110:'长文本记录 <b> '+('研究方向和全文阅读 '.repeat(90))})[id]||'隔离分页记录 '+id
  insert.run(id,number?'issue':parent?'reply':'message',parent,number,
   id===1?'海风':id===9?'PaperFathom':'','',content,number?'pending':null,
   id===4||id===5?'review':id===6?'hidden':'public',Number(id===9),'fixture-'+id,time,time)
 }
 db.exec("INSERT INTO likes VALUES(1,'sample')")
 for await(const line of createInterface({input:process.stdin})){
  const {query,payload}=JSON.parse(line)
  const req=new Request('https://board.invalid/admin?'+new URLSearchParams(query||{}),{
   method:payload?'POST':'GET',body:payload?JSON.stringify(payload):undefined,
   headers:{Authorization:'Bearer '+env.ADMIN_SECRET,'Content-Type':'application/json'}})
  const res=await worker.fetch(req,env)
  console.log(JSON.stringify([res.status,await res.json()]))
 }
}else if(process.argv.includes('--serve')){
 env.ORIGIN='http://127.0.0.1:8794'
 createServer(async(req,res)=>{
  let raw=''
  for await(const chunk of req)raw+=chunk
  const headers={'Content-Type':'application/json','Origin':env.ORIGIN,'CF-Connecting-IP':'loopback'}
  const r=await worker.fetch(new Request('http://127.0.0.1:8795'+req.url,{headers,method:req.method,body:raw||null}),env)
  res.writeHead(r.status,Object.fromEntries(r.headers));res.end(await r.text())
 }).listen(8795,'127.0.0.1',()=>console.log('Isolated board ready'))
}else{
 const post=(b,...rest)=>call('/posts',b,...rest),admin=(b,status=200)=>call('/admin',b,status,{admin:true})
 const msg={action:'message',content:'本地测试🌊\n第二行'},issue={action:'issue',title:'资料核对',content:'说明'}
 assert.equal((await call('/posts')).rows.length,0)
 assert.deepEqual(await call('/health'),{ok:true})
 await call('/admin',null,403,{origin:env.ORIGIN})
 await call('/posts?type=other',null,400)
 for(const challenge of ['expired','wrong-host','wrong-action','reused'])await post({...msg,challenge},403,{ip:'verify'})
 await post({...msg,challenge:'outage'},503,{ip:'verify'})
 await post({...msg,content:'a'.repeat(19000)},413,{ip:'size'})
 await call('/admin',null,403)
 await post(msg,403,{origin:'https://example.com'})
 for(const extra of [{content:''},{status:'closed'},{official:true},{nickname:'Paper Fathom'},{content:'<svg>'},{content:'x'.repeat(1001)}])await post({...msg,...extra},400,{ip:'invalid'})
 await post({...msg,challenge:'bad'},403)
 const bare={action:'issue',content:'仅提交正文 🌊\n第二行'}
 for(const content of [undefined,'','  \n '])await post({...bare,content},400,{ip:'body'})
 await post({...issue,title:'',content:''},400,{ip:'body'})
 await post({...issue,title:'<svg>'},400,{ip:'title'})
 await post({...issue,title:'X'.repeat(121)},400,{ip:'title'})
 await post({...issue,content:'字'.repeat(2001)},400,{ip:'title'})
 const {id}=await post(msg)
 await post(msg,409)
 const number=await post(issue)
 assert.equal(number.issue_number,1)
 assert.equal((await post({...issue,title:'不同标题'})).issue_number,2)
 const like={action:'like',id,proof:crypto.randomUUID()}
 await post(like)
 await post(like,409)
 await post({...like,action:'unlike'})
 assert.equal((await call('/posts?id='+id)).rows[0].like_count,0)
 await post(like)
 await post({action:'reply',id,content:'普通回复'})
 await admin({action:'reply',id,content:'官方测试'})
 const moderated=await post({...msg,content:'https://example.org/'})
 assert.equal(moderated.visibility,'review')
 assert.equal((await call('/admin?view=review',null,200,{admin:true})).length,1)
 const page=await call('/posts?sort=popular')
 assert.deepEqual(page.counts,{message:1,issue:2})
 assert.equal(page.rows[0].like_count,1)
 assert.deepEqual(page.rows[0].replies.map(x=>x.official),[0,1])
 for(const [view,n] of [['issues',2],['replies',2],['log',1]]){
  assert.equal((await call('/admin?view='+view,null,200,{admin:true})).length,n)
 }
 await call('/admin?view=backup&table=throttle',null,400,{admin:true})
 await call('/admin?view=backup&table=posts',null,403)
 assert(!JSON.stringify(page).includes('fingerprint'))
 const task={id:number.id,action:'status'}
 for(const value of ['progress','resolved','closed'])await admin({...task,value})
 const detail=await call('/posts?type=issue&status=closed&id='+number.id)
 assert.equal(detail.rows[0].title,issue.title)
 assert.deepEqual(detail.rows[0].history.map(x=>x.value),['progress','resolved','closed'])
 await admin({...task,value:'other'},400)
 for(const value of ['hidden','public']){
  await admin({action:'visibility',id,value})
  assert.equal((await call('/posts?id='+id)).rows.length,value==='hidden'?0:1)
 }
 await admin({action:'delete',id})
 assert.equal((await call('/posts?id='+id)).rows.length,0)
 assert.equal(db.prepare('SELECT count(*) n FROM likes').get().n,0)
 assert.equal(db.prepare('SELECT count(*) n FROM posts WHERE parent=?').get(id).n,0)
 const rev=db.prepare('SELECT revision FROM board_revision').get().revision
 const pages=await Promise.all(Array.from({length:21},(_,i)=>post({...issue,title:'Request '+i,nickname:'新访客 🌊'},200,{ip:'p'+i})))
 assert.equal(new Set(pages.map(x=>x.issue_number)).size,21)
 assert.deepEqual(pages.map(x=>x.issue_number).sort((a,b)=>a-b),Array.from({length:21},(_,i)=>3+i))
 assert.equal((await call('/posts?type=issue')).rows.length,20)
 assert.equal((await call('/posts?type=issue&page=2')).rows.length,3)
 const exportPage=await call('/admin?view=backup&table=posts',null,200,{admin:true})
 assert.equal(exportPage.rows.length,24)
 assert.ok(exportPage.revision>rev)
 assert.equal((await call('/admin?view=backup&table=numbering',null,200,{admin:true})).rows[0].value,23)
 assert.equal((await call('/posts?status=closed')).rows.length,1)
 const created=await post(bare,200,{ip:'body'})
 assert.equal(created.issue_number,24)
 const thread=async()=> (await call('/posts?id='+created.id)).rows[0]
 const row=await thread()
 assert.deepEqual([row.title,row.content,row.nickname,row.status],['',bare.content,'','pending'])
 for(const title of ['',null,'   '])await post({...bare,title},409,{ip:'body'})
 const next=await post({...bare,title:'',nickname:'访客',content:'字'.repeat(2000)},200,{ip:'body'})
 assert.equal(next.issue_number,25)
 const latest=(await call('/posts?type=issue')).rows[0]
 assert.deepEqual([latest.title,latest.content.length,latest.nickname],['',2000,'访客'])
 await post({...like,id:created.id},200,{ip:'actions'})
 assert.equal((await thread()).like_count,1)
 await post({...like,id:created.id,action:'unlike'},200,{ip:'actions'})
 await post({action:'reply',id:created.id,content:'补充'},200,{ip:'actions'})
 await admin({action:'reply',id:created.id,content:'已核实'})
 await admin({action:'status',id:created.id,value:'resolved'})
 const updated=await thread()
 assert.deepEqual([updated.like_count,updated.status,updated.history[0].value],[0,'resolved','resolved'])
 assert.deepEqual(updated.replies.map(x=>x.official),[0,1])
 for(let n=0;n<12;n++)await post({...msg,content:'limit'+n},200,{ip:'rate'})
 await post(msg,429,{ip:'rate'})
 const restored=new DatabaseSync(':memory:')
 restored.exec(schema)
 // Match board.restore_check: replaying old replies must not overwrite a
 // later status timestamp or duplicate audit entries in the restored DB.
 const triggers=restored.prepare("SELECT name FROM sqlite_master WHERE type='trigger' ORDER BY name").all()
 for(const {name} of triggers)restored.exec('DROP TRIGGER "'+name+'"')
 const tables=['posts','likes','actions','numbering','sqlite_sequence','board_revision']
 restored.exec('BEGIN; PRAGMA defer_foreign_keys=ON')
 for(const table of tables){
  restored.exec('DELETE FROM '+table)
  for(const row of db.prepare('SELECT * FROM '+table+' ORDER BY rowid').all()){
   const vals=Object.values(row)
   restored.prepare('INSERT INTO '+table+' VALUES('+vals.map(()=>'?').join()+')').run(...vals)
  }
 }
 restored.exec('COMMIT')
 restored.exec(schema)
 for(const table of tables){
  const sql='SELECT * FROM '+table+' ORDER BY rowid'
  assert.deepEqual(restored.prepare(sql).all(),db.prepare(sql).all())
 }
 assert.deepEqual(restored.prepare("SELECT name FROM sqlite_master WHERE type='trigger' ORDER BY name").all(),triggers)
 assert.deepEqual(restored.prepare('PRAGMA foreign_key_check').all(),[])
 assert.equal(restored.prepare('PRAGMA integrity_check').get().integrity_check,'ok')
 restored.prepare("UPDATE posts SET status='closed' WHERE id=?").run(created.id)
 assert.equal(restored.prepare("SELECT value FROM actions WHERE post=? AND action='status' ORDER BY id DESC LIMIT 1").get(created.id).value,'closed')
 const revisionOf=conn=>conn.prepare('SELECT revision FROM board_revision').get().revision
 assert.equal(revisionOf(restored),revisionOf(db)+1)
 const dashboard=()=>call('/admin?view=dashboard',null,200,{admin:true})
 const snap=await dashboard()
 assert.ok(!/fingerprint|proof/.test(JSON.stringify(snap)))
 assert.equal(snap.revision,revisionOf(db))
 assert.equal(snap.posts.find(p=>p.id===created.id).like_count,0)
 const ids=[created.id,next.id]
 const hide={action:'visibility',value:'hidden',ids,revision:snap.revision}
 await admin({...hide,ids:[ids[0],ids[0]]},400)
 await admin({...hide,revision:undefined},400)
 await admin(hide)
 assert.equal((await dashboard()).posts.filter(p=>ids.includes(p.id)&&p.visibility==='hidden').length,2)
 await admin({...hide,value:'public'},409)
 await admin({action:'status',id:next.id,value:'progress',revision:snap.revision},409)
 await admin({action:'delete',id:created.id,revision:snap.revision},409)
 await admin({...hide,revision:revisionOf(db),value:'public'})
 const before=revisionOf(db)
 await post({action:'reply',id:next.id,content:'新回复'},200,{ip:'change'})
 await admin({action:'reply',id:next.id,content:'旧快照',revision:before},409)
 await admin({action:'delete',id:next.id,revision:before},409)
 assert.equal((await call('/posts?id='+next.id)).rows[0].reply_count,1)
 console.log('Board SQLite migration, admission, anti-spam, admin, counters, moderation, export and restore OK')
}
