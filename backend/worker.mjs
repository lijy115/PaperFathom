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
// The visitor secret stays in the browser. Store a verifier and a separate
// public display tag. Neither a display tag nor a record id grants access.
async function identity(req,env){
 const raw=req.headers.get('X-PF-Visitor')
 if(raw===null)return {owner:'',tag:null}
 guard(req.headers.get('Origin')===env.ORIGIN&&/^[a-f0-9]{64}$/.test(raw),403)
 const owner=await digest('PaperFathom/author/'+raw)
 return {owner,tag:(await digest('PaperFathom/avatar/'+owner)).slice(0,8).toUpperCase()}
}
const needsReview=text=>/https?:|www\.|[a-z0-9-]+\.(?:com|org|net|cn|io|xyz)\b/i.test(text)
const fingerprint=(kind,parent,title,text,admin)=>digest(JSON.stringify([kind,parent,title,text,admin]))
const liveParent="(p.parent IS NULL OR EXISTS(SELECT 1 FROM posts root WHERE root.id=p.parent AND root.visibility='public'))"
const available="p.visibility='public' AND "+liveParent
const metaColumns='o.tag,o.edited_at,o.deleted_at IS NOT NULL AS deleted,p.visibility,'+
 'coalesce(o.owner=?,0) AS mine,coalesce(o.owner=? AND o.pending_at IS NOT NULL,0) AS pending_edit'
function publicFlags(row,parentVisible=true){
 row.mine=!!row.mine
 row.deleted=!!row.deleted
 row.pending_edit=!!row.pending_edit
 row.can_edit=row.mine&&!row.deleted&&!row.edited_at&&!row.pending_edit&&row.visibility==='public'&&parentVisible
 return row
}

