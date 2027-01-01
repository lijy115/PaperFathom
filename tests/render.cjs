// Exercise deployed view functions on the generated public shards, without a network or a browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm')
const base='https://lijy115.github.io/PaperFathom/'
const read=name=>fs.readFileSync((process.argv[2]||'site')+'/'+name,'utf8')
function json(name){
 assert.match(name,/^(start\.json|\.\/records\/[\w-]+\.json)$/)
 return JSON.parse(read(name))
}
const shell=json('start.json'),reading=json(shell.reading)
const library=json(shell.library)
assert.ok(library.positions&&library.topicPages&&library.resourcePages&&!library.news&&shell.revision)
for(const section of ['','news/','trending/','daily/','daily/archive/','code/','saved/','mail/','thanks/','feedback/',
 'papers/','papers/latest/','papers/preprints/','papers/conferences/','papers/journals/','papers/explore/']){
 const html=read(section+'index.html')
 const data=JSON.parse(html.match(/id="snapshot">([^<]+)<\/script>/)[1])
 assert.equal(data.lite.revision,shell.revision)
 assert.equal(data.lite.schema,1)
 assert.equal(data.lite.version,shell.version)
 assert.ok(data.english.includes('<h1'))
 assert.ok(html.includes('<form id="find">'))
 assert.equal(html.includes('class="prebuilt"'),false)
 if(section==='trending/'){
  const sections=['activity','topics','top','continue','digest']
  for(const view of [html.split('id="snapshot"')[0],data.english]){
   assert.match(view,/class="flash-layout"/)
   assert.deepEqual([...view.matchAll(/data-panel="(\w+)"/g)].map(m=>m[1]),sections)
   assert.equal((view.match(/class="hourly"/g)||[]).length,1)
   assert.ok(!view.includes('data-act="resume-feed"'))
   const lists=[...view.matchAll(/class="rail-story"[^>]*data-key="([\w-]+)"/g)]
   assert.ok(lists.length<=5)
   for(const m of lists)assert.ok(data.lite.rows.some(row=>row.id===m[1]))
   if(reading.issues.length)assert.ok(view.includes('/daily/'+reading.issues[0].day+'/'))
  }
  assert.equal(data.lite.issues[0]?.day,reading.issues[0]?.day)
 }
 if(section==='papers/'){
  assert.equal(data.lite.order.length,shell.summary.papers)
  assert.ok(data.lite.rows.length<=12)
  for(const [id,,,,page] of data.lite.order)assert.equal(library.positions[id],page)
 }
}
const noop=()=>{}
const ctx=vm.createContext({
 URL,URLSearchParams,location:new URL(base),history:{},addEventListener:noop,
 document:{currentScript:{src:base+'app.js'},body:{dataset:{route:'404'}},querySelector:()=>null,addEventListener:noop},
 window:{addEventListener:noop},shellData:shell
})
const run=source=>vm.runInContext(source,ctx,{timeout:5000})
run(read('app.js'))
ctx.health={arxiv:{statuses:{ok:4,failed:2},state:'partial',gaps:2},crossref:{statuses:{ok:1}},crossref_links:{statuses:{ok:4}}}
const healthCount=()=>run('healthySources({arxiv:1,crossref:1},health)')
assert.equal(healthCount(),1)
ctx.health.arxiv={statuses:{ok:1},gaps:1}
assert.equal(healthCount(),1)
ctx.health.arxiv={statuses:{ok:1},state:'throttled'}
assert.equal(healthCount(),1)
delete ctx.health.arxiv
assert.equal(healthCount(),1)
ctx.health.arxiv={statuses:{ok:1},state:'empty'}
assert.equal(healthCount(),2)
run("install(shellData);route='home';q={}")
assert.match(run("home()"),/class="stats"/)
const campusExamples=Array.from({length:130},(_,i)=>['Campus '+i,'Campus '+i])
campusExamples[129]=['A & "B" <campus>','Lab <svg>']
ctx.campusExamples=campusExamples
const choices=()=>run('select("institution","Institution",campusExamples)')
run('q={institution:campusExamples.at(-1)[0]}')
const packed=choices()
assert.match(packed,/data-choices=/)
assert.equal((packed.match(/<option /g)||[]).length,2)
assert.match(packed,/selected>Lab &lt;svg&gt;/)
assert.ok(!packed.includes('<svg>'))
assert.deepEqual(JSON.parse(run('packChoices(campusExamples)')).map(x=>Array.isArray(x)?x:[x,x]),campusExamples)
ctx.building=true
assert.equal((choices().match(/<option /g)||[]).length,campusExamples.length+1)
run("prefs.lang='en'")
assert.match(choices(),/data-choices=/)
run("prefs.lang='zh';q={}")
assert.ok(!run('select("institution","Institution",campusExamples.slice(0,128))').includes("data-choices="))
delete ctx.building
ctx.data={...shell,rows:[...reading.news,...shell.search.flatMap(json)],issues:reading.issues,pulse:reading.pulse}
for(const r of ctx.data.rows){
 if(r.kind!=='paper')continue
 const page=library.positions[r.id]
 assert.ok(Number.isInteger(page)&&shell.search[page])
 for(const k of r.topics||[])assert.ok(library.topicPages[k]?.includes(page))
 for(const u of [r.repository,...(r.cards||[]).map(c=>c.url)].filter(Boolean)){
  assert.ok(library.resourcePages[shell.resources[u]]?.includes(page))
 }
}
run("install(data);route='daily'")
if(reading.news.length){
 const featured=run("news.find(x=>x.event)")
 if(featured){
  ctx.featured=featured
  assert.ok(read('events/'+featured.event+'/index.html').includes(featured.id))
  assert.ok(run("eventView(featured,'timeline')").includes(featured.id))
  assert.ok(run("headlines()").includes('TOP 10'))
 }
}
// The published order, cutoffs and archive links are tested against real records.
run("route='trending';q={}")
assert.ok(run('feedView()').includes('实时快讯'))
assert.equal(run("news.filter(eligible).some(x=>!x.brief || !x.brief_en || x.news_level==='E0')"),false)
assert.equal(run("(feedView().match(/class=\"story s/g)||[]).length"),run("Math.min(news.filter(x=>eligible(x)&&Date.parse(when(x))<=Date.parse(db.meta.stamp)).length,20)"))
for(const h of [24,72,168]){
 ctx.hours=h
 assert.deepEqual(run("q={hours};(headlines().match(/class=\"story-blurb\"/g)||[]).length"),run("rankedStories(news).length"))
}
// Pure in-memory examples have no effect on site or archive artifacts.
assert.equal(run("resourceKey('https://github.com/Org/Pkg/releases/tag/v1')"),'https://github.com/org/pkg')
assert.notEqual(run("resourceKey('https://github.com/org/pkg-other/releases/tag/v1')"),'https://github.com/org/pkg')
assert.notEqual(run("resourceKey('https://github.com/org/pkg/issues/2')"),'https://github.com/org/pkg')
assert.notEqual(run("resourceKey('https://huggingface.co/org/Weights')"),run("resourceKey('https://huggingface.co/org/weights')"))
assert.equal(run("resourceKey('https://huggingface.co/org/Weights/?view=main')"),'https://huggingface.co/org/Weights')
const connected=run(`(()=>{
 const before=db.rows,ids=db.resources,asset='https://github.com/Org/Pkg'
 const item={event:'event-project',title:'Example',kind:'news',id:'report',sources:[],url:asset+'/releases/tag/v1'}
 db.rows=[item,{...item,id:'followup',url:'https://example.org/',attribution:{cited:[asset]}}]
 db.resources={[asset]:'r-demo'}
 const evidence=resourceCoverage({url:asset})
 const results=[evidence.split('/events/event-project/').length-1,localResources(db.rows).includes('/code/r-demo/'),!resourceCoverage({url:asset+'2'})]
 db.rows=before;db.resources=ids
 return results
})()`)
assert.deepEqual([...connected],[1,true,true])
// Exercise a non-aligned cutoff, every boundary, and the matching feed drill-down.
const windowCheck=run(`(()=>{
 const original={meta:db.meta,news,map,last,q}
 const end=Date.parse('2026-12-29T13:15:12.345Z'),hour=36e5,start=end-24*hour
 const values=[start-1,start,start+hour-1,start+hour,end-1,end,end+1].map(ms=>new Date(ms).toISOString())
 db.meta={...db.meta,stamp:values[5],news_hours:[values[0],values[1],values[5],values[6]]}
 news=values.map((event_at,i)=>({event_at,id:'news-'+i,event:'event-'+i,reports:['news-'+i],kind:'news',sources:[],title:'Test',url:'https://example.org/',eligible:true,news_level:'E1',brief:'Source'}))
 map=Object.fromEntries(news.map(x=>[x.id,x]))
 q={hours:'24'}
 const chart=feedView(),total=last.length
 const groups=Array.from({length:24},(_,i)=>{
  q={bucket:String(start+i*hour)}
  const output=feedView()
  return output.includes('class="chosen ')?last.map(x=>x.id).sort().join(','):'unselected'
 })
 db.meta=original.meta;news=original.news;map=original.map;last=original.last;q=original.q
 return [total,chart.includes('5 条快讯'),(chart.match(/absent/g)||[]).length,...groups]
})()`)
assert.deepEqual([...windowCheck],[6,true,22,'news-1,news-2','news-3',...Array(21).fill(''),'news-4,news-5'])
// Check source identities, per-event aliases, historic issues and the browser-only cursor.
const panels=run(`(()=>{
 const old={news,map,db,q,prefs,last,now:Date.now}
 try{
  const asOf=Date.parse(db.meta.stamp)
  Date.now=()=>asOf
  q={}
  const ids=html=>[...html.matchAll(/data-event="([\w-]+)"/g)].map(m=>m[1])
  const official=ids(headlines()).slice(0,5).join()
  const matching=ids(topPanel()).join()===official
  const at=i=>new Date(asOf-i*3600000).toISOString()
  const id=i=>'event-'+String(i).padStart(24,'0')
  const row=i=>({id:'n'+i,event:id(i),reports:['n'+i],event_at:at(i),kind:'news',eligible:true,brief:'Text',
   news_level:'E1',title:'Story '+i,sources:[],url:'https://example.org/',desk:'人工智能',heat:{24:50-i}})
  news=Array.from({length:30},(_,i)=>row(i))
  news[0].reports.push('copy')
  news[0].fine_tags=['英伟达','NVDA','NVIDIA','World Model','世界模型','AI','人工智能']
  news[0].entities=['Google','谷歌','OpenAI']
  news[1].companies=['Nvidia']
  news[1].models=['ChatGPT']
  news[2].title='MetaData and OpenAIcompatible'
  news[3].title='Artificial Intelligence'
  news[4].topics=['T04']
  news[7].title='Tesla and 谷歌'
  news[21].event_aliases=[id(45)]
  news[25].title='NVIDIA'
  map=Object.fromEntries(news.map(x=>[x.id,x]))
  map.copy={...news[0],id:'copy',title:'NVIDIA and Google'}
  db={...db,issues:[{day:'2025-10-12',number:7}],known:undefined}
  const grouped=topicCounts([...news,news[0],map.copy],asOf)
  const value=k=>grouped.find(v=>v.key===k)?.count||0
  const category={tag:'nvidia',mode:'timeline',desk:'人工智能'}
  const tagged=feedSelection(category).rows.length
  const searched=feedSelection({...category,q:'ChatGPT'}).rows.length
  const drill=feedSelection({...category,bucket:String(asOf-3600000)}).rows.length
  const since=newerCount({readAt:asOf-3*3600000})
  const daily=digestPanel().includes('daily/2025-10-12/')&&digestPanel().includes('007')
  db.issues=[]
  const none=!digestPanel().includes('href=')
  const position={event:id(45),readAt:asOf-20,at:at(21.2)}
  prefs={...prefs,feedPosition:position}
  const p=new URLSearchParams({resume:id(45),mode:'timeline',page:'1'})
  const anchor=resolvePosition(p)
  const ok=anchor.event===id(21)&&p.get('page')==='2'&&!p.has('resume')&&p.get('mode')==='timeline'
  const missing=new URLSearchParams({resume:id(45),q:'no matching events'})
  const relaxed=resolvePosition(missing)
  news[21].event_aliases=[]
  const nearest=resolvePosition(new URLSearchParams({resume:id(45)}))
  const changed=resolvePosition(new URLSearchParams({resume:id(20)}))
  news=[{...row(7),sources:['fedwire']},{...row(8),sources:['nbswire']},{...row(9),title:'Federated learning'}]
  map=Object.fromEntries(news.map(x=>[x.id,x]))
  const institution=['美联储','美聯儲','Federal Reserve','国家统计局','National Bureau of Statistics'].map(q=>feedSelection({q}).rows.map(x=>x.id).join()).join()
  const minimal=topicCounts([],asOf).length
  return [matching,value('nvidia'),value('google'),value('world models'),value('openai'),value('chatgpt'),value('meta'),
   tagged,searched,drill,since,daily,none,ok,!missing.has('q')&&!!relaxed.hint,nearest.event===id(21)&&!!nearest.hint,!changed,minimal,institution]
 }finally{
  news=old.news;map=old.map;db=old.db;q=old.q;prefs=old.prefs;last=old.last;Date.now=old.now
 }
})()`)
assert.deepEqual([...panels],[true,2,2,2,1,1,0,2,1,2,3,true,true,true,true,true,true,0,'n7,n7,n7,n8,n8'])
const updates=run(`(()=>{
 const at='2026-12-29T12:45:00Z',fresh='2026-12-29T13:15:00Z'
 const item={event:'headline',event_at:at,reports:['p'],id:'p',news_level:'E1',eligible:true,brief:'source'}
 const feed={stamp:fresh,events:{headline:at,available:at,old:'2026-12-20T00:00:00Z',future:'2026-12-31T00:00:00Z'}}
 const before=freshEvents(feed,[item],24)
 feed.events.headline=fresh
 const after=freshEvents(feed,[item],24)
 const hours=db.meta.news_hours
 db.meta.news_hours=[at]
 const out=pulseHours([item],Date.parse(fresh))
 db.meta.news_hours=hours
 const a={id:'news-'+'a'.repeat(24),published_at:at,attribution:{org:'A'}},b={id:'news-'+'b'.repeat(24),published_at:fresh,attribution:{org:'A',copy:a.id}}
 const c={id:'news-'+'c'.repeat(24),published_at:fresh,attribution:{org:'B'}}
 const event={event:'updated',event_aliases:['old'],advances:[]}
 const initial=prefs.watch
 prefs.watch=validWatch({old:[a.id],invalid:['<script>']})
 const changes=[watchKey(event),unreadEvent(event,[a,b,c]),Object.hasOwn(prefs.watch,'invalid')]
 event.advances=[b.id]
 b.attribution.copy=null
 changes.push(unreadEvent(event,[a,b,c]))
 prefs.watch=initial
 return [before,after,(out.match(/aria-label=/g)||[]).length,(out.match(/absent/g)||[]).length,...changes]
})()`)
assert.deepEqual([...updates],[1,2,24,23,'old',1,false,2])
run("route='daily';q={}")
if(shell.summary.atlas?.[7]){
 const mapHTML=run("discovery([],[])")
 for(const [axis,name] of [['B02','医学影像'],['B03','遥感'],['A04','基础模型'],['A05','生成模型']]){
  const n=shell.summary.atlas[7].fields[axis].reduce((a,b)=>a+b,0)
  assert.ok(mapHTML.includes(name+' '+n))
 }
}
for(const issue of reading.issues.slice(0,3)){
 ctx.dayKey=issue.day
 const html=run('id=dayKey;daily()')
 assert.ok(html.includes(issue.day))
 const staticHTML=read('daily/'+issue.day+'/index.html')
 if(!issue.stats)continue
 for(const metric of [...(issue.digest?['reports','events']:[]),'indexed','picks','resources','fulltext',...(issue.stats.frontier?['frontier','versions','backfill','pending','changed','published','candidates','abstracts']:[])]){
  ctx.field=metric
  const expected=issue.stats[metric].length
  assert.ok(html.includes('metric='+metric)&&staticHTML.includes('metric='+metric))
  const n=String((expected||(['reports','events'].includes(metric)?issue.stats.news_status:issue.stats.status)==='success')?expected:'—')
  assert.ok(html.includes('class="metric-'+metric+'"'))
  assert.ok(run('String(metric(db.issues.find(x=>x.day===dayKey).stats,field))')===n)
  const result=run("route=['reports','events'].includes(field)?'news':field==='resources'?'code':'papers';q={issue:dayKey,metric:field};id=null;list()")
  if(n==='—')assert.ok(result.includes('统计仍在补充'))
  else assert.ok(result.includes('<b>'+expected+' 条结果</b>'))
  run("route='daily';q={}")
 }
}
const states=run(`(()=>{
 const prev=db.meta.tasks
 try{
  const at=Date.parse('2027-01-01T02:00:00+08:00'),later=at+8*3600000
  db.meta.tasks={papers:{status:'success',finished_at:'2026-12-31T15:59:59Z'}}
  const values=[paperState(at),paperState(later)]
  db.meta.tasks.papers={status:'running',started_at:new Date(later).toISOString()}
  values.push(paperState(later))
  for(const status of ['partial','success','failed','unknown']){
   db.meta.tasks.papers={status,finished_at:new Date(later).toISOString()}
   values.push(paperState(later))
  }
  return values.join('/')
 }finally{db.meta.tasks=prev}
})()`)
assert.equal(states,'waiting/delayed/running/partial/success/failed/unknown')
console.log('Rendered home, feed panels, topic aliases, reading positions, dated issues, metric lists and Beijing health transitions')

