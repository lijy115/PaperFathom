// Build-only adapter. Keep public data as values, never concatenate it into executable code.
'use strict'
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path')
const input=JSON.parse(fs.readFileSync(0,'utf8'))
const read=file=>JSON.parse(fs.readFileSync(path.join(process.argv[2],file),'utf8'))
const shell=read('start.json'),reading=read(shell.reading)
const index=shell.search.flatMap((url,n)=>read(url).map(x=>({...x,indexPart:n})))
const full={...shell,...reading,rows:[...reading.news,...index]}
const base='https://example.invalid/__pf__/'
const noop=()=>{}
const context=vm.createContext({
 URL,URLSearchParams,location:new URL(base),history:{},addEventListener:noop,
 document:{currentScript:{src:base+'app.js'},body:{dataset:{route:'404'}},querySelector:()=>null,addEventListener:noop},
 window:{addEventListener:noop},building:true,initial:shell,epoch:Date.parse(shell.meta.stamp)
})
const run=source=>vm.runInContext(source,context,{timeout:12000})
run(fs.readFileSync(path.join(__dirname,'app.js'),'utf8'))
run('Date.now=()=>epoch; shell=initial')
const output={}
const byId=new Map(index.map(x=>[x.id,x]))
for(const [key,reader] of Object.entries(input)){
 const simple=['','mail','feedback','thanks'].includes(key)||reader
 const data=reader?{...shell,...reader}:simple?shell:full
 context.key=key
 context.data=data
 context.location=new URL(key?key+'/':'',base)
 const view=run(`(()=>{
   doc=key; prefs.lang='zh'; last=[]; results=[]; window.md=''
   install(data); configureRoute()
   const html=mainMarkup(),header=headerMarkup(),markdown=window.md
   const hits=last.map(x=>x.id),order=results.map(x=>x.id)
   const healthy=healthySources(db.sources,db.meta.health)
   prefs.lang='en'
   return {html,header,markdown,hits,order,healthy,english:mainMarkup(),top:headerMarkup(),md:window.md}
 })()`)
 const {html,header,markdown,hits,order,healthy,english,top,md}=view
 const {meta,summary,sources,topics,resources,resourceAliases,paperAliases,version,reading:archive,search,wire,revision,library}=shell
 const lite={schema:1,axes:shell.axes,checklist:shell.checklist,version,revision,healthy,sources,topics,resources,resourceAliases,paperAliases,
  reading:archive,wire,search,library,summary,issues:[],pulse:{events:[]},rows:[],
  meta:{day:meta.day,stamp:meta.stamp,news_window:meta.news_window,news_hours:meta.news_hours,health:{}}}
 if(simple&&!['mail','feedback'].includes(key)){
  // Cards on the home page and in the digest can open a paper in one request.
  lite.rows=data.rows.map(r=>byId.has(r.id)?{...byId.get(r.id),...r}:r)
  lite.issues=data.issues
  lite.pulse=shell.pulse
  if(key==='thanks')lite.meta=meta
  else if(key==='')Object.assign(lite.meta,{tasks:meta.tasks,gaps:meta.gaps})
 }else if(key==='trending'||key==='news'){
  const ids=new Set(hits)
  for(const m of html.matchAll(/data-key="([\w.-]+)"/g))ids.add(m[1])
  const events=new Set(reading.news.filter(x=>ids.has(x.id)).map(x=>x.event))
  lite.rows=reading.news.filter(x=>events.has(x.event))
  if(key==='trending'){
   lite.known=Object.fromEntries(reading.news.filter(x=>x.eligible&&x.reports[0]===x.id).map(x=>[x.event,x.event_at]))
   lite.meta.tasks={news:meta.tasks?.news}
   lite.issues=reading.issues.slice(0,1).map(({day,number})=>({day,number}))
  }
 }else if(key.startsWith('papers')){
  const parts=Array.from(new Set(index.map(r=>r.part)))
  lite.parts=parts
  lite.order=order.map(id=>{const x=byId.get(id);return [id,parts.indexOf(x.part),x.publication,x.indexedDay,x.indexPart]})
  lite.rows=hits.map(id=>byId.get(id))
 }else if(key==='code'){
  const keep=new Set(hits)
  lite.pulse={...reading.pulse,events:reading.pulse.events.filter(x=>keep.has(x.id)||keep.has(x.rid))}
  const ids=new Set(run('last.map(item=>item.paper?.id)'))
  lite.rows=index.filter(x=>ids.has(x.id))
  lite.meta.resource_dates=meta.resource_dates
 }
 output[key]={html,header,packet:{lite,hits,english,top,markdown,md}}
}
process.stdout.write(JSON.stringify(output))
