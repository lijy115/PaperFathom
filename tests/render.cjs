// Exercise deployed view functions on the generated public shards, without a network or a browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm')
const base='https://lijy115.github.io/PaperFathom/'
const read=name=>fs.readFileSync('site/'+name,'utf8')
function json(name){
 assert.match(name,/^(start\.json|\.\/records\/[\w-]+\.json)$/)
 return JSON.parse(read(name))
}
const shell=json('start.json'),reading=json(shell.reading)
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
ctx.data={...shell,rows:[...reading.news,...shell.search.flatMap(json)],issues:reading.issues,pulse:reading.pulse}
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
console.log('Rendered home, dated issues, metric lists and Beijing health transitions')