// A sparse neighbor and a visible card must resolve the same version. Never
// install an incomplete entry after a stale click or a mismatched response.
async function verifyPaperParts(){
 if(!shell.search.length)return
 const trace=[]
 const page=shell.search[0]
 const first=json(page)[0]
 const waiting={id:first.id,kind:'paper',part:first.part,summaryPage:page,title:'',topics:[]}
 const ready={...first}
 ctx.capturePart=async path=>{trace.push(path);return json(path)}
 const resolve=run('readJSON=capturePart; completePaper')
 const current=()=>true
 const stale={...waiting}
 assert.equal(await resolve(stale,()=>false),false)
 assert.deepEqual(stale,waiting)
 await assert.rejects(resolve({...waiting,id:'missing'},current),/paper version/)
 trace.length=0
 assert.ok(await resolve(ready,current))
 assert.deepEqual(trace,[first.part])
 trace.length=0
 assert.ok(await resolve(waiting,current))
 assert.deepEqual(trace,[first.part,page])
 assert.deepEqual(waiting,ready)
 assert.equal(ready.part,first.part)
 assert.equal(ready.readerReady,true)
 assert.ok(!Object.hasOwn(ready,'summaryPage'))
 console.log('Verified paper detail shards, sparse navigation and stale responses')
}

