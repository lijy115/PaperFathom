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
 return Response.json({success:opts.body.get('response')==='test-only',action:'feedback',hostname:new URL(env.ORIGIN).hostname})
}
const call=async(path,b,status=200,{admin=false,ip='local',origin=env.ORIGIN}={})=>{
 const headers={'Content-Type':'application/json','CF-Connecting-IP':ip}
 if(admin)headers.Authorization='Bearer '+env.ADMIN_SECRET
 else headers.Origin=origin
 const res=await worker.fetch(new Request('https://board.invalid'+path,{method:b?'POST':'GET',headers,body:b?JSON.stringify({challenge:'test-only',...b}):null}),env)
 assert.equal(res.status,status,path+' '+b?.action)
 return res.json()
}
if(process.argv.includes('--serve')){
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
 await call('/admin',null,403)
 await post(msg,403,{origin:'https://example.com'})
 for(const extra of [{content:''},{status:'closed'},{official:true},{nickname:'Paper Fathom'},{content:'<svg>'},{content:'x'.repeat(1001)}])await post({...msg,...extra},400,{ip:'invalid'})
 await post({...msg,challenge:'bad'},403)
 await post({...issue,title:''},400)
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
 assert(!JSON.stringify(page).includes('fingerprint'))
 const task={id:number.id,action:'status'}
 for(const value of ['progress','resolved','closed'])await admin({...task,value})
 const detail=await call('/posts?type=issue&status=closed&id='+number.id)
 assert.deepEqual(detail.rows[0].history.map(x=>x.value),['progress','resolved','closed'])
 await admin({...task,value:'other'},400)
 for(const value of ['hidden','public']){
  await admin({action:'visibility',id,value})
  assert.equal((await call('/posts?id='+id)).rows.length,value==='hidden'?0:1)
 }
 await admin({action:'delete',id})
 assert.equal((await call('/posts?id='+id)).rows.length,0)
 for(let n=0;n<12;n++)await post({...msg,content:'limit'+n},200,{ip:'rate'})
 await post(msg,429,{ip:'rate'})
 const restored=new DatabaseSync(':memory:')
 restored.exec(schema)
 for(const table of ['posts','likes','actions','numbering']){
  restored.exec('DELETE FROM '+table)
  for(const row of db.prepare('SELECT * FROM '+table+' ORDER BY rowid').all()){
   const vals=Object.values(row)
   restored.prepare('INSERT INTO '+table+' VALUES('+vals.map(()=>'?').join()+')').run(...vals)
  }
  assert.deepEqual(db.prepare('SELECT * FROM '+table).all(),restored.prepare('SELECT * FROM '+table).all())
 }
 assert.equal(restored.prepare('PRAGMA integrity_check').get().integrity_check,'ok')
 console.log('Board SQLite migration, admission, anti-spam, admin, counters, moderation, export and restore OK')
}