async function boardPage({stmt,batch,q,offset,owner,tag}){
 const type=q.get('type')||'',personal=type==='mine'
 guard(['','message','issue','mine','deleted'].includes(type))
 const thread=q.has('id'),args=[owner,owner]
 const published="p.visibility='public'",participates="EXISTS(SELECT 1 FROM posts r JOIN ownership ro ON ro.post=r.id WHERE r.parent=p.id AND ro.owner=?)"
 const retained="EXISTS(SELECT 1 FROM posts r WHERE r.parent=p.id AND r.visibility='public')"
 const mine="(o.owner=? OR "+participates+")"
 let where="p.parent IS NULL AND "
 if(thread){
  // Only owners can retrieve their nonpublic drafts. No pending replacement
  // text is ever projected, even to the person who proposed it.
  where+="p.id=? AND ("+mine+" OR ("+published+" AND (o.deleted_at IS NULL OR "+retained+")))"
  args.push(integer(q.get('id')),owner,owner)
 }else if(personal){
  where+=mine
  args.push(owner,owner)
 }else if(type==='deleted')where+=published+' AND o.deleted_at IS NOT NULL AND '+retained
 else{
  where+=published+' AND o.deleted_at IS NULL'
  if(type){where+=' AND p.type=?';args.push(type)}
 }
 if(q.get('status')){guard(states.includes(q.get('status')));where+=' AND p.status=?';args.push(q.get('status'))}
 const sort=q.get('sort')==='popular'?'interactions DESC,':q.get('sort')==='replies'?'last_reply DESC,':''
 const roots=" FROM posts p LEFT JOIN ownership o ON o.post=p.id"
 const includePrivate=thread||personal
 // Include an author's own queued replies in pagination, never another
 // visitor's. A hidden root is replaced by a neutral shell below.
 const countReplies=includePrivate?
  "((p.visibility='public' AND c.visibility='public') OR c.id IN (SELECT post FROM ownership WHERE owner=?))":
  "c.visibility='public'"
 if(includePrivate)args.splice(2,0,owner)
 const reads=[
  stmt("SELECT p.type,count(*) AS n"+roots+" WHERE "+published+" AND p.parent IS NULL AND o.deleted_at IS NULL GROUP BY p.type"),
  stmt("SELECT p.id,p.type,p.issue_number,p.title,p.nickname,p.content,p.created_at,p.updated_at,p.status,"+metaColumns+","+
   "(SELECT count(*) FROM likes WHERE post=p.id) AS like_count,count(c.id) AS reply_count,max(c.created_at) AS last_reply,"+
   "(SELECT count(*) FROM likes WHERE post=p.id)+count(c.id) AS interactions"+roots+" LEFT JOIN posts c ON c.parent=p.id AND "+countReplies+" WHERE "+where+" GROUP BY p.id ORDER BY "+sort+"p.id DESC LIMIT 21 OFFSET ?",...args,offset),
  stmt("SELECT count(*) AS n"+roots+" WHERE p.parent IS NULL AND "+published+" AND o.deleted_at IS NOT NULL AND "+retained)
 ]
 if(owner){
  reads.push(stmt("SELECT count(*) AS n"+roots+" WHERE p.parent IS NULL AND "+mine,owner,owner))
  // A participant receives subsequent replies and status changes only while
  // the underlying thread and their participation are still visible.
  reads.push(stmt("WITH watch AS (SELECT p.id,p.issue_number,CASE WHEN o.owner=? THEN p.created_at ELSE "+
   "(SELECT min(r.created_at) FROM posts r JOIN ownership ro ON ro.post=r.id WHERE r.parent=p.id AND ro.owner=? AND r.visibility='public') END AS since"+
   roots+" WHERE p.parent IS NULL AND "+published+" AND o.deleted_at IS NULL) "+
   "SELECT 'r'||r.id AS key,w.id AS post,r.id AS reply,w.issue_number,CASE WHEN r.official THEN 'official' ELSE 'reply' END AS value,r.created_at,"+
   "1+(SELECT count(*) FROM posts c WHERE c.parent=w.id AND (c.visibility='public' OR c.id IN (SELECT post FROM ownership WHERE owner=?)) AND c.id<r.id)/100 AS page "+
   "FROM watch w JOIN posts r ON r.parent=w.id LEFT JOIN ownership ro ON ro.post=r.id "+
   "WHERE w.since IS NOT NULL AND r.created_at>=w.since AND r.visibility='public' AND coalesce(ro.owner,'')<>? "+
   "UNION ALL SELECT 's'||a.id,w.id,NULL,w.issue_number,a.value,a.created_at,1 FROM watch w JOIN actions a ON a.post=w.id "+
   "WHERE a.action='status' AND w.since IS NOT NULL AND a.created_at>=w.since ORDER BY created_at DESC,key DESC",owner,owner,owner,owner))
  if(q.has('mine_id'))reads.push(stmt('SELECT p.id,o.edited_at,o.pending_at IS NOT NULL AS pending_edit,p.visibility'+roots+' WHERE p.id=? AND o.owner=?',integer(q.get('mine_id')),owner))
 }
 const [totals,page,deleted,personalCount,alerts,target]=await batch(...reads)
 const counts=Object.fromEntries(totals.results.map(x=>[x.type,x.n]))
 if(owner)counts.mine=personalCount.results[0].n
 if(owner||deleted.results[0].n)counts.deleted=deleted.results[0].n
 const rows=page.results.slice(0,20).map(r=>r.visibility!=='public'&&!r.mine?
  {id:r.id,unavailable:true,reply_count:r.reply_count}:publicFlags(r))
 if(rows.length){
  const keys=rows.map(x=>x.id),marks=keys.map(()=>'?').join()
  const [comments,log]=await batch(
   stmt("SELECT p.id,p.type,p.parent,p.nickname,p.content,p.official,p.created_at,"+metaColumns+roots+
    " JOIN posts root ON root.id=p.parent WHERE p.parent IN ("+marks+") AND ((root.visibility='public' AND p.visibility='public')"+
    (thread||personal?" OR o.owner=?":"")+") ORDER BY p.id "+(thread?'LIMIT 100 OFFSET ?':'LIMIT 150'),owner,owner,...keys,...(thread||personal?[owner]:[]),...(thread?[(integer(q.get('replies')||1)-1)*100]:[])),
   stmt("SELECT post,value,created_at FROM actions WHERE action='status' AND post IN ("+marks+") ORDER BY id",...keys))
  for(const x of rows){
   x.replies=comments.results.filter(v=>v.parent===x.id).map(v=>publicFlags(v,x.visibility==='public'))
   x.history=x.unavailable?[]:log.results.filter(v=>v.post===x.id)
  }
 }
 const owned=target?.results[0]||null
 if(owned)owned.pending_edit=!!owned.pending_edit
 return {rows,more:page.results.length>20,counts,visitor:tag,notifications:alerts?.results||[],owned}
}