// A direct tracked-event link must not fetch a growing list of paper shards.
// Include mixed imports, old identifiers, resource aliases and cross-page topics.
async function verifyLibraryPages(){
 const start={...shell,library:'library',reading:'reading',search:['s0','s1','s2'],topics:{vision:'Vision'},
  paperAliases:{'paper-alias':'paper-three'},resourceAliases:{'code-paper-two':'r-link'}}
 const details={positions:{'paper-two':1,'paper-three':2},topicPages:{vision:[0,2]},resourcePages:{'r-link':[0,1]}}
 const files={library:details,reading:{news:[{id:'news-one'}]},s0:[{id:'paper-one'}],s1:[{id:'paper-two'}],s2:[{id:'paper-three'}]}
 let seen=[]
 ctx.readSlice=async path=>{seen.push(path);assert.ok(Object.hasOwn(files,path));return files[path]}
 const load=run('readJSON=readSlice;loadIndex')
 const check=async(mode,ids,expected,results)=>{
  ctx.location=new URL(base+'saved/?mode='+mode)
  ctx.savedIds=ids
  run("prefs.saved=savedIds;prefs.queue=['paper-two'];prefs.recent=['news-one']")
  seen=[]
  const data=await load(start,'saved')
  assert.deepEqual(seen.sort(),[...expected].sort())
  assert.deepEqual(Array.from(data.rows,x=>x.id),results)
 }
 run('prefs.watch={}')
 await check('watch',['paper-three'],[],[])
 run("prefs.watch={'event-one':[]}")
 await check('watch',['paper-three'],['reading'],['news-one'])
 await check('recent',['paper-three'],['reading'],['news-one'])
 await check('queue',['paper-three'],['library','s1'],['paper-two'])
 await check('',['news-one','#/paper/paper-alias','paper-three'],['reading','library','s2'],['news-one','paper-three'])
 await check('follow',['vision','paper-two'],['library','s0','s2'],['paper-one','paper-three'])
 await check('',['code-paper-two','r-link','paper-two'],['library','reading','s0','s1'],['news-one','paper-one','paper-two'])
 delete details.resourcePages
 await check('',['r-link'],['library','reading','s0','s1','s2'],['news-one','paper-one','paper-two','paper-three'])
 details.positions['paper-two']=10
 ctx.location=new URL(base+'saved/?mode=queue')
 await assert.rejects(load(start,'saved'),/library version/)
 console.log('Verified tracked events, mixed saved items and bounded library requests')
}
verifyPaperParts().then(verifyLibraryPages).catch(err=>{console.error(err.name,'Paper and library regression');process.exitCode=1})
