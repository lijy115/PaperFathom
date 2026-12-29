// PaperFathom feedback only. No GitHub or scholarly-data bindings.
const guard=(ok,code=400)=>{if(!ok)throw code}
const integer=v=>{const n=Number(v);guard(Number.isSafeInteger(n)&&n>0);return n}
const states=['pending','progress','resolved','closed']
const digest=async text=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))),b=>b.toString(16).padStart(2,'0')).join('')
function clean(value,min,max){
 guard(typeof value==='string')
 const text=value.trim().normalize('NFKC')
 guard(Array.from(text).length>=min&&Array.from(text).length<=max)
 guard(!/[\u0000-\u0008\u000b-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069<>]|(?:javascript|data|file|vbscript):|[\w.+-]+@[\w.-]+\.[a-z]+|(?:gh[pousr]_|sk-|github_pat_)[\w-]{7}|(?:^|\D)\d{10,}(?!\d)|\b(?:password|token|api[_-]?key)\s*[=:]|\b[a-z]:[\\/]/i.test(text.replaceAll('\r\n','\n')))
 guard(!/(?:^|\s)\/(?:home|Users|root|private|mnt|tmp|var)\/|(?:bearer|secret|密码|密钥)\s*[=: ]\s*\S{5,}|(?:\+?86[- ]?)?1[3-9]\d[- ]?\d{4}[- ]?\d{4}/i.test(text))
 return text
}
async function body(req){
 guard(req.headers.get('content-type')?.split(';')[0]==='application/json',415)
 guard(Number(req.headers.get('content-length')||0)<18000,413)
 guard(req.body)
 const reader=req.body.getReader(),buf=new Uint8Array(18000)
 let n=0
 for(;;){
  const {value,done}=await reader.read()
  if(done)break
  n+=value.length
  guard(n<buf.length,413)
  buf.set(value,n-value.length)
 }
 try{const v=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(buf.subarray(0,n)));guard(v&&typeof v==='object'&&!Array.isArray(v));return v}catch{throw 400}
}
async function endpoint(req,env){
 const url=new URL(req.url),q=url.searchParams,path=url.pathname
 const admin=path==='/admin'
 guard(['GET','POST'].includes(req.method),405)
 guard(env.DB&&env.ORIGIN,503)
 const stmt=(sql,...args)=>args.length?env.DB.prepare(sql).bind(...args):env.DB.prepare(sql)
 const batch=(...steps)=>env.DB.batch(steps)
 const now=new Date(),time=now.toISOString()
 if(path==='/health'&&req.method==='GET'){
  guard(env.ADMIN_SECRET?.length>=32&&env.RATE_SECRET?.length>=32&&env.TURNSTILE_SECRET,503)
  guard((await stmt('SELECT 1 FROM board_revision WHERE singleton=1').all()).results.length===1,503)
  return {ok:true}
 }
 if(admin){
  guard(!req.headers.has('Origin')&&env.ADMIN_SECRET?.length>=32,403)
  const actual=await digest(req.headers.get('Authorization')||''),expected=await digest('Bearer '+env.ADMIN_SECRET)
  let diff=0
  for(let i=0;i<64;i++)diff|=actual.charCodeAt(i)^expected.charCodeAt(i)
  guard(!diff,403)
 }else guard(path==='/posts',404)
 if(req.method==='GET'){
  const offset=Math.min(1000000,integer(q.get('page')||1)-1)*(admin?100:20)
  if(admin){
   const view=q.get('view')
   if(view==='dashboard'){
    // Read a consistent slice without transferring private vote proofs or fingerprints.
    const [marker,posts,actions]=await batch(
     stmt('SELECT revision FROM board_revision WHERE singleton=1'),
     stmt('SELECT id,type,parent,issue_number,nickname,title,content,status,visibility,official,created_at,updated_at,'+
      '(SELECT count(*) FROM likes WHERE post=p.id) AS like_count FROM posts p ORDER BY id LIMIT 100 OFFSET ?',offset),
     stmt('SELECT id,post,action,value,created_at FROM actions ORDER BY id LIMIT 100 OFFSET ?',offset))
    return {revision:marker.results[0].revision,posts:posts.results,actions:actions.results}
   }
   if(view==='backup'){
    const table=q.get('table')
    guard(['posts','actions','likes','numbering','sqlite_sequence'].includes(table))
    const [marker,records]=await batch(stmt('SELECT revision FROM board_revision WHERE singleton=1'),
      stmt('SELECT * FROM '+table+(table==='sqlite_sequence'?" WHERE name='posts'":'')+' ORDER BY rowid LIMIT 100 OFFSET ?',offset))
    return {revision:marker.results[0].revision,rows:records.results}
   }
   if(view==='log')return (await stmt('SELECT * FROM actions ORDER BY id DESC LIMIT 100 OFFSET ?',offset).all()).results
   const filters=new Map([['review'," WHERE visibility='review'"],['issues'," WHERE type='issue'"],['replies'," WHERE type='reply'"],['hidden'," WHERE visibility='hidden'"],['list',''],[null,'']])
   guard(filters.has(view))
   const where=filters.get(view)
   return (await stmt('SELECT id,type,parent,issue_number,nickname,title,content,status,visibility,official,created_at,updated_at FROM posts'+where+' ORDER BY id DESC LIMIT 100 OFFSET ?',offset).all()).results
  }
  let where="p.visibility='public' AND p.parent IS NULL",args=[]
  if(q.has('id')){where+=' AND p.id=?';args.push(integer(q.get('id')))}
  if(q.get('type')){guard(['message','issue'].includes(q.get('type')));where+=' AND p.type=?';args.push(q.get('type'))}
  if(q.get('status')){guard(states.includes(q.get('status')));where+=' AND p.status=?';args.push(q.get('status'))}
  const sort=q.get('sort')==='popular'?'interactions DESC,':q.get('sort')==='replies'?'last_reply DESC,':''
  const [counts,page]=await batch(
   stmt("SELECT type,count(*) AS n FROM posts WHERE visibility='public' AND parent IS NULL GROUP BY type"),
   stmt("SELECT p.id,p.type,p.issue_number,p.title,p.nickname,p.content,p.created_at,p.updated_at,p.status,"+
    "(SELECT count(*) FROM likes WHERE post=p.id) AS like_count,count(c.id) AS reply_count,max(c.created_at) AS last_reply,"+
    "(SELECT count(*) FROM likes WHERE post=p.id)+count(c.id) AS interactions FROM posts p LEFT JOIN posts c ON c.parent=p.id AND c.visibility='public' WHERE "+where+" GROUP BY p.id ORDER BY "+sort+"p.id DESC LIMIT 21 OFFSET ?",...args,offset))
  const rows=page.results.slice(0,20)
  if(rows.length){
   const keys=rows.map(x=>x.id),marks=keys.map(()=>'?').join()
   const [comments,log]=await batch(
    stmt("SELECT id,parent,nickname,content,official,created_at FROM posts WHERE parent IN ("+marks+") AND visibility='public' ORDER BY id "+(q.has('id')?'LIMIT 100 OFFSET ?':'LIMIT 150'),...keys,...(q.has('id')?[(integer(q.get('replies')||1)-1)*100]:[])),
    stmt("SELECT post,value,created_at FROM actions WHERE action='status' AND post IN ("+marks+") ORDER BY id",...keys))
   for(const x of rows){
    x.replies=comments.results.filter(v=>v.parent===x.id)
    x.history=log.results.filter(v=>v.post===x.id)
   }
  }
  return {rows,more:page.results.length>20,counts:Object.fromEntries(counts.results.map(x=>[x.type,x.n]))}
 }
 const b=await body(req),action=b.action
 // A dashboard edit applies to the exact snapshot the operator inspected.
 // The original single-record CLI remains compatible.
 const checked=admin&&b.revision!==undefined
 if(checked)guard(Number.isSafeInteger(b.revision)&&b.revision>=0)
 const gate=checked?' AND (SELECT revision FROM board_revision WHERE singleton=1)=?':''
 const expected=checked?[b.revision]:[]
 if(admin&&action!=='reply'){
  guard(['status','visibility','delete'].includes(action))
  if(action==='status')guard(states.includes(b.value))
  if(action==='visibility')guard(['public','review','hidden'].includes(b.value))
  if(b.ids!==undefined){
   guard(checked&&action==='visibility'&&Array.isArray(b.ids)&&b.ids.length>0&&b.ids.length<=50)
   const ids=b.ids.map(integer)
   guard(new Set(ids).size===ids.length)
   const marks=ids.map(()=>'?').join()
   const result=await stmt('UPDATE posts SET visibility=?,updated_at=? WHERE id IN ('+marks+')'+gate,
    b.value,time,...ids,...expected).run()
   guard(result.meta.changes,409)
   return {ok:true}
  }
  const id=integer(b.id)
  const sql=action==='delete'?'DELETE FROM posts WHERE id=?':
   'UPDATE posts SET '+action+'=?,updated_at=? WHERE id=?'+(action==='status'?" AND type='issue'":'')
  const result=await stmt(sql+gate,...(action==='delete'?[id]:[b.value,time,id]),...expected).run()
  guard(result.meta.changes,checked?409:404)
  return {ok:true}
 }
 if(!admin){
  guard(req.headers.get('Origin')===env.ORIGIN,403)
  guard(['message','issue','reply','like','unlike'].includes(action)&&!['official','status','visibility','issue_number'].some(k=>k in b))
  guard(env.RATE_SECRET?.length>=32&&env.TURNSTILE_SECRET,503)
  const address=req.headers.get('CF-Connecting-IP')
  guard(address&&typeof b.challenge==='string'&&b.challenge.length>0&&b.challenge.length<=2048,403)
  const slot=Math.floor(+now/600000),bucket=await digest(env.RATE_SECRET+slot+address)
  const [_,rate]=await batch(stmt('DELETE FROM throttle WHERE expiry<=?',slot),
   stmt('INSERT INTO throttle VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET hits=hits+1 RETURNING hits',bucket,slot+1))
  guard(rate.results[0].hits<=12,429)
  const v=await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify',{method:'POST',
   body:new URLSearchParams({secret:env.TURNSTILE_SECRET,response:b.challenge}),signal:AbortSignal.timeout(8000)})
  const check=await v.json()
  guard(v.ok,503)
  const age=Date.now()-Date.parse(check.challenge_ts)
  guard(check.success===true&&check.action==='feedback'&&check.hostname===new URL(env.ORIGIN).hostname&&age>=-30000&&age<=300000,403)
 }
 if(action==='like'||action==='unlike'){
  const id=integer(b.id)
  guard(typeof b.proof==='string'&&/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(b.proof))
  const hash=await digest(env.RATE_SECRET+'like'+id+b.proof)
  const x=action==='unlike'?await stmt('DELETE FROM likes WHERE post=? AND proof=?',id,hash).run():await stmt("INSERT OR IGNORE INTO likes SELECT id,? FROM posts WHERE id=? AND visibility='public' AND parent IS NULL",hash,id).run()
  guard(x.meta.changes,409)
  return {ok:true}
 }
 const issue=action==='issue',parent=action==='reply'?integer(b.id):null
 const nickname=admin?'PaperFathom':clean(b.nickname??'',0,28)
 if(!admin)guard(!/paperfathom|官方|管理员|admin|moderator|https?:|www\./i.test(nickname.replace(/\s/g,'')))
 // Older clients may still supply a title. Keep the existing NOT NULL column.
 const title=issue?clean(b.title??'',0,120):'',content=clean(b.content,1,issue?2000:1000)
 const review=!admin&&/https?:|www\.|[a-z0-9-]+\.(?:com|org|net|cn|io|xyz)\b/i.test(content+' '+title+' '+nickname)
 const key=await digest(JSON.stringify([action,parent,title,content,admin]))
 const insert=stmt("INSERT INTO posts(type,parent,issue_number,nickname,title,content,status,visibility,official,fingerprint,created_at,updated_at) "+
  "SELECT ?,?,CASE WHEN ? THEN (SELECT value+1 FROM numbering) END,?,?,?,?,?,?,?,?,? "+
  "WHERE NOT EXISTS (SELECT 1 FROM posts WHERE fingerprint=? AND created_at>?) AND "+
  "(? IS NULL OR EXISTS (SELECT 1 FROM posts WHERE id=? AND visibility='public' AND parent IS NULL))"+gate+" RETURNING id,issue_number,visibility",
  action,parent,+issue,nickname,title,content,issue?'pending':null,review?'review':'public',+admin,key,time,time,key,new Date(+now-86400000).toISOString(),parent,parent,...expected)
 const result=await insert.all()
 guard(result.results.length===1,409)
 return result.results[0]
}
export default {
 async fetch(req,env){
  const headers={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Vary':'Origin'}
  const response=(data,status=200)=>new Response(JSON.stringify(data),{headers,status})
  try{
   if(req.headers.has('Origin')){
    guard(req.headers.get('Origin')===env.ORIGIN&&new URL(req.url).pathname!=='/admin',403)
    headers['Access-Control-Allow-Origin']=env.ORIGIN
    headers['Access-Control-Allow-Headers']='Content-Type'
    headers['Access-Control-Allow-Methods']='GET, POST, OPTIONS'
   }
   if(req.method==='OPTIONS')return response({})
   return response(await endpoint(req,env))
  }catch(err){return response({error:'request_rejected'},Number.isInteger(err)?err:503)}
 }
}
