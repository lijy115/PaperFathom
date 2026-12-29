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
const call=async(path,b,status=200,{admin=false,ip='local',origin=env.ORIGIN,visitor=null}={})=>{
 const headers={'Content-Type':'application/json','CF-Connecting-IP':ip}
 if(visitor)headers['X-PF-Visitor']=visitor
 if(admin)headers.Authorization='Bearer '+env.ADMIN_SECRET
 else headers.Origin=origin
 const res=await worker.fetch(new Request('https://board.invalid'+path,{method:b?'POST':'GET',headers,body:b?JSON.stringify({challenge:'test-only',...b}):null}),env)
 assert.equal(res.status,status,path+' '+b?.action)
 return res.json()
}
if(process.argv.includes('--ownership-fixture')){
 const {createInterface}=await import('node:readline')
 for await(const line of createInterface({input:process.stdin})){
  const {method,path,visitor,payload,admin}=JSON.parse(line)
  const headers={'Content-Type':'application/json','CF-Connecting-IP':crypto.randomUUID()}
  if(admin)headers.Authorization='Bearer '+env.ADMIN_SECRET
  else headers.Origin=env.ORIGIN
  if(visitor)headers['X-PF-Visitor']=visitor
  const res=await worker.fetch(new Request('https://board.invalid'+path,{method,headers,
   body:payload?JSON.stringify({challenge:'test-only',...payload}):undefined}),env)
  console.log(JSON.stringify({status:res.status,body:await res.json()}))
 }
}else if(process.argv.includes('--admin-fixture')){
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
 for(const id of [103,104]){
  db.prepare('INSERT INTO ownership(post,owner,tag,pending_edit,pending_key,pending_at) VALUES(?,?,?,?,?,?)')
   .run(id,'a'.repeat(64),'A170EC24','补充公开材料 https://example.org/study/'+id,'review-'+id,new Date().toISOString())
 }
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
 const tables=['posts','likes','actions','numbering','sqlite_sequence','ownership','board_revision']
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
 // Visitor capabilities are independent of IP, display name and public tag.
 const visitor=()=>Array.from(crypto.getRandomValues(new Uint8Array(32)),v=>v.toString(16).padStart(2,'0')).join('')
 const A=visitor(),B=visitor()
 const own=(proof,b,status=200,query='')=>call('/posts'+query,b,status,{visitor:proof,ip:crypto.randomUUID()})
 const detailOf=async(proof,id)=>(await own(proof,null,200,'?id='+id)).rows[0]
 const adminChange=async (payload,code=200)=>admin({...payload,revision:revisionOf(db)},code)
 const draft=(id,content)=>({action:'edit',id,content})
 const drop=id=>({action:'delete_own',id})
 const create=(text,extra={})=>own(A,{action:'message',content:text,nickname:'海风',...extra})
 const {id:m}=await create('一个问题')
 const beforeEdit=await detailOf(A,m)
 assert.ok(beforeEdit.mine&&beforeEdit.can_edit&&!beforeEdit.edited_at)
 assert.equal((await detailOf(B,m)).mine,false)
 assert.equal((await detailOf(A,created.id)).mine,false)
 await own(A,draft(created.id,'旧记录'),403)
 await own(B,draft(m,'同名'),403)
 await own(null,drop(m),403)
 await own(beforeEdit.tag,drop(m),403)
 await own(B,drop(m),403)
 await adminChange({action:'edit_official',id:m,content:'拒绝'},403)
 for(const patch of [{content:''},{content:'字'.repeat(1001)},{content:'<bad>'},{content:'password=abcd'},
  {official:true},{parent:m},{nickname:'改名'},{status:'resolved'},{edit_count:0},{issue_number:1},{author_id:A},{visibility:'hidden'}])
  await own(A,{...draft(m,'无效编辑'),...patch},400)
 await own(A,{...draft(m,'验证失败'),challenge:'reused'},403)
 await own(A,draft(m,'  一个问题  '),409)
 assert.deepEqual(await detailOf(A,m),beforeEdit)
 await own(A,{action:'like',id:m,proof:crypto.randomUUID()})
 const {id:child}=await own(B,{action:'reply',id:m,nickname:'海风',content:'本人回复'})
 await adminChange({action:'reply',id:m,content:'官方说明'})
 assert.equal((await own(A)).notifications.length,2)
 const mine=(await own(B,null,200,'?type=mine'))
 assert.equal(mine.rows[0].id,m)
 assert.equal(mine.counts.mine,1)
 const confirmed=await Promise.all(['编辑 1','编辑 2'].map(content=>
  worker.fetch(new Request('https://board.invalid/posts',{method:'POST',headers:{
   'Content-Type':'application/json','CF-Connecting-IP':'edit-race','Origin':env.ORIGIN,'X-PF-Visitor':A
  },body:JSON.stringify({...draft(m,content),challenge:'test-only'})}),env)))
 assert.deepEqual(confirmed.map(r=>r.status).sort(),[200,409])
 const edited=await detailOf(A,m)
 assert.equal(edited.created_at,beforeEdit.created_at)
 assert.equal(edited.nickname,beforeEdit.nickname)
 assert.equal(edited.tag,beforeEdit.tag)
 assert.equal(edited.like_count,1)
 assert.equal(edited.reply_count,2)
 assert.ok(!edited.can_edit&&edited.edited_at)
 assert.throws(()=>db.prepare("UPDATE posts SET content='again' WHERE id=?").run(m))
 assert.throws(()=>db.prepare("UPDATE ownership SET edit_count=0,edited_at=NULL WHERE post=?").run(m))
 await own(A,draft(m,'再次'),409)
 await own(B,draft(child,'回复改动🌊'))
 await own(B,draft(child,'重复'),409)
 assert.equal((await own(A)).notifications.length,2)
 await own(A,drop(m))
 const placeholder=await detailOf(B,m)
 assert.ok(placeholder.deleted&&!placeholder.content&&!placeholder.title&&!placeholder.nickname&&!placeholder.tag&&!placeholder.like_count)
 assert.equal(placeholder.replies.length,2)
 assert.equal((await own(A)).notifications.length,0)
 await own(A,drop(m),403)
 await own(A,draft(m,'无效'),403)
 await own(A,{action:'like',id:m,proof:crypto.randomUUID()},409)
 await own(B,{action:'reply',id:m,content:'删除后回复'},409)
 for(const value of ['hidden','public'])await adminChange({action:'visibility',value,id:m})
 assert.equal((await detailOf(A,m)).content,'')
 await own(B,drop(child))
 const retained=await detailOf(B,m)
 assert.equal(retained.replies.length,1)
 assert.equal(retained.replies[0].official,1)
 assert.equal((await own(B)).counts.mine,0)
 const issueA=await create('编辑 Issue',{action:'issue'})
 const target=issueA.id
 await adminChange({action:'status',value:'resolved',id:target})
 await own(A,draft(target,'字'.repeat(2001)),400)
 const proposal='https://example.org/材料'
 await own(A,draft(target,proposal))
 const waiting=await detailOf(A,target)
 assert.equal(waiting.content,'编辑 Issue')
 assert.ok(waiting.pending_edit&&!waiting.edited_at&&!waiting.can_edit)
 assert.ok(!JSON.stringify(await detailOf(B,target)).includes(proposal))
 await own(A,draft(target,'多份提案'),409)
 await adminChange({action:'approve_edit',id:target,content:'替换为管理员文字'},400)
 await adminChange({action:'reject_edit',id:target})
 assert.ok((await detailOf(A,target)).can_edit)
 await own(A,draft(target,proposal))
 await adminChange({action:'approve_edit',id:target})
 await adminChange({action:'approve_edit',id:target},409)
 const approved=await detailOf(A,target)
 assert.ok(approved.edited_at&&!approved.can_edit&&!approved.pending_edit)
 assert.equal(approved.status,'resolved')
 assert.equal(approved.content,proposal)
 assert.equal(approved.issue_number,issueA.issue_number)
 assert.equal((await own(A)).notifications.length,1)
 await own(A,drop(target))
 assert.equal((await own(A)).notifications.length,0)
 const newer=await create('下一条',{action:'issue'})
 assert.ok(newer.issue_number>issueA.issue_number)
 await own(A,draft(newer.id,proposal))
 const stale=revisionOf(db)
 await own(A,drop(newer.id))
 await admin({action:'approve_edit',id:newer.id,revision:stale},409)
 assert.ok(!db.prepare('SELECT post FROM ownership WHERE post=?').get(newer.id))
 assert.equal(await detailOf(B,newer.id),undefined)
 const hidden=(await create('独立隐藏')).id
 await adminChange({action:'visibility',id:hidden,value:'hidden'})
 await own(A,draft(hidden,'不能改'),409)
 assert.equal((await detailOf(A,hidden)).visibility,'hidden')
 assert.equal(await detailOf(B,hidden),undefined)
 await own(A,drop(hidden))
 const review=(await create('https://example.org/待审核')).id
 assert.equal((await detailOf(A,review)).visibility,'review')
 assert.equal(await detailOf(B,review),undefined)
 await own(A,drop(review))
 const open=(await create('新讨论')).id
 const late=(await own(B,{action:'reply',id:open,content:'https://example.org/待核实'})).id
 await adminChange({action:'visibility',id:open,value:'hidden'})
 const shell=await detailOf(B,open)
 assert.ok(shell.unavailable&&!shell.content&&!shell.nickname&&!shell.tag&&!shell.history.length)
 assert.deepEqual(shell.replies.map(r=>[r.id,r.type,r.can_edit]),[[late,'reply',false]])
 assert.equal((await own(B,null,200,'?type=mine')).rows[0].id,open)
 await adminChange({action:'visibility',id:open,value:'public'})
 await own(A,drop(open))
 assert.equal(await detailOf(A,open),undefined)
 assert.equal((await detailOf(B,open)).replies[0].id,late)
 await adminChange({action:'visibility',id:late,value:'public'})
 assert.ok((await detailOf(A,open)).deleted)
 const publicBody=JSON.stringify(await own(B))
 const operatorBody=JSON.stringify(await dashboard())
 const proof=db.prepare('SELECT owner FROM ownership WHERE post=?').get(late).owner
 for(const value of [A,B,proof,proposal])assert.ok(!publicBody.includes(value)&&!operatorBody.includes(value))
 // Both execution orders are legal. A committed reply must always survive.
 for(const reverse of [true,false]){
  const root=(await create('并发删除 '+reverse)).id
  const send=payload=>worker.fetch(new Request('https://board.invalid/posts',{method:'POST',headers:{
   'Content-Type':'application/json','CF-Connecting-IP':crypto.randomUUID(),Origin:env.ORIGIN,
   'X-PF-Visitor':payload.action==='reply'?B:A},body:JSON.stringify({...payload,challenge:'test-only'})}),env)
  const ops=[drop(root),{action:'reply',id:root,content:'并发回复 '+reverse}]
  const results=await Promise.all((reverse?ops.reverse():ops).map(send))
  if(reverse)results.reverse()
  assert.equal(results[0].status,200)
  const survivor=await detailOf(B,root)
  if(results[1].status===200)assert.ok(survivor.deleted&&survivor.replies[0].content==='并发回复 '+reverse)
  else{assert.equal(results[1].status,409);assert.equal(survivor,undefined)}
 }
 assert.deepEqual(db.prepare('PRAGMA foreign_key_check').all(),[])
 console.log('Anonymous ownership, one-time edit, review, private alerts and safe thread removal OK')
}