// All checks that can change between requests also appear in the committing
// SQL statement. The body trigger consumes the allowance and clears a proposal.
async function amend({stmt,b,admin,owner,time,gate,expected}){
 const id=integer(b.id),op=b.action
 if(admin){
  guard(expected.length===1)
  guard(['approve_edit','reject_edit','edit_official'].includes(op),403)
  if(op!=='edit_official')guard(!('content' in b))
 }else{
  guard(owner,403)
  guard(Object.keys(b).every(k=>['action','id','challenge'].includes(k)||op==='edit'&&k==='content'))
 }
 if(op==='delete_own'){
  const result=await stmt("UPDATE ownership SET deleted_at=?,owner=NULL,tag=NULL,pending_edit=NULL,pending_key=NULL,pending_at=NULL "+
   "WHERE post=? AND owner=? AND deleted_at IS NULL AND EXISTS(SELECT 1 FROM posts WHERE id=? AND official=0)",time,id,owner,id).run()
  guard(result.meta.changes,403)
  return {ok:true,deleted:true}
 }
 if(op==='reject_edit'){
  const result=await stmt("UPDATE ownership SET pending_edit=NULL,pending_at=NULL,pending_key=NULL "+
   "WHERE post=? AND pending_at IS NOT NULL AND deleted_at IS NULL AND edit_count=0"+gate,id,...expected).run()
  guard(result.meta.changes,409)
  return {ok:true}
 }
 const official=op==='edit_official',approval=op==='approve_edit'
 const [row]=(await stmt("SELECT p.type,p.parent,p.title,p.content,p.official,o.pending_edit FROM posts p "+
  "JOIN ownership o ON p.id=o.post WHERE p.id=? AND o.deleted_at IS NULL AND "+
  (admin?(official?"p.official=1 AND p.type='reply'":"p.official=0 AND o.owner IS NOT NULL"):"p.official=0 AND o.owner=?"),
  id,...(admin?[]:[owner])).all()).results
 guard(row,approval?409:403)
 guard(approval?row.pending_edit:!row.pending_edit,409)
 const text=clean(approval?row.pending_edit:b.content,1,row.type==='issue'?2000:1000)
 guard(row.content!==text,409)
 const key=await fingerprint(row.type,row.parent,row.title,text,official)
 const duplicate=" AND NOT EXISTS(SELECT 1 FROM posts WHERE fingerprint=? AND id<>? AND "+
  "(created_at>? OR id IN (SELECT post FROM ownership WHERE edited_at>?)))"+
  " AND NOT EXISTS(SELECT 1 FROM ownership WHERE pending_key=? AND post<>?)"
 const since=new Date(Date.parse(time)-86400000).toISOString()
 const conditions=[key,id,since,since,key,id,...expected]
 const review=!admin&&needsReview(text)
 let query
 if(review){
  query=stmt("UPDATE ownership SET pending_edit=?,pending_key=?,pending_at=? WHERE post=? AND owner=? "+
   "AND edit_count=0 AND pending_at IS NULL AND deleted_at IS NULL AND EXISTS(SELECT 1 FROM posts p WHERE p.id=? AND "+
   available+" AND p.official=0 AND p.content<>?)"+duplicate,text,key,time,id,owner,id,text,...conditions)
 }else{
  const constraint=approval?'o.pending_edit=? AND o.owner IS NOT NULL':
   official?'o.owner IS NULL AND o.pending_edit IS NULL':'o.owner=? AND o.pending_edit IS NULL'
  query=stmt("UPDATE posts AS p SET content=?,fingerprint=?,updated_at=? WHERE p.id=? AND p.official=? AND p.content<>? AND "+
   available+" AND EXISTS(SELECT 1 FROM ownership o WHERE o.post=p.id AND o.edit_count=0 AND o.deleted_at IS NULL AND "+
   constraint+")"+duplicate+gate,text,key,time,id,+official,text,...(official?[]:[approval?text:owner]),...conditions)
 }
 guard((await query.run()).meta.changes,409)
 return {ok:true,pending_edit:review,edited_at:review?null:time}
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
 const {owner,tag}=admin?{owner:'',tag:null}:await identity(req,env)
 if(req.method==='GET'){
  const offset=Math.min(1000000,integer(q.get('page')||1)-1)*(admin?100:20)
  if(admin){
   const view=q.get('view')
   if(view==='dashboard'){
    // Read a consistent slice without transferring private vote proofs or fingerprints.
    const [marker,posts,actions]=await batch(
     stmt('SELECT revision FROM board_revision WHERE singleton=1'),
     stmt('SELECT p.id,p.type,p.parent,p.issue_number,p.nickname,p.title,p.content,p.status,p.visibility,p.official,p.created_at,p.updated_at,'+
      'coalesce(o.edit_count,0) AS edit_count,o.edited_at,o.deleted_at,o.pending_edit,o.pending_at,'+
      '(SELECT count(*) FROM likes WHERE post=p.id) AS like_count FROM posts p LEFT JOIN ownership o ON o.post=p.id ORDER BY p.id LIMIT 100 OFFSET ?',offset),
     stmt('SELECT id,post,action,value,created_at FROM actions ORDER BY id LIMIT 100 OFFSET ?',offset))
    return {revision:marker.results[0].revision,posts:posts.results,actions:actions.results}
   }
   if(view==='backup'){
    const table=q.get('table')
    guard(['posts','actions','likes','numbering','sqlite_sequence','ownership'].includes(table))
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
  return boardPage({stmt,batch,q,offset,owner,tag})
 }
 const b=await body(req),action=b.action
 // A dashboard edit applies to the exact snapshot the operator inspected.
 // The original single-record CLI remains compatible.
 const checked=admin&&b.revision!==undefined
 if(checked)guard(Number.isSafeInteger(b.revision)&&b.revision>=0)
 const gate=checked?' AND (SELECT revision FROM board_revision WHERE singleton=1)=?':''
 const expected=checked?[b.revision]:[]
 if(admin&&['approve_edit','reject_edit','edit_official'].includes(action))
  return amend({stmt,b,admin,owner,time,gate,expected})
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
   'UPDATE posts SET '+action+'=?,updated_at=? WHERE id=?'+(action==='status'?" AND type='issue' AND NOT EXISTS(SELECT 1 FROM ownership WHERE post=posts.id AND deleted_at IS NOT NULL)":'')
  const result=await stmt(sql+gate,...(action==='delete'?[id]:[b.value,time,id]),...expected).run()
  guard(result.meta.changes,checked?409:404)
  return {ok:true}
 }
 if(!admin){
  guard(req.headers.get('Origin')===env.ORIGIN,403)
  guard(['message','issue','reply','like','unlike','edit','delete_own'].includes(action)&&!['official','status','visibility','issue_number','owner','tag','edit_count','mine','edited_at','author_id','parent','deleted_at'].some(k=>k in b))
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
 if(!admin&&['edit','delete_own'].includes(action))return amend({stmt,b,admin,owner,time,gate,expected})
 if(action==='like'||action==='unlike'){
  const id=integer(b.id)
  guard(typeof b.proof==='string'&&/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(b.proof))
  const hash=await digest(env.RATE_SECRET+'like'+id+b.proof)
  const x=action==='unlike'?await stmt('DELETE FROM likes WHERE post=? AND proof=?',id,hash).run():await stmt("INSERT OR IGNORE INTO likes SELECT id,? FROM posts WHERE id=? AND visibility='public' AND parent IS NULL AND NOT EXISTS(SELECT 1 FROM ownership WHERE post=posts.id AND deleted_at IS NOT NULL)",hash,id).run()
  guard(x.meta.changes,409)
  return {ok:true}
 }
 const issue=action==='issue',parent=action==='reply'?integer(b.id):null
 const nickname=admin?'PaperFathom':clean(b.nickname??'',0,28)
 if(!admin)guard(!/paperfathom|官方|管理员|admin|moderator|https?:|www\./i.test(nickname.replace(/\s/g,'')))
 // Older clients may still supply a title. Keep the existing NOT NULL column.
 const title=issue?clean(b.title??'',0,120):'',content=clean(b.content,1,issue?2000:1000)
 const review=!admin&&needsReview(content+' '+title+' '+nickname)
 const key=await fingerprint(action,parent,title,content,admin)
 // A random, transaction-local marker associates the optional owner with
 // precisely this insert, never a duplicate or a legacy row. D1 batch is atomic.
 const marker=owner?crypto.randomUUID():key
 const since=new Date(+now-86400000).toISOString()
 const insert=stmt("INSERT INTO posts(type,parent,issue_number,nickname,title,content,status,visibility,official,fingerprint,created_at,updated_at) "+
  "SELECT ?,?,CASE WHEN ? THEN (SELECT value+1 FROM numbering) END,?,?,?,?,?,?,?,?,? "+
  "WHERE NOT EXISTS (SELECT 1 FROM posts WHERE fingerprint=? AND (created_at>? OR id IN (SELECT post FROM ownership WHERE edited_at>?))) AND NOT EXISTS(SELECT 1 FROM ownership WHERE pending_key=?) AND "+
  "(? IS NULL OR EXISTS (SELECT 1 FROM posts WHERE id=? AND visibility='public' AND parent IS NULL AND NOT EXISTS(SELECT 1 FROM ownership WHERE post=posts.id AND deleted_at IS NOT NULL)))"+gate+" RETURNING id,issue_number,visibility",
  action,parent,+issue,nickname,title,content,issue?'pending':null,review?'review':'public',+admin,marker,time,time,key,since,since,key,parent,parent,...expected)
 const result=owner?(await batch(insert,
  stmt('INSERT INTO ownership(post,owner,tag) SELECT id,?,? FROM posts WHERE fingerprint=?',owner,tag,marker),
  stmt('UPDATE posts SET fingerprint=? WHERE fingerprint=?',key,marker)))[0]:await insert.all()
 guard(result.results.length===1,409)
 return result.results[0]
}
export default {
 async fetch(req,env){
  const headers={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Vary':'Origin, X-PF-Visitor'}
  const response=(data,status=200)=>new Response(JSON.stringify(data),{headers,status})
  try{
   if(req.headers.has('Origin')){
    guard(req.headers.get('Origin')===env.ORIGIN&&new URL(req.url).pathname!=='/admin',403)
    headers['Access-Control-Allow-Origin']=env.ORIGIN
    headers['Access-Control-Allow-Headers']='Content-Type, X-PF-Visitor'
    headers['Access-Control-Allow-Methods']='GET, POST, OPTIONS'
   }
   if(req.method==='OPTIONS')return response({})
   return response(await endpoint(req,env))
  }catch(err){return response({error:'request_rejected'},Number.isInteger(err)?err:503)}
 }
}
