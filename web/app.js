'use strict'
const $=sel=>document.querySelector(sel), repo='https://github.com/lijy115/PaperFathom'
let db, papers, news, code, all, map, route, id, q, last, timer
const read=()=>{try{return JSON.parse(localStorage.getItem('pf1'))||{}}catch{return {}}}
let prefs={saved:[],read:[],queue:[],recent:[],interests:[],theme:'system',lang:'zh',progress:{},...read()}
for(const key of ['recent','queue','saved','read','interests'])if(!Array.isArray(prefs[key]))prefs[key]=[]
if(!prefs.progress||typeof prefs.progress!=='object')prefs.progress={}
if(!['system','sun','moon'].includes(prefs.theme))prefs.theme='system'
const en=()=>prefs.lang==='en', t=(cn,eng)=>en()?eng:cn
const esc=s=>String(s??'').replace(/[&<>"']/g,a=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[a]))
let fadeTimer
function toast(s,duration=2400){
 const box=$('#toast')
 clearTimeout(timer);clearTimeout(fadeTimer)
 box.classList.remove('fading')
 box.textContent=s
 if(!s)return
 fadeTimer=setTimeout(()=>box.classList.add('fading'),duration-160)
 timer=setTimeout(()=>{box.textContent='';box.classList.remove('fading')},duration)
}
function persist(){try{localStorage.setItem('pf1',JSON.stringify(prefs))}catch{toast(t('无法写入浏览器存储','Browser storage unavailable'))}}
const paused=()=>prefs.pause||globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches||globalThis.navigator?.hardwareConcurrency<=2
const icons={
expand:'M5 9l7 7 7-7',
info:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M11 11h1v6h1 M12 7v.5',
bell:'M4 17h16l-2-4V9A6 6 0 0 0 6 9v4z M10 20q2 3 4 0 M12 3V2',
options:'M5 12h.2m6.7 0h.2m6.7 0h.2',
edit:'M4 20l1-5L17 3l4 4L9 19z M14 6l4 4',
copy:'M9 9h11v12H9z M15 6V3H4v12h2',
remove:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
pause:'M8 5v14M16 5v14',play:'M6 4l13 8-13 8Z',
trending:'M3 18l7-8 4 4 7-9M14 5h7v7',
home:'M3 3h7v8H3z M14 3h7v5h-7z M3 15h7v6H3z M14 12h7v9h-7z',
news:'M5 20h14a2 2 0 0 0 2-2V4H7v14a2 2 0 0 1-4 0V8h4 M11 8h6m-6 4h6m-6 4h4',
papers:'M6 3h8l5 5v13H6z M14 3v6h5M10 13h5m-5 4h4',
venues:'M3 9l9-6 9 6H3z M6 12v6m6-6v6m6-6v6M3 21h18',
code:'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
daily:'M12 6C9 4 6 4 2 5v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1v14',
saved:'M5 4q0-1 1-1h12q1 0 1 1v17l-7-4-7 4z',
git:'M9 21v-3c-5 1-5-2-7-3m13 6v-4c0-1 0-2-1-2 4 0 7-2 7-6 0-2-1-3-2-4V2l-4 2a15 15 0 0 0-6 0L5 2v3C4 6 3 7 3 9c0 4 3 6 7 6-1 1-1 2-1 3',
mail:'M3 5h18v14H3z M4 6l8 7 8-7',
thanks:'M12 21C10 19 2 14 2 8a5.5 5.5 0 0 1 10-3 5.5 5.5 0 0 1 10 3c0 6-8 11-10 13z',
feedback:'M4 4h16v13H9l-5 4zM8 9h8m-8 4h5',
search:'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0z M16 16l5 5',
menu:'M3 6h18M3 12h18M3 18h18',
sun:'M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
moon:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12z',
system:'M2 4h20v13H2zM12 17v4m-5 0h10',
arr:'M4 12h16m-6-6 6 6-6 6',up:'M6 18 18 6M7 6h11v11',
calendar:'M4 5h16v16H4zM8 3v4m8-4v4M4 10h16',
pulse:'M2 12h5l3-8 4 16 3-8h5',
check:'M4 12l5 5L20 6',link:'M9 15l6-6M8 10l-3 3a4 4 0 0 0 6 6l3-3m-4-8 3-3a4 4 0 0 1 6 6l-3 3',
filter:'M3 6h18m-15 6h12m-9 6h6',back:'M20 12H4m6-6-6 6 6 6',rss:'M4 4a16 16 0 0 1 16 16M4 10a10 10 0 0 1 10 10M5 18h1v1H5z',
}
function icon(k){return '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+icons[k]+'"/></svg>'}
const link=(url,label,cl='')=>'<a href="'+esc(url)+'" class="'+cl+'" '+(url.startsWith('https:')?'target="_blank" rel="noopener noreferrer"':'')+'>'+label+'</a>'
const button=(act,label,key='',cl='',hint='')=>'<button type="button" data-act="'+act+'" data-key="'+esc(key)+'" class="'+cl+'" '+(hint?'aria-label="'+esc(hint)+'" title="'+esc(hint)+'"':'')+'>'+label+'</button>'
// Public links stay native until the complete static document has been verified.
const root=new URL('.',document.currentScript.src).pathname
let doc=document.body.dataset.route
const address=()=>location.pathname+location.search
const views=new Set(['home','events','trending','papers','news','code','venues','saved','daily','search','thanks','feedback','mail'])
const names=new Map([['paper','papers'],['resource','code'],['favorites','saved']])
const url=(name,params={})=>{
 const [original,key]=name.split('/'), page=names.get(original)||original
 if(!views.has(page)||key&&!/^[\w.~%-]+$/.test(key))throw Error('invalid route')
 const query=new URLSearchParams(params).toString()
 return root+(page==='home'?'':page+'/')+(key?encodeURIComponent(key)+'/':'')+(query?'?'+query:'')
}
const path=x=>x.items?url((x.kind==='resource'?'code/':'trending/')+x.id):x.kind==='resource'?url('code/'+db.resources[x.url]):url(x.kind+'/'+x.id)
function primary(key,aliases=shell.paperAliases){
 if(!key||typeof key!=='string')return key
 let value=key
 const parts=value.split('#/')
 if(parts.length===2){
  const [kind,id]=parts[1].split('?')[0].split('/')
  if(!['paper','papers','news','trending','daily','code','resource'].includes(kind)||!id)return key
  value=id
 }
 return Object.hasOwn(aliases,value)?aliases[value]:value
}
// A landing or recent feed can use the compact 30-day index. Archives and
// calendar lookups use complete coverage, even after an in-document transition.
function recentIndex(dest){
 const p=dest.searchParams
 if(doc==='news')return (!p.get('mode')||p.get('mode')==='hot')&&!['q','category','metric'].some(k=>p.get(k))
 return false // Live searches and pagination must include the complete history.
}
async function readIndex(start){
 if(start.wire&&recentIndex(new URL(location.href))){
  try{
   const reading=await readJSON(start.wire)
   if(Array.isArray(reading.news)&&reading.pulse?.events)return {...reading,issues:start.issues,wireOnly:true}
  }catch{/* A partially cached deploy may only have the full index. */}
 }
 return readJSON(start.reading)
}
function navigate(target){
 const dest=new URL(target,location.href)
 if(dest.origin!==location.origin||!dest.pathname.startsWith(root))return
 if(dest.href===location.href){if(flight)cancelVisit();return}
 if(dest.pathname!==location.pathname){
  if(canSwap(dest))return visit(dest)
  location.assign(dest);return
 }
 cancelVisit()
 remember()
 history.pushState({from:address()},'',dest)
 if(db===activePage?.packet.lite&&acceptsSnapshot()&&doc.startsWith('papers')&&activePage.packet.lite.order?.length){
  if(!dest.search||dest.search==='?page=1')mount(activePage)
  loadRoute()
 }else if(doc==='saved'||db===activePage?.packet.lite||db?.wireOnly&&!recentIndex(dest))loadRoute(true)
 else show()
}
async function legacy(){
 const raw=location.hash.slice(2)
 const [slug,...parts]=raw.split('?')
 let fields
 try{fields=slug.replace(/\/$/,'').split('/').map(decodeURIComponent)}catch{return false}
 let [kind,key]=fields
 kind=names.get(kind)||kind
 if(!views.has(kind)||fields.length>2)return false
 if(key){
  if(kind==='code'){
   if(!/^[\w.~%-]{1,350}$/.test(key)||key.includes('..'))return false
   if(!/^r-[a-f0-9]{24}$/.test(key)){
    shell=shell||await readJSON('./start.json')
    if(!Object.hasOwn(shell.resourceAliases,key))return false
    key=shell.resourceAliases[key]
   }
  }else if(kind==='papers'? !/^paper-[a-f0-9]{24}$/.test(key):
           kind==='trending'? !/^event-[a-f0-9]{24}$/.test(key):
           kind==='news'? !/^news-[a-f0-9]{24}$/.test(key):
           kind==='daily'? !/^(archive|\d{4}-\d\d-\d\d)$/.test(key):true)return false
 }
 const query=new URLSearchParams(location.search)
 for(const [k,v] of new URLSearchParams(parts.join('?')))query.set(k,v)
 const next=url(kind+(key?'/'+key:''),query)
 location.replace(next)
 return true
}
function remember(){
 try{sessionStorage.setItem('scroll'+current,String(scrollY))}catch{}
}
document.addEventListener('click',event=>{
 const a=event.target.closest('a[href]')
 const tile=event.target.closest('.tile')
 if(db&&tile&&!event.target.closest('button')&&(!a||a.matches('.read-paper'))&&!event.button&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&!event.shiftKey){
  event.preventDefault();tile.querySelector('h3 a').focus({preventScroll:true});openPaper(map[tile.dataset.paper]);return
 }
 if(!a||event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||
    a.target||a.hasAttribute('download')||a.origin!==location.origin||!a.pathname.startsWith(root)||a.hash)return
 if(document.body.classList.contains('open')){
  document.body.classList.remove('open')
  if(history.state?.drawer){
   event.preventDefault()
   const dest=new URL(a.href)
   if(canSwap(dest))visit(dest,false,true)
   else location.replace(a.href)
   return
  }
 }
 if(!preview&&['home','daily'].includes(route)&&a.pathname.startsWith(root+'papers/paper-')){
  const find=node=>map[node.pathname.split('/').at(-2)]
  if(find(a)){
   results=[...new Set([...document.querySelectorAll('main a[href]')].filter(v=>v.pathname?.startsWith(root+'papers/paper-')).map(find).filter(Boolean))]
   event.preventDefault();a.focus({preventScroll:true});openPaper(find(a));return
  }
 }
 if(db&&a.matches('.rail-story')&&map[a.dataset.key]){
  event.preventDefault()
  previewNews(map[a.dataset.key])
  return
 }
 remember()
 if(db&&(a.pathname===location.pathname||canSwap(new URL(a.href)))){
  event.preventDefault()
  navigate(a.href)
 }else{
  try{sessionStorage.setItem('pf-transition',a.pathname+a.search)}catch{}
 }
})


const terminology={任务:'Task',模态:'Modality',架构:'Architecture',学习:'Learning',机制:'Method',类型:'Type',对象:'Subject',分类:'Classification',分割:'Segmentation',重建:'Reconstruction',配准:'Registration',检测:'Detection',预测:'Prediction',检索:'Retrieval',生成:'Generation',理解:'Understanding',跟踪:'Tracking',视频:'Video',文本:'Text',点云:'Point cloud',病理:'Pathology',高光谱:'Hyperspectral',多光谱:'Multispectral',超声:'Ultrasound',自监督:'Self-supervised',零样本:'Zero-shot',少样本:'Few-shot',对比学习:'Contrastive',强化学习:'Reinforcement',注意力:'Attention',扩散:'Diffusion',蒸馏:'Distillation',对齐:'Alignment',视觉令牌压缩:'Visual token compression',掩码建模:'Masked modeling',综述:'Survey',文献回顾:'Review',基准:'Benchmark',数据集:'Dataset',病灶:'Lesion',场景:'Scene',地表:'Surface',器官:'Organ',智能体:'Agent',研究进展:'Research',开源与发布:'Release',专题动态:'Updates',会议动态:'Conference',地球观测动态:'Earth observation',医学人工智能:'Medical AI'}
const term=k=>en()&&Object.hasOwn(terminology,k)?terminology[k]:k
const source=x=>x.sources.map(k=>db.sources[k]||k).join(' · ')
const head=(title,subtitle='',actions='')=>'<div class="title"><div><h1>'+esc(title)+'</h1><p>'+esc(subtitle)+'</p></div>'+actions+'</div>'
const section=(title,target='',ic='')=>'<div class="heading"><h2>'+(ic?icon(ic):'')+title+'</h2>'+(target?link(target,t('查看全部','View all')+icon('arr'),'more'):'')+'</div>'
const day=()=>new Date(Date.now()+28800000).toISOString().slice(0,10)
const stamp=s=>s?new Date(s).toLocaleString(t('zh-CN','en-GB'),{timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}):'—'
const axes={A01:'Computer vision',A02:'Multimodal AI',A03:'World models',A04:'Vision foundation models',A05:'Generative AI',A06:'Spatial intelligence',A07:'Video understanding',A08:'Embodied AI',A09:'Efficient models',A10:'Trustworthy vision',B01:'General',B02:'Medical imaging',B03:'Remote sensing',B04:'Vertical applications',B05:'Cross-domain',B00:'Unresolved'}
const label=k=>en()?axes[k]||term(k):({B02:'医学影像',B03:'遥感影像'}[k]||db.axes.A[k]||db.axes.B[k]||k)
const status=k=>({accepted:t('已接收','Accepted'),published:t('正式发表','Published'),preprint:t('预印本','Preprint'),notice:t('更正或撤回通知','Editorial notice'),unknown:t('状态待核','Unverified')})[k]
const nav=()=>({home:t('总览','Overview'),daily:t('今日日报','Daily Digest'),news:t('热点新闻','Top Stories'),trending:t('实时快讯','Live Feed'),papers:t('学术论文','Papers'),code:t('开源资源','Open Source'),saved:t('我的收藏','My Library')})
const sub=()=>({git:'GitHub',mail:t('邮件订阅','Subscribe'),thanks:t('致谢','Credits'),feedback:t('反馈','Feedback')})
// Derived work such as Crossref reference expansion cannot compensate for an unavailable source.
function healthySources(sources,health={}){
 return Object.keys(sources).filter(k=>{
  const x=health[k],s=x?.statuses
  return s?.ok>0&&!s.failed&&!s.partial&&!s.pending&&!x.gaps&&!x.limited&&
   (!x.state||['normal','unchanged','empty'].includes(x.state))
 }).length
}
function headerMarkup(){
 const healthy=db.healthy??healthySources(db.sources,db.meta.health)
 const theme={system:t('跟随系统','System'),sun:t('浅色','Light'),moon:t('深色','Dark')}
 return button('menu',icon('menu'),'','mobile',t('导航','Navigation')) +link(url('home'),'<img src="'+root+'mark.svg" alt="PaperFathom" width="29" height="29">','mobile-logo')+'<form id="find">'+icon('search')+'<input aria-label="'+t('全站搜索','Search')+'" placeholder="'+t('搜索论文、新闻、作者、DOI…','Search titles, news, authors, DOI…')+'" value="'+esc(q.q)+'"><kbd>/</kbd></form>'+
 link(url('thanks'),'<i class="'+(healthy===Object.keys(db.sources).length?'ok':'warn')+'"></i>'+t('数据源 ','Sources ')+healthy+'/'+Object.keys(db.sources).length,'health')+
 '<time class="synced">'+t('更新 ','Updated ')+stamp(db.meta.stamp)+' UTC+8</time>'+
 button('pause',icon(paused()?'play':'pause'),'','motion-btn',t(paused()?'恢复动效':'暂停动效',paused()?'Resume motion':'Pause motion'))+button('lang',t('EN','中文'),'','lang')+button('theme',icon(prefs.theme),'','',theme[prefs.theme])
}
function chrome(){
 const active=route==='venues'?'papers':route==='events'?(q.via==='live'?'trending':'news'):route
 for(const a of document.querySelectorAll('aside [data-section]')){
  const selected=a.dataset.section===active
  if(a.classList.contains('active')!==selected){
   a.classList.toggle('active',selected)
   if(selected)a.setAttribute('aria-current','page')
   else a.removeAttribute('aria-current')
  }
 }
 showUnread(cachedUnread())
 const header=$('header'),markup=headerMarkup()
 if(headerKey!==markup){
  if(headerKey||!hydrating||paused()||en()||prefs.theme!=='system')header.innerHTML=markup
  headerKey=markup
 }
 document.documentElement.lang=t('zh-CN','en')
 document.documentElement.dataset.theme=prefs.theme
 document.documentElement.dataset.paused=paused()?'yes':'no'
 document.body.dataset.page=route
 document.body.classList.toggle('single',!!id&&['papers','news','events','daily','code','trending'].includes(route))
 $('#find').onsubmit=e=>{e.preventDefault();navigate(url('search',{q:$('#find input').value.trim()}))}
}
function save(x){let on=prefs.saved.includes(x.id);return button('save',icon('saved'),x.id,on?'on star':'star',on?t('取消收藏','Unsave'):t('收藏','Save'))}
const tags=x=>'<div class="tags">'+[...x.directions.slice(0,2),...x.domains.filter(k=>k!=='B01')].map(k=>link(url('papers',{[k[0]]:k}),esc(label(k)),k[0])).join('')+
(x.repository?link(x.repository,icon('git')+' GitHub','git'):'')+'</div>'
const heat=x=>x.heat?.[q.hours||'720']
const newsInfo=x=>'<p class="guide">'+esc(deskName(deskOf(x)))+(x.action?' · '+esc(x.action):'')+(x.event_at!==x.published_at?t(' · 进展 ',' · Progress ')+stamp(x.event_at):'')+' · '+(x.evidence_chains||x.chains)+t(' 条来源链',' source chains')+(heat(x)!=null?' · '+t('关注度 ','Attention ')+heat(x)+' / '+(q.hours||720)+' h':'')+'</p>'
const levels=()=>t(['范围外','候选复核','正式收录','重点推荐','优先阅读'],['Outside scope','Under review','Indexed','Recommended','Priority read'])
const priority=x=>(x.level||0)+0.7*[...(x.domains||[]),...(x.directions||[]),...(x.topics||[])].some(k=>prefs.interests.includes(k))
const warned=x=>x.status==='notice'||x.event_notice||['withdrawal','correction'].includes(x.action)
function quick(x){
 if(x.event_notice)return '<p class="why">'+link(url('news/'+x.event_notice),t('发布方已更新说明，查看原始通知','Read the publisher update'))+'</p>'
 if(x.kind==='news')return x.news_level!=='E0'&&briefOf(x)?'<p class="reading">'+esc(briefOf(x))+'</p>':''
 if(en()||!x.brief)return ''
 return '<p class="reading"><span>AI · '+(x.ai_state==='completed'?'摘要':'题名')+'</span>'+esc(x.brief.replaceAll('\\%','%'))+'</p>'
}
function materials(x){
 if(x.kind!=='paper')return ''
 const links=x.repository?link(x.repository,'GitHub'+icon('up')):''
 const related=(x.cards||[]).map((item,i)=>link(item.url,
  (item.kind==='datasets'?t('数据集','Dataset'):t('模型卡','Model card'))+(x.cards.length>1?' '+(i+1):'')+icon('up'))).join('')
 return links+related
}
function depthName(x){
 return (en()?['Metadata','Title brief','Abstract analysis','Full-text review','Independent appraisal']:['基础题录','中文速览','摘要解读','全文精读','深度评析'])[x.quality?.depth]
}
function card(x,mini=false){
 if(x.items)return pulseCard(x)
 if(x.kind==='shelf')return '<article>'+save(x)+link(x.target,esc(x.title))+'</article>'
 const paper=x.kind==='paper',res=x.kind==='resource',isNews=x.kind==='news'
 const issuePick=paper&&!x.publisher_rule&&db.issues[0]?.stats?.picks?.includes(x.id)
 let info=paper?[x.publisher_rule?t(x.publisher_rule==='pending'?'出版待核':'已排除 · MDPI',x.publisher_rule==='pending'?'Publisher pending':'Excluded · MDPI'):issuePick?t('本期精选','Issue pick'):levels()[x.level],depthName(x),x.venue_code||source(x),status(x.status),x.date,x.version,x.track&&x.track!=='unknown'?x.track:null]:[res?(x.hub?'Hugging Face · '+x.hub.kind:'GitHub'):source(x),res?t('观测 ','Observed ')+(x.added||'—'):x.date]
 return '<article class="'+(mini?'mini':isNews?'report':paper?'study':'resource')+'">'+save(x)+'<div class="meta">'+(isNews&&q.mode==='hot'?'<b class="number">'+String(last.indexOf(x)+1+12*((+q.page||1)-1)).padStart(2,'0')+'</b>':'')+info.filter(Boolean).map(s=>'<span>'+esc(s)+'</span>').join('')+(prefs.read.includes(x.id)?icon('check'):'')+'</div><h3>'+link(path(x),(res?esc(x.title):titleOf(x)))+'</h3>'+(!en()&&x.title_zh&&!res?'<p>'+esc(x.title)+'</p>':'')+
 (res?'<p>'+esc(x.paper.title)+'</p><p class="guide">'+repoInfo(x)+'</p>':paper&&x.authors.length?'<p>'+esc(x.authors.slice(0,3).join(', '))+(x.authors.length>3?' et al.':'')+'</p>':'')+
 (!res?quick(x):'')+(!mini&&paper?(!en()&&x.level>=3&&x.reason!==x.brief?'<p class="why">'+esc(x.reason)+'</p>':'')+(!x.brief?guide(x):''):isNews?newsInfo(x):'')+tags(x)+(!mini?'<div class="actions">'+link(x.url,t('原文','Source')+icon('up'))+(x.pdf?link(x.pdf,'PDF'+icon('up')):'')+materials(x)+(isNews&&x.event?button('quick',t('速读','Preview'),x.reports[0]):'')+link(path(x),!isNews&&x.ai_state==='completed'?t('AI 解读','AI analysis'):t('查看详情','Details'))+button('read',prefs.read.includes(x.id)?t('标为未读','Mark unread'):t('标为已读','Mark read'),x.id)+button('queue',prefs.queue.includes(x.id)?t('移出待读','Remove from queue'):t('待读','Read later'),x.id)+(paper?'<details class="cite"><summary>'+t('引用','Cite')+'</summary>'+button('bib','BibTeX',x.id)+button('ris','RIS',x.id)+'</details>':'')+'</div>':'')+'</article>'
}
function reading(x){
 const s=x.deep,u=s.doi?'https://pmc.ncbi.nlm.nih.gov/articles/'+encodeURIComponent(s.code.split('.')[0])+'/':'https://arxiv.org/html/'+encodeURIComponent(s.code)
 const labels={problem:'问题价值',innovation:'方法创新',soundness:'技术合理性',rigour:'实验严谨性',generality:'泛化能力',reproduction:'可复现性',transparency:'透明度'}
 return '<section class="review" id="reading"><h2>'+t('七维精读','Evidence review')+' · '+esc(s.reviews.map(v=>v.prompt).filter((v,i,a)=>a.indexOf(v)===i).join(' / '))+' · '+esc(x.quality?.Q?.grade||'U')+'</h2><p>'+t('两次独立模型评阅。核对主文与表格文字，未核查原图、附录或复现实验。U 表示未定级，单项判断待复核。','Two independent model calls on article text and tables. Figures, supplements and reproduction unverified. U means unrated.')+'</p><p><a href="'+u+'">'+(s.doi?'Europe PMC ':'arXiv ')+esc(s.code)+'</a> · CC BY 4.0 · '+s.tables.map(k=>'<a href="'+u+'#'+encodeURIComponent(k)+'">'+esc(k)+'</a>').join(' · ')+'</p>'+s.reviews.map(v=>'<details open><summary>'+esc(v.model)+' · '+stamp(v.at)+' · '+(v.sufficient?t('有依据','Supported'):t('材料待核','Insufficient'))+'</summary><p>'+esc(v.gap)+'</p>'+Object.entries(labels).map(([k,label])=>{const a=v.anchors[k];return '<p><b>'+esc(en()?k:label)+'</b> <meter max="5" value="'+v.scores[k]+'"></meter> '+v.scores[k]+'/5 · <a href="'+u+'#'+encodeURIComponent(a.section)+'">'+esc(a.section)+' +'+a.offset+'</a><br>'+esc(v.reasons[k])+'</p>'}).join('')+'</details>').join('')+'</section>'
}
function reviews(x){
 if(x.deep)return reading(x)
 if(!x.study?.reviews?.length)return ''
 const s=x.study, heads=t(['研究问题','方法贡献','实验证据','适用范围','透明度'],['Question','Innovation','Evidence','Scope','Transparency'])
 return '<div class="review"><h2>'+t('全文文字评阅','Full-text review')+'</h2><p>'+esc(s.reviews.length)+t(' 份模型评阅通过证据检查。材料包括论文正文、表格文字和图注。未核查原图或补充材料，也未复现实验。评阅不足、分歧或边界评分保留 U。',' AI review(s) passed evidence checks. The analysis uses text, tables and captions. Figures, supplements and reproducibility unverified.')+'</p><small>'+link('https://europepmc.org/articles/'+s.pmc,esc(s.pmc))+' · '+link('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')+' · '+esc(s.fingerprint.slice(0,12))+'</small>'+
 (x.qstudy?.reviews?.length?'<h3>'+t('七维独立评阅','Seven-dimension review')+'</h3>'+x.qstudy.reviews.map(r=>'<details><summary>'+esc(r.model)+' · Q-1</summary><dl>'+Object.entries(r.scores).map(([k,n])=>'<dt>'+esc(en()?k:({problem:'问题',innovation:'创新',soundness:'合理性',rigour:'严谨性',generality:'泛化',reproduction:'复现',transparency:'透明度'})[k])+' '+n+' / 5</dt><dd>'+esc(r.reasons[k])+' · § '+esc(r.anchors[k].section)+' · '+r.anchors[k].offset+'</dd>').join('')+'</dl><p>'+esc(r.gap)+'</p></details>').join('')+'<h3>'+t('原五维评阅','Legacy reviews')+'</h3>':'')+
 s.reviews.map(rec=>'<details><summary>'+esc(rec.model)+' · '+esc(rec.prompt)+' · '+stamp(rec.at)+'</summary><dl>'+[...'PIEGT'].map((k,i)=>'<dt>'+heads[i]+' '+rec.scores[k]+' / 5</dt><dd>'+esc(rec.reasons[k])+' <small>§ '+esc(rec.anchors[k].section)+' · '+esc(rec.anchors[k].offset)+'</small></dd>').join('')+'</dl><p>'+esc(rec.gap)+'</p></details>').join('')+'</div>'
}
function assessment(x){
 const a=x.assessment||{}, vals=a.relevance||{}, review=x.quality
 const verdict=({disagreement:t('评阅分歧，待复核','Reviewer disagreement'),insufficient:t('证据不足，待补充','Insufficient evidence'),boundary:t('分值接近等级边界，待复核','Borderline score pending confirmation')})[review?.decision]
 const check=review?.readable?t('正文已核对，复现和外部泛化仍需验证。','Text checked. Reproduction and external validity still need verification.'):t('尚未核对完整正文，请查阅原文的评估设计和适用范围。','Full text not verified. Check evaluation design and scope in the source.')
 const item=(k,zh,name)=>t(zh,name)+' '+(vals[k]??'—')
 const trace=['title','goal','method','task','support'].map((k,i)=>item(k,['标题','摘要目标','方法','任务','辅助'][i],['Title','Objective','Method','Task','Support'][i])).join(' · ')
 return '<h2 id="evidence">'+t('证据与评价依据','Assessment')+'</h2><p class="guide">'+esc(depthName(x)||review?.basis||'')+' · '+esc(check)+'</p>'+
 (review?.counterparts?'<p>'+t('同题待核对','Possible versions')+' · '+Object.keys(review.counterparts).map(k=>link(url('papers/'+k),esc(k))).join(' · ')+'</p>':'')+'<dl>'+
 [[t('研究相关度','Relevance'),review?(review.R>=85?t('高度相关','Strong'):review.R>=70?t('相关','Relevant'):t('待核','Pending'))+' · '+esc(review.basis):esc(trace)+'<br>'+t('证据范围 ','Evidence interval ')+esc(a.range?.join(' – '))+t(' / 100，缺项保留为未知',' / 100 · missing fields are unknown')],
 [t('阅读推荐度','Reading priority'),review?(x.level>=3?t('优先','Priority'):t('按需','Optional'))+' · C '+esc(review.C||'—')+' · '+t('已知权重 ','Evidence coverage ')+esc(review.coverage)+'%':'—'],
 [t('当前证据', 'Evidence used'),esc(review?.basis||'—')+' · '+(x.ai?.basis==='abstract'||x.editorial?t('摘要译读','Abstract reading'):x.signals?.source==='openalex'?t('摘要索引词，未核对摘要原文','Index terms only, abstract text unverified'):x.signals?t('核对过的摘要术语','Verified abstract terms'):x.verification?.abstract_source==='openalex'?t('仅核对摘要索引，解读限于题名','Abstract index matched · title-level reading'):t('元数据核验','Metadata'))],
 [t('七维学术价值','Academic quality'),review?.Q?.score!=null?esc(review.Q.grade+' · '+review.Q.score+' / 100 · '+t('自动双评','Automated review')):verdict?'U · '+esc(verdict):t('U · 需两份充分、一致的全文评阅','U · Full-text reviews missing or inconclusive')],
 [t('范围复评','Scope review'),esc(([review?.model,review?.second].filter(Boolean).join(' + ')||t('规则初筛','Rules'))+' · '+(review?.reviewed_at||'').slice(0,10))],
 [t('既有五维评价','Legacy assessment'),a.academic!=null?esc(x.grade+' · '+a.academic+' / 100 · '+t('模型评阅','AI reviews')):x.body_check&&!x.study&&!x.deep?t('U · 已核验正文可读性，待独立评阅','U · Text verified, independent reviews pending'):x.deep?t('U · 本文采用七维评阅','U · See seven-dimension review'):x.study?t('U · 评阅未达发布条件，待复核','U · awaiting review'):t('U · 缺少全文和独立评阅，暂不评分','U · full text and independent reviews required')],
 [t('复现便利度','Reproducibility'),x.repository?t('有仓库线索，训练与评测条件待核','Repository linked, reproduction unverified'):t('材料不足','Unknown')],
 [t('社区热度','Community'),t('无同领域对照样本','No comparable cohort')],
 [t('迁移潜力','Transfer'),t('待跨领域实验验证','Needs cross-domain evidence')]].map(([k,v])=>'<dt>'+k+'</dt><dd>'+v+'</dd>').join('')+
 '</dl><p>'+t('核对要点　','Review checklist · ')+esc(en()?'Data splits, baseline fairness, uncertainty and scope':(review?.checks||a.rubric||[]).map(k=>db.checklist[k]).join(' · '))+'</p><small>'+t('旧量表全文门槛 E2 · 问题价值 20、创新 25、实验证据 30、泛化 15、透明度 10。','E2 required · Problem 20, innovation 25, evidence 30, generalization 15, transparency 10.')+'</small>'
}
function analysisPanel(x){
 const words=Object.entries(x.clues||{}), pick=x.guided||[]
 return '<div class="evidence"><b>'+t('精读问题','Reading question')+'</b><p>'+esc(t(x.question,'What evidence supports the claim, and which test conditions limit its scope?'))+'</p>'+
 (words.length?'<b>'+t('标题证据','Title evidence')+'</b><p>'+words.map(([cn,w])=>esc(t(cn+' · ','')+w)).join('　/　')+'</p>':'')+'<small>'+
 (pick.length?t('本地模型筛选词项','Local cue selection'):t('规则归纳','Rule based'))+' · '+t('问题供阅读时核对，不代表作者结论。','For verification, not author claims.')+'</small></div>'
}
function guide(x){
 const clues=[...new Set([...(en()?Object.values(x.clues||{}):Object.keys(x.clues||{})),...x.domains.filter(k=>k!=='B01').map(label),...x.directions.map(label),...Object.values(x.facets||{}).flat(),...(x.models||[])])].slice(0,5)
 return '<p class="guide">'+(clues.length?t('阅读线索　','Reading cues · ')+esc(clues.join(' / '))+'　':'')+'<small>'+x.evidence+' · '+(x.evidence==='E2'?t('全文文字','Full text'):x.evidence==='E1'?t('题录与摘要','Metadata & abstract'):t('仅题录','Metadata only'))+'</small></p>'
}
function ocean(){
 let paths=''
 for(let i=0;i<38;i++){
  let y=132+i*2
  paths+='<path d="M0 '+y+' C230 '+(190-i*3)+' 310 '+(24+i*4)+' 505 '+(120+i*2)+' S790 '+(5+i*4)+' 1020 '+(65+i*1.5)+'" stroke="#77fff2" opacity="'+(.14+i*.008)+'"/>'
 }
 return '<svg class="waves" viewBox="0 0 1000 180" preserveAspectRatio="none" aria-hidden="true"><g fill="none" stroke-width="1">'+paths+'</g></svg>'
}
function library(venue=false){
 const items=Object.entries(db.collections||{}).filter(([key])=>venue?/^venues\/[\w-]+$/.test(key):key.startsWith('papers/topics/'))
 return '<div class="pills">'+items.map(([k,g])=>link(root+k+'/',esc(t(g.zh,g.en))+' · '+g.count)).join('')+'</div>'
}
function collections(){
 const names={academic:t('学术精选','Reviewed'),frontier:t('前沿速递 · 预印本','Recent preprints'),venues:t('顶会顶刊','Venues'),open:t('开源推荐 · 仓库待复现','Repository leads'),follow:t('待补查重点','Evidence queue')}
 return '<div class="pills">'+Object.entries(names).map(([key,name])=>link(url('papers',{shelf:key,sort:'priority'}),esc(name),key===q.shelf?'chosen':'')).join('')+'</div>'
}
const interestText=k=>db.pulse.topics[k]?.[en()?1:0]||k
const pulseKind=k=>({repo:'GitHub',story:'Hacker News',models:t('模型','Models'),datasets:t('数据集','Datasets'),spaces:'Spaces'})[k]
const meter=r=>db.pulse.units[r.platform].map((k,i)=>r.counts[i]==null?'':r.counts[i].toLocaleString()+' '+k).filter(Boolean).join(' · ')
const observed=(x,h)=>Date.parse(db.pulse.stamp)-Date.parse(x.seen)<=3600000*h
function pulseCard(x){
 const r=x.items[0],change=r.growth['1']?.delta[0]
 return '<article class="signal">'+save(x)+'<div class="meta"><b>'+esc(pulseKind(r.kind))+'</b> · '+stamp(x.seen)+t(' 观测',' observed')+' · '+esc(meter(r))+'</div><h3>'+link(path(x),esc(x.title))+'</h3>'+
 (r.description?'<p>'+esc(r.description)+'</p>':'')+
 '<div class="tags">'+x.tags.map(k=>link(url('trending',{topic:k}),esc(interestText(k)),'A')).join('')+
 (r.license?'<span>'+esc(r.license)+'</span>':'')+'</div>'+
 '<div class="actions">'+link(x.url,t('原始来源','Source')+icon('up'))+
 (r.discussion?link(r.discussion,t('讨论','Discussion')):'')+
 link(path(x),x.kind==='trending'?t('关注度依据','Attention')+' '+x.score:t('查看资源','Resource details'))+
 (r.platform==='GitHub'?'<small>'+(change==null?t('暂无增长数据','No growth sample yet'):'≈24h '+(change>0?'+':'')+change+' Stars')+'</small>':'')+'</div></article>'
}
// Match links, never project names. Only GitHub release paths inherit the
// repository identity. Other hostnames and Hugging Face paths remain distinct.
function resourceKey(value){
 if(!value)return ''
 try{
  const u=new URL(value)
  if(u.protocol!=='https:'||u.username||u.password||u.port||u.pathname==='/')return ''
  let path=u.pathname.replace(/\/+$/,'')
  if(u.hostname==='github.com')path=path.replace(/^(\/[^/]+\/[^/]+)\/releases\/.+$/i,'$1').replace(/\.git$/i,'').toLowerCase()
  return u.origin+path
 }catch{return ''}
}
const reportLinks=x=>[x.url,...x.attribution?.cited||[]]
function resourceCoverage(x){
 const key=resourceKey(x.url),events=new Map()
 for(const r of [...db.rows,map[x.news]]){
  if(r?.kind!=='news'||!r.event||events.has(r.event))continue
  if(r.id===x.news||key&&reportLinks(r).some(u=>resourceKey(u)===key))events.set(r.event,r)
 }
 if(!events.size)return ''
 return '<section class="resource-news">'+section(t('关联新闻','Related stories'))+[...events.values()].map(r=>
  '<div class="brief">'+link(eventUrl(r),titleOf(r))+'<small>'+esc(source(r))+' · '+esc(r.date)+' · '+link(r.url,t('报道原文','Source')+' ↗')+'</small></div>'
 ).join('')+'</section>'
}
function localResources(reports){
 const refs=new Set(reports.flatMap(reportLinks).map(resourceKey).filter(Boolean))
 const seen=new Set(),items=[]
 const add=(u,id)=>{
  const key=resourceKey(u)
  if(!id||seen.has(key)||!refs.has(key))return
  seen.add(key)
  items.push('<p>'+link(url('code/'+id),t('资源档案 · ','Project · ')+esc(key.slice(8))+icon('arr'))+'</p>')
 }
 for(const [u,id] of Object.entries(db.resources))add(u,id)
 for(const x of db.pulse.events)if(x.rid)add(x.url,x.rid)
 return items.join('')
}
function pulseDetail(x){
 const first=x.items[0]
 const fields=Object.entries({Owner:first.owner,Language:first.language,License:first.license,Task:first.task,Parameters:first.params,arXiv:first.arxiv,Created:first.created,Updated:first.updated,Topics:first.tags?.join(' · ')})
 const parts=t(['时效','平台互动','增长','交叉传播','来源','技术','研究方向'],['Recency','Engagement','Growth','Spread','Provenance','Technology','Research'])
 return button('back',icon('back')+t('返回','Back'))+'<section class="detail">'+save(x)+feedbackFor(x)+'<h1>'+esc(x.title)+'</h1><p>'+t('定时采样 · 首次观测 ','Periodic sample · First seen ')+stamp(x.first)+' · '+t('最近观测 ','Last seen ')+stamp(x.seen)+' UTC+8</p>'+
 '<p class="why">'+(first.kind==='story'?t('社区讨论，内容尚待核实。','Community discussion. Claims unverified.'):t('公开项目记录，许可和复现条件请查阅原始来源。','Public project. Verify licensing and reproducibility at source.'))+'</p>'+
 (first.description?'<p>'+esc(first.description)+'</p>':'')+
 '<div class="actions">'+link(x.url,t('原始来源','Source')+icon('up'),'primary')+
 (x.kind==='trending'&&x.rid?link(url('code/'+x.rid),t('资源档案','Project')):x.kind==='resource'?link(url('trending/'+x.event),t('热点详情','Trending')):'')+
 button('read',prefs.read.includes(x.id)?t('标为未读','Unread'):t('标为已读','Read'),x.id)+button('queue',prefs.queue.includes(x.id)?t('移出待读','Remove from queue'):t('待读','Read later'),x.id)+button('share',icon('link')+t('分享','Share'))+'</div>'+
 '<dl>'+fields.filter(([,v])=>v!=null&&v!=='').map(([k,v])=>'<dt>'+k+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl>'+
 x.items.map(r=>'<h2>'+esc(r.platform)+'</h2><p>'+esc(meter(r))+' · '+stamp(r.seen)+' UTC+8</p>'+
 (r.discussion?link(r.discussion,t('社区讨论','Discussion')+icon('up')):'')+
 (r.release_url?link(r.release_url,'Release '+esc(r.release)+' · '+stamp(r.released)):'')+
 ([1,7,30].map(d=>{const g=r.growth[d];return !g?'':'<p>≈ '+d+' d ('+g.hours+' h) · '+g.delta.map((v,i)=>v==null?'':db.pulse.units[r.platform][i]+' '+(v>0?'+':'')+v).filter(Boolean).join(' · ')+'</p>'}).join('')||'<p>'+t('暂无增长数据。需等待可比的历史快照。','No comparable history yet.')+'</p>')).join('')+
 '<h2>'+t('关注度','Attention')+' · '+x.score+'</h2><p>'+['time','reactions','growth','spread','source','technology','research'].map((k,i)=>parts[i]+' '+(x.parts[k]??'—')).join(' / ')+'</p>'+
 '<p>'+t('PaperFathom 自建指标。按平台分别归一化并交替展示，缺测不加分。与论文评价分开。','PaperFathom normalizes interactions per platform. Missing signals add no points. Independent of paper grades.')+'</p>'+
 x.papers.filter(k=>map[k]).map(k=>'<p>'+link(path(map[k]),titleOf(map[k]))+'</p>').join('')+'</section>'+resourceCoverage(x)
}
const eventUrl=(x,opt={})=>url('events/'+x.event,route==='trending'||q.via==='live'?{...opt,via:'live'}:opt)
const desks={'人工智能':'AI','工业科技':'Industry','医学科技':'Health','遥感航天':'Space & EO','科研开源':'Research & OSS','产业动态':'Business','财经市场':'Markets'}
const oldDesk={'计算机视觉':'人工智能','世界模型':'人工智能','机器人与具身智能':'工业科技','芯片与算力':'工业科技','遥感与航天':'遥感航天','开源与开发':'科研开源','科研前沿':'科研开源','企业动态':'产业动态','政策与产业':'产业动态'}
const sectionOf=d=>Object.hasOwn(desks,d)?d:Object.hasOwn(oldDesk,d)?oldDesk[d]:''
const sectionsOf=x=>x.sections||[sectionOf(x.desk)||x.category]
const newsWindow=()=>db.meta.news_window||24
const natures={'官方发布':'Official','媒体报道':'Media','科研成果':'Research','产品发布':'Product','开源发布':'Open release','社区讨论':'Community','产业动态':'Industry','未证实消息':'Unconfirmed'}
const sourceTypes=()=>({official:t('官方发布','Official'),media:t('科技媒体','Media'),research:t('研究机构','Research'),community:t('社交社区','Community'),opensource:t('开源平台','Open platforms')})
const deskOf=x=>sectionsOf(x)[0]||x.desk||x.category
const deskName=d=>en()?(desks[d]||term(d)):d
const titleOf=x=>esc(en()?x.title_en||x.title:x.title_zh||x.title)
const briefOf=x=>en()?x.brief_en||x.brief:x.brief||x.brief_en
const eligible=x=>!!(x?.eligible&&x.news_level!=='E0'&&x.reports?.[0]===x.id&&briefOf(x)?.trim())
const reportsOf=x=>(x.reports||[x.id]).map(k=>map[k]).filter(Boolean)
const when=x=>x.event_at||x.published_at
const newest=(a,b)=>Date.parse(when(b))-Date.parse(when(a))||a.id.localeCompare(b.id)
const groupOf=x=>x.attribution?.org||source(x)
const outletsOf=rows=>new Set(rows.filter(r=>!r.attribution?.copy).map(groupOf))
const hasEvent=(x,key)=>x.event===key||x.event_aliases?.includes(key)
const deskLabel=x=>'<span class="desk">'+esc(deskName(deskOf(x)))+'</span>'+(x.nature?'<span class="nature '+(x.nature==='未证实消息'?'rumor':x.nature==='官方发布'?'official':'')+'">'+esc(en()?natures[x.nature]||x.nature:x.nature)+'</span>':'')
function mediaStack(x,period=0){
 const rows=reportsOf(x).filter(r=>!period||(!r.backfill&&!r.attribution?.copy&&Date.parse(r.published_at)<=Date.parse(db.meta.stamp)&&Date.parse(db.meta.stamp)-Date.parse(r.published_at)<period*3600000)),names=[...new Set(rows.flatMap(y=>y.sources).map(k=>db.sources[k]||k))]
 const count=period?outletsOf(rows).size:x.chains??outletsOf(rows).size,updates=period?rows.filter(r=>x.advances?.includes(r.id)).length:x.advances?.length
 const total=period?rows.length:x.reports.length
 const stats=[count?count+t(' 独立来源',count===1?' independent source':' independent sources'):'',total+t(' 篇报道',total===1?' report':' reports'),updates?updates+t(' 次进展',updates===1?' update':' updates'):''].filter(Boolean)
 const badges=names.slice(0,4).map(n=>'<i title="'+esc(n)+'">'+esc(Array.from(n).slice(0,2).join(''))+'</i>').join('')
 return '<a class="outlets" href="'+esc(eventUrl(x,{tab:'timeline'}))+'">'+badges+(names.length>4?'+'+(names.length-4):'')+'<span>'+stats.join(' · ')+'</span></a>'
}
// Only independent reports and genuine developments change an event's read state.
function markers(x,rows=reportsOf(x)){
 const seen=new Set(),updates=[]
 for(const r of rows.sort((a,b)=>Date.parse(a.published_at)-Date.parse(b.published_at))){
  if(r.backfill&&!x.backfill)continue
  const org=groupOf(r)
  if(x.advances?.includes(r.id)||!r.attribution?.copy&&!seen.has(org))updates.push(r.id)
  if(!r.attribution?.copy)seen.add(org)
 }
 return updates
}
function validWatch(v){
 return v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.entries(v).filter(([k,a])=>/^[\w-]{2,96}$/.test(k)&&Array.isArray(a)&&a.every(s=>typeof s==='string'&&/^news-[a-f0-9]{24}$/.test(s)))):{}
}
prefs.watch=validWatch(prefs.watch)
const watchKey=x=>[x.event,...x.event_aliases||[]].find(k=>Object.hasOwn(prefs.watch,k))
const unreadEvent=(x,rows)=>markers(x,rows).filter(id=>!(prefs.watch[watchKey(x)]||[]).includes(id)).length
function recordWatch(x,on=true){
 for(const key of [x.event,...x.event_aliases||[]])delete prefs.watch[key]
 if(on)prefs.watch[x.event]=markers(x)
 persist()
}
function watchButton(x){
 const active=watchKey(x),name=active?t('取消关注','Unfollow'):t('关注事件','Follow')
 return button('watch',icon(active?'check':'bell')+name,x.id,active?'following':'',name)
}
function watchList(){
 const rows=news.filter(watchKey).sort((a,b)=>unreadEvent(b)-unreadEvent(a)||newest(a,b))
 last=rows
 return '<section class="watch-list">'+(rows.map(x=>{
  const n=unreadEvent(x)
  return '<article>'+save(x)+'<small>'+esc(deskName(deskOf(x)))+' · '+t('最近报道 ','Latest report ')+stamp(x.latest_report)+'</small><h3>'+link(eventUrl(x),titleOf(x))+'</h3>'+
   '<div class="actions">'+(n?'<b class="unseen">'+n+t(' 条未读进展',' unread updates')+'</b>':'<small>'+t('已读','Up to date')+'</small>')+link(eventUrl(x,{tab:'timeline',latest:'1'}),t('最新进展','Latest update')+icon('arr'))+watchButton(x)+'</div></article>'
 }).join('')||'<p>'+t('关注事件后，新进展会出现在这里。','Follow an event to see its updates here.')+' '+link(url('news'),nav().news+' ↗')+'</p>')+'</section>'
}
function samples(x,h,col=1,large=false){
 if(!large&&h===24)col=6
 const pts=(x.samples||[]).filter(p=>Number.isFinite(p[col])&&Date.parse(db.meta.stamp)-Date.parse(p[0])<=h*36e5)
 if(pts.length<2)return '<small>'+t('走势积累中','Collecting samples')+'</small>'
 const peak=Math.max(1,...pts.map(p=>p[col])),begin=Date.parse(pts[0][0]),dur=Date.parse(pts.at(-1)[0])-begin||1
 let prev=null,gap=false
 const chart=pts.map(p=>{
  const u=6+(Date.parse(p[0])-begin)/dur*288,v=70-60*p[col]/peak
  const thinned=prev&&Date.parse(db.meta.stamp)-prev.time>72*36e5
  const broken=prev&&Date.parse(p[0])-prev.time>(thinned?12:3)*36e5
  if(broken)gap=true
  const stroke=prev&&!broken?'<line x1="'+prev.u+'" x2="'+u+'" y1="'+prev.v+'" y2="'+v+'"/>':''
  prev={u,v,time:Date.parse(p[0])}
  return stroke+'<circle cx="'+u+'" cy="'+v+'" r="3"><title>'+stamp(p[0])+' · '+p[col]+'</title></circle>'
 }).join('')
 const diff=pts.at(-1)[col]-pts[0][col]
 return '<div class="tide '+(large?'full':'')+'"><svg viewBox="0 0 300 80" role="img" aria-label="'+t('观测序列','Samples')+'">'+chart+'</svg><small>'+(diff>0?'↑ +':diff<0?'↓ ':'― ')+(+diff.toFixed(2))+(large?'':col===6?t(' · 近24小时',' · Last 24h'):t(' · 30天口径',' · 30d score'))+(large?' · '+t('峰值 ','Peak ')+Math.max(...pts.map(p=>p[col]))+' · '+stamp(pts[0][0])+' — '+stamp(pts.at(-1)[0])+(gap?t(' · 采样缺口',' · Gaps'):'')+(h>72?t(' · 历史观测按间隔保留',' · Older samples are thinned'):''):'')+'</small></div>'
}
function indicatorCredit(x){
 if(!x.sources?.includes('eurostat'))return ''
 return '<small>'+t('英文原始公告由欧盟统计局（Eurostat）在 Europa 发布','First published in English by Eurostat on Europa')+
  ' · © European Union '+esc(x.published_at.slice(0,4))+' · '+link('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')+
  t('。PaperFathom 独立编写双语摘要并负责中文表述。欧盟统计局不承担改写责任，原文为准。',
   '. PaperFathom is responsible for the bilingual summary and Chinese wording. Eurostat is not responsible for these adaptations. The original text prevails.')+'</small>'
}
function overviewNote(x){
 const r=reportsOf(x),s=map[x.summary_from]?.story||x.story||{}
 const entry=k=>en()?s[k+'_en']||s[k]:s[k]||s[k+'_en']
 const notes=[['overview','事件概览','Summary'],['highlights','核心看点','Key points'],['reason','为什么值得关注','Why it matters'],['impact','可能影响 · 研判','Possible implications']].filter(([k])=>entry(k))
 const level=x.news_level||'E0'
 const basis={E0:t('材料待补查','Awaiting evidence'),E1:t('来源简讯','Source brief'),E2:t('有据摘要','Documented summary'),E3:t('多源解读','Multi-source reading')}
 const refs=(s.refs||[]).map(k=>map[k]).filter(a=>a&&r.includes(a))
 let note=notes.length?notes.map(([k,z,e])=>'<h3>'+t(z,e)+'</h3><p>'+esc(entry(k))+'</p>').join(''):
  level!=='E0'&&briefOf(x)?'<p>'+esc(briefOf(x))+'</p>':'<p>'+t('目前仅有题名，等待补充可核实的材料。','Headline only. More evidence is needed.')+'</p>'
 if(s.market){
  const labels={data:t('核心数据','Key figures'),companies:t('涉及企业','Companies'),industries:t('涉及行业','Industries'),reaction:t('市场反应 · 已报道','Reported market reaction'),risk:t('风险与不确定性','Risks & uncertainties')}
  note='<h3>'+t('事件概览','Overview')+'</h3><p>'+esc(entry('overview')||briefOf(x))+'</p>'+
   Object.entries(labels).map(([k,label])=>{const v=s.market[k+(en()?'_en':'')];return v?'<h3>'+label+'</h3><p>'+esc(v)+'</p>':''}).join('')+
   (entry('impact')?'<h3>'+t('潜在影响 · 分析','Potential impact · analysis')+'</h3><p>'+esc(entry('impact'))+'</p>':'')
 }
 const uncertain=x.nature==='未证实消息'?'<p class="alert">'+t('尚未获得独立确认。','Not independently confirmed.')+'</p>':''
 return '<div id="news-reading" class="evnote"><b>'+(s.model?(notes.length?t('AI 解读','AI analysis'):t('AI 简讯','AI brief'))+' · ':'')+esc(level)+' · '+esc(basis[level])+'</b>'+uncertain+note+
  (s.model?'<small>'+esc(s.model)+' · '+stamp(s.at)+'</small>':'')+'</div>'+
  '<h2>'+t('信息来源与参考材料','Sources & references')+'</h2><ol class="evidence-links">'+(refs.length?refs:r).map(y=>'<li>'+link(y.url,esc(source(y))+' · '+esc(y.title)+icon('up'))+indicatorCredit(y)+'</li>').join('')+'</ol>'
}
function leadReport(x){
 const lastStep=map[x.advances?.at(-1)]
 return lastStep?.eligible&&briefOf(lastStep)&&!lastStep.backfill&&!lastStep.recovered&&!lastStep.check?.recovered?lastStep:map[x.summary_from]||x
}
function boardCard(x,i,h,live=false){
 const report=leadReport(x)
 const points=x.heat?.[h]
 const date=when(x),clock=stamp(date).slice(-5)
 const time='<time datetime="'+esc(date)+'" title="'+esc(date)+'">'+(live?clock:stamp(date))+'</time>'
 const score=points==null?'':'<div class="scorebox"><small>'+t('关注度','Attention')+'</small><strong>'+points+'</strong>'+(!live?samples(x,h):'')+'</div>'
 const ai=t('AI 解读','AI analysis')
 return '<article class="story s'+i+'" tabindex="0" data-event="'+esc(x.event)+'"><div class="place">'+(live?time:'No.'+String(i+1).padStart(2,'0'))+'</div><div class="eyebrow">'+deskLabel(live&&q.desk&&sectionsOf(x).includes(q.desk)?{...report,sections:[q.desk]}:report)+(report.backfill?'<small>'+t('历史补录','Backfill')+'</small>':'')+(live?'':time)+'</div>'+score+
 '<div class="storycopy"><h3>'+link(eventUrl(x),titleOf(report))+'</h3><p class="story-blurb">'+esc(briefOf(report))+'</p></div>'+
 '<div class="storyfoot">'+mediaStack(x,live?0:h)+'<div class="actions">'+button('analysis',ai,x.id,'read-news')+link(eventUrl(x),t('事件详情','Details'))+
 (live?link(report.url,t('原文','Source')+icon('up')):'')+button('quick',t('速读','Preview'),x.id)+save(x)+button('share',icon('link'),x.id,'',t('分享','Share'))+'</div></div></article>'
}
function windowLinks(name,range,h,params=q){
 return '<div class="tabs periods">'+range.map(n=>link(url(name,{...params,hours:n,page:1}),n>24?n/24+' d':n+' h',n===h?'selected':'')).join('')+'</div>'
}
function rankedStories(rows){
 const h=newsWindow(),stamp=Math.max(Date.parse(db.meta.stamp),Date.now()),seen=new Set()
 let markets=0
 return rows.filter(x=>eligible(x)&&x.heat?.[h]!=null&&stamp-Date.parse(when(x))<h*36e5&&Date.parse(when(x))<=stamp)
  .sort((a,b)=>b.heat[h]-a.heat[h]||newest(a,b)).filter(x=>{
   if(seen.has(x.event))return false
   const tags=sectionsOf(x)
   if((x.live_market??(tags.includes('财经市场')&&tags.every(k=>['产业动态','财经市场'].includes(k))))&&++markets>3)return false
   seen.add(x.event);return true
  }).slice(0,10)
}
function headlines(){
 const h=newsWindow(),picks=rankedStories(news)
 const reports=picks.flatMap(reportsOf).filter(r=>!r.backfill&&!r.attribution?.copy&&Date.parse(r.published_at)<=Date.parse(db.meta.stamp)&&Date.parse(db.meta.stamp)-Date.parse(r.published_at)<h*36e5)
 const more=news.filter(x=>eligible(x)&&!picks.includes(x)).sort(newest).slice(0,3)
 const archive=link(url('news',{mode:'archive'}),t('事件归档','Event archive')+icon('arr'),'more')
 const end=picks.length%2===0&&picks.length?'<div class="archive-cell">'+archive+more.map(x=>link(eventUrl(x),'<small>'+stamp(when(x))+'</small> '+titleOf(x))).join('')+'</div>':''
 const age=Math.max(0,Math.floor((Date.now()-Date.parse(db.meta.stamp))/60000))
 const updated=!globalThis.building&&age<60?t(age+' 分钟前更新','Updated '+age+' min ago'):stamp(db.meta.stamp)+' UTC+8'
 return head(nav().news+' · TOP 10',t('近 '+h+' 小时','Last '+h+' hours')+' · '+outletsOf(reports).size+t(' 家来源',' sources')+' · '+reports.length+t(' 篇报道',' reports')+' · '+updated,archive)+
 '<div class="ranking">'+(picks.map((x,i)=>boardCard(x,i,h)).join('')||'<p>'+t('本窗口暂无合格事件','No eligible events')+'</p>')+end+'</div>'
}
function streamTabs(){
 return '<div class="tabs">'+[['',nav().trending],['hot',t('平台热门','Platform charts')],...['GitHub','Hugging Face','Hacker News'].map(s=>[s,s])].map(([k,v])=>link(url('trending',k==='hot'?{mode:k}:k?{platform:k}:{}),v,k===(q.platform||'hot')?'selected':'')).join('')+'</div>'
}
const feedURL=opts=>url('trending',Object.fromEntries(Object.entries({mode:q.mode,desk:sectionOf(q.desk),q:q.q,tag:q.tag,bucket:q.bucket,...opts}).filter(([,v])=>v)))
// Rolling hours are half-open, except the last bin includes the snapshot instant.
const HOUR=36e5
function pulseBucket(value,asOf){
 const start=asOf-24*HOUR,at=Date.parse(value)
 if(!value?.includes('T')||!Number.isFinite(at)||at<start||at>asOf)return null
 return start+Math.min(23,Math.floor((at-start)/HOUR))*HOUR
}
function railHeading(symbol,name,extra=''){
 return '<h2>'+icon(symbol)+esc(name)+(extra?'<small>'+esc(extra)+'</small>':'')+'</h2>'
}
const railEmpty=text=>'<p class="rail-empty">'+esc(text)+'</p>'
function pulseHours(rows,asOf){
 const start=asOf-24*HOUR
 const periods=Array.from({length:24},(_,i)=>({start:start+i*HOUR,total:0}))
 const samples=new Set((db.meta.news_hours||[]).map(at=>pulseBucket(at,asOf)))
 let total=0
 for(const x of rows){
  const at=pulseBucket(when(x),asOf)
  if(at===null)continue
  periods[(at-start)/HOUR].total++;total++
 }
 const peak=periods.reduce((best,item)=>item.total>best.total?item:best)
 const clock=at=>stamp(new Date(at).toISOString()).slice(-5)
 const interval=at=>clock(at)+'–'+clock(at+HOUR)
 const gap=periods.some(p=>!samples.has(p.start))
 const bars=periods.map(({start:at,total:n},i)=>{
  const iso=new Date(at).toISOString(),selected=+q.bucket===at,sampled=samples.has(at)
  const tip=stamp(iso)+' — '+clock(at+HOUR)+' · '+n+t(' 条',' events')+(sampled?'':t(' · 采样缺口',' · Sampling gap'))
  const cl=(selected?'chosen ':'')+(sampled?'':'absent ')+(i===23?'now':'')
  const height=n?Math.max(3,47*n/peak.total):sampled?1.5:0
  return '<a href="'+esc(feedURL({bucket:selected?'':at}))+'" aria-label="'+esc(tip)+'" class="'+cl+'"'+(selected?' aria-current="true"':'')+'><b>'+esc(tip)+'</b>'+
   '<svg viewBox="0 0 10 48" preserveAspectRatio="none" aria-hidden="true"><rect x="0" width="10" y="'+(48-height)+'" height="'+height+'" rx="1.4"/></svg></a>'
 }).join('')
 const axis=[0,6,12,18,23].map(n=>'<span>'+clock(start+n*HOUR)+'</span>').join('')
 return '<div class="rhythm" data-panel="activity" data-total="'+total+'">'+railHeading('pulse',t('资讯节奏','Activity'),'24h')+
 '<div class="hourly">'+bars+'</div><div class="hour-labels" aria-hidden="true">'+axis+'</div>'+
 '<div class="hour-info"><span>'+t('近 24 小时','Last 24h')+'</span><b>'+total+t(' 条快讯',' events')+'</b></div>'+
 (total?'<div class="hour-info"><span>'+t('最活跃时段','Peak hour')+'</span><b>'+interval(peak.start)+'</b></div>':'')+
 (gap?'<small class="gap-note">'+t('虚线表示采样缺口','Dashed intervals have gaps')+'</small>':'')+'</div>'
}
function attentionDelta(x,h){
 const [a,b]=(x.samples||[]).slice(-2)
 if(h!==24||!a||!b||![a[6],b[6]].every(Number.isFinite)||x.heat[h]!==b[6])return ''
 const span=Date.parse(b[0])-Date.parse(a[0])
 if(!(span>0&&span<=3*HOUR&&Date.parse(db.meta.stamp)-Date.parse(a[0])<=24*HOUR))return ''
 const delta=Number((b[6]-a[6]).toFixed(2))
 return delta?'<span class="delta" title="'+esc(stamp(a[0])+' → '+stamp(b[0]))+'">'+(delta>0?'↑ ':'↓ ')+Math.abs(delta)+'</span>':''
}
function topPanel(){
 const h=newsWindow()
 const list=rankedStories(news).slice(0,5).map((x,i)=>
  '<li data-event="'+esc(x.event)+'"><b>0'+(i+1)+'</b><div>'+
  '<a class="rail-story" href="'+esc(eventUrl(x))+'" data-key="'+esc(x.id)+'">'+titleOf(leadReport(x))+'</a>'+
  '<small>'+t('关注度 ','Attention ')+x.heat[h]+attentionDelta(x,h)+'</small></div></li>').join('')
 return '<div class="rail-top" data-panel="top">'+railHeading('news',t('当前热点','Top Stories'),h+'h')+
 (list?'<ol>'+list+'</ol>':railEmpty(t('当前暂无符合条件的事件','No qualifying events at present')))+
 link(url('news'),t('完整榜单','Full ranking')+icon('arr'),'rail-link')+'</div>'
}
function digestPanel(){
 const issue=db.issues?.[0]
 return '<div class="rail-digest" data-panel="digest">'+railHeading('daily',t('今日日报','Daily Digest'))+
 (issue?'<p>'+esc(issue.day)+' · '+t('第 '+String(issue.number).padStart(3,'0')+' 期','Issue '+issue.number)+'</p>'+
 link(url('daily/'+issue.day),t('阅读最新一期','Read latest issue')+icon('arr'),'rail-link'):railEmpty(t('尚未发布','No issues yet')))+'</div>'
}
function feedRail(rows,asOf,items,bucket){
 const hint=t('资讯节奏 · 热门话题 · 当前热点','Activity · Topics · Top Stories')
 return '<div class="feed-context" role="complementary" aria-label="'+t('快讯参考','Feed context')+'">'+
 '<details class="context-switch"><summary aria-controls="feed-panels">'+icon('pulse')+hint+icon('expand')+'</summary></details>'+
 '<div id="feed-panels">'+pulseHours(rows,asOf)+topicPanel(items,bucket)+topPanel()+
 '<div class="rail-cursor" data-panel="continue">'+railHeading('saved',t('继续阅读','Continue Reading'))+'<div class="cursor-copy">'+cursorPrompt()+'</div></div>'+
 digestPanel()+'</div></div>'
}
function collectionTime(){
 const task=db.meta.tasks?.news,latest=task?.finished_at||task?.last_success_at
 const state={failed:t('采集异常','Collection failed'),partial:t('部分来源已更新','Partial coverage'),running:t('采集中','Collecting')}[task?.status]
 return (latest?stamp(latest)+' UTC+8':'—')+(state?' · '+state:'')
}
const searchAliases=[
 ['nvidia','英伟达','英偉達','nvda'],['deepmind','谷歌深度思维'],['openai','开放人工智能'],
 ['美联储','美聯儲','美国联邦储备','聯邦儲備','federal reserve','fedwire'],
 ['欧洲央行','歐洲央行','欧洲中央银行','european central bank','ecbwire'],
 ['加拿大央行','加拿大中央银行','bank of canada','bocwire'],
 ['英国财政部','英國財政部','hm treasury','uktreasury'],
 ['美国证监会','美國證監會','美国证券交易委员会','securities and exchange commission','secwire'],
 ['国家统计局','國家統計局','national bureau of statistics','nbswire'],
 ['世界模型','world model'],['具身智能','embodied ai'],['医学影像','medical imaging'],
 ['芯片','semiconductor','chip'],['上证指数','上證指數','sse composite','000001.sh'],
 ['机器之心','syncedreview'],['量子位','qbitai'],['github','github.com'],['hugging face','huggingface']
]
const normalizeWire=value=>value.normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim()
const wireIndex=new WeakMap()
function wireText(x){
 if(!wireIndex.has(x)){
  const text=reportsOf(x).flatMap(y=>[y.title,y.title_zh,y.title_en,y.brief,y.brief_en,y.desk,y.category,y.nature,
   ...sectionsOf(y),...y.fine_tags||[],...y.beats||[],...y.sources||[],source(y),y.attribution?.org,y.url,
   ...y.companies||[],...y.models||[],...y.entities||[],...(y.topics||[]).map(k=>db.topics?.[k]||k),
   ...(y.sources||[]).map(key=>db.sources?.[key]),
   ...(y.directions||[]).flatMap(d=>[axes[d],db.axes?.A?.[d]]),...(y.domains||[]).flatMap(d=>[axes[d],db.axes?.B?.[d]])])
  wireIndex.set(x,normalizeWire(text.join(' ')))
 }
 return wireIndex.get(x)
}
// Match an entire tag first. Only unambiguous names may also match in free text.
// The same stable keys drive counts and filters in the static and interactive views.
const mentions=[
 ['NVIDIA','NVIDIA','英伟达','英偉達','NVDA'],['Google','Google','谷歌'],
 ['Microsoft','微软'],['OpenAI','OpenAI','开放人工智能'],['Anthropic','Anthropic'],
 ['ChatGPT','ChatGPT'],['DeepSeek','DeepSeek','深度求索'],['Claude','Claude'],
 ['DeepMind','DeepMind','谷歌深度思维'],['Meta','Meta'],['Tesla','特斯拉'],
 ['Tencent','腾讯'],['Moore Threads','摩尔线程'],['Huawei','华为'],
 ['World models','世界模型','world model','H05','A03'],
 ['Embodied AI','具身智能'],['Humanoid robots','人形机器人','humanoid robot'],
 ['Autonomous driving','自动驾驶'],['AI chips','AI 芯片','AI芯片','AI chip'],
 ['Medical imaging','医学影像'],['Remote sensing','遥感'],
 ['Gemini','Gemini'],['Qwen','通义千问'],['ChatGLM','ChatGLM'],['Grok','Grok'],
 ['TSMC','台积电','台積電'],['AMD','超威半导体'],['Alibaba','阿里巴巴'],
 ['Federal Reserve','美联储'],['S&P 500','标普500','标普 500']
]
const topicNames=[...mentions,
 ['AI','人工智能','Artificial Intelligence','H01'],['LLMs','大语言模型','LLM','H02'],
 ['Multimodal AI','多模态','H03','A02'],['Computer vision','计算机视觉','H04','A01'],
 ['Robotics & embodied AI','机器人与具身智能','H06'],['Chips & compute','芯片与算力','H08'],
 ['Industrial AI','工业智能','H07'],['Open development','开源与开发','H09','开源项目'],
 ['AI tools','AI 开发工具','H10'],['Medical AI','医学人工智能','H11'],
 ['Space & Earth','遥感与航天','H12','遥感与空间科技'],
 ['Industry & manufacturing','工业制造'],['Earnings & capital','财报与资本'],
 ['Funds & securities','基金证券'],['Macro policy','宏观与政策'],['Commodities','大宗商品']
]
const topicAliases=new Map()
for(const entry of topicNames){
 const [english,zh]=entry,topic={key:normalizeWire(english),english,zh}
 for(const name of entry)topicAliases.set(normalizeWire(name),topic)
}
const broadTags=new Set([...Object.keys(desks),...Object.values(desks),'AI','企业动态','科研前沿','政策与产业','产品发布','媒体报道','官方发布','开源发布','科技企业','美国','中国'].map(normalizeWire))
const matchNames=mentions.map(names=>{
 const aliases=[...new Set(names)].filter(s=>!/^[A-Z]\d\d$/.test(s))
 const pattern=aliases.map(n=>/^[a-z]/i.test(n)?'(?<![a-z0-9])'+n+'(?![a-z0-9])':n).join('|')
 return [names[0],new RegExp(pattern,'i')]
})
const topicsByLead=new WeakMap()
function eventTopics(x){
 if(topicsByLead.has(x))return topicsByLead.get(x)
 const topics=new Map()
 function add(raw,controlled=false){
  if(typeof raw!=='string')return
  const label=raw.trim(),token=normalizeWire(label),alias=topicAliases.get(token)
  if(token.length<2||token.length>46||(!alias&&broadTags.has(token))||!/[\p{L}]/u.test(token))return
  if(!alias&&(controlled||/^[a-z]\d{2,}$/i.test(token)||/https?:|[<>{}\n]|[。；，]/.test(label)))return
  topics.set(alias?.key||token,alias||{key:token,zh:label,english:label})
 }
 for(const r of reportsOf(x)){
  for(const k of ['fine_tags','entities','companies','models','topics']){
   for(const term of Array.isArray(r[k])?r[k]:[])add(k==='topics'?db.topics?.[term]||term:term)
  }
  for(const tag of [...r.beats||[],...r.directions||[],...r.domains||[]])add(tag,true)
  const text=[r.title,r.title_zh,r.title_en,r.brief,r.brief_en].join(' ')
  for(const [name,pattern] of matchNames)if(pattern.test(text))add(name)
 }
 topicsByLead.set(x,topics)
 return topics
}
function topicCounts(rows,asOf){
 const totals=new Map(),seen=new Set()
 for(const r of rows){
  if(!eligible(r)||!r.event||seen.has(r.event)||pulseBucket(when(r),asOf)===null)continue
  seen.add(r.event)
  for(const [key,term] of eventTopics(r)){
   if(!totals.has(key))totals.set(key,{...term,count:0})
   totals.get(key).count++
  }
 }
 const specific=[...totals.values()].filter(term=>term.key!=='ai')
 return (specific.length?specific:[...totals.values()]).sort((a,b)=>b.count-a.count||a.key.localeCompare(b.key,'en'))
}
function topicPanel(items,bucket){
 const list=items.slice(0,8).map(({key,zh,english,count})=>{
  const selected=key===q.tag
  return '<a href="'+esc(feedURL({tag:selected?'':key}))+'"'+(selected?' aria-current="true"':'')+'><span>'+esc(t(zh,english))+'</span><b>'+count+'</b></a>'
 }).join('')
 return '<div class="rail-topics" data-panel="topics">'+railHeading('trending',t('热门话题','Trending Topics'),bucket?'1h':'24h')+
 '<div class="topic-list">'+(list||railEmpty(t('该时段暂无可统计的话题','No topics in this interval')))+'</div></div>'
}
function feedHeading(r,mode){
  const ms=Date.parse(when(r)),recent=!globalThis.building&&Date.now()>=ms&&Date.now()-ms<600000
  const d=beijingDay(when(r)),period=mode==='timeline'?' · '+stamp(when(r)).slice(-5,-2)+':00':''
  return (recent?t('刚刚','Just in'):d===day()?t('今天','Today'):d===offsetDay(day(),-1)?t('昨天','Yesterday'):t('更早','Earlier'))+' · '+d+period
}
function syncDates(){
 if(doc==='trending'&&$('.newsfeed')&&q.mode!=='attention'){
  let previous=''
  for(const article of document.querySelectorAll('.newsfeed .story')){
   const item=last.find(x=>x.event===article.dataset.event)
   if(!item)continue
   const label=feedHeading(item,q.mode)
   const h=article.previousElementSibling?.matches('h2')?article.previousElementSibling:null
   if(previous===label)h?.remove()
   else if(!h||(h.querySelector('span')||h).textContent!==label){
    const title=h||document.createElement('h2')
    const text=title.querySelector('span')||title
    text.textContent=label
    if(!h)article.before(title)
   }
   previous=label
  }
 }
 if(doc==='news'&&$('.ranking')){
  const summary=$('main .title p')
  const age=Math.max(0,Math.floor((Date.now()-Date.parse(db.meta.stamp))/60000))
  const status=age<60?t(age+' 分钟前更新','Updated '+age+' min ago'):stamp(db.meta.stamp)+' UTC+8'
  if(summary&&!summary.textContent.endsWith(status))summary.textContent=summary.textContent.slice(0,summary.textContent.lastIndexOf(' · ')+3)+status
 }
}
function feedSelection(filters){
 const mode=filters.mode||'live',asOf=Date.parse(db.meta.stamp),h=newsWindow()
 const published=news.filter(x=>eligible(x)&&Date.parse(when(x))<=asOf)
 const category=sectionOf(filters.desk)
 const age=asOf-Number(filters.bucket)
 const bucket=age>=HOUR&&age<=24*HOUR&&age%HOUR===0?+filters.bucket:0
 const query=normalizeWire(filters.q||'')
 const phrase=searchAliases.find(a=>a.includes(query))
 const terms=phrase?[phrase]:query.split(' ').filter(Boolean).map(k=>searchAliases.find(a=>a.includes(k))||[k])
 const base=published.filter(x=>{
  if(category&&!sectionsOf(x).includes(category))return false
  if(mode==='priority'&&!(x.advances?.length||x.evidence_chains>1||(['E2','E3'].includes(x.news_level)&&['科研成果','官方发布','开源发布'].includes(x.nature))))return false
  return terms.every(group=>group.some(word=>wireText(x).includes(word)))
 })
 const tagged=filters.tag?base.filter(x=>pulseBucket(when(x),asOf)!==null&&eventTopics(x).has(filters.tag)):base
 const rows=bucket?tagged.filter(x=>pulseBucket(when(x),asOf)===bucket):tagged
 const scoreFirst=mode==='attention'
 rows.sort((a,b)=>(scoreFirst?(b.heat?.[h]??-1)-(a.heat?.[h]??-1):0)||newest(a,b))
 return {published,base,tagged,rows,category,bucket,scoreFirst,mode,asOf,h}
}
function feedView(){
 const {published,base,tagged,rows,category,bucket,scoreFirst,mode,asOf,h}=feedSelection(q)
 const today=published.filter(x=>beijingDay(when(x))===day())
 const choices=(key,items,selected)=>items.map(([k,v])=>link(feedURL({[key]:k}),esc(v),k===selected?'selected':'')).join('')
 const modes=choices('mode',[['live',t('全部','All')],['priority',t('重点','Highlights')],['timeline',t('时间线','Timeline')],['attention',t('高关注','Popular')]],mode)
 const desk=choices('desk',[['',t('全部','All')],...Object.keys(desks).map(k=>[k,deskName(k)])],category)
 const pages=Math.ceil(rows.length/20),page=Math.max(1,Math.min(pages,parseInt(q.page)||1))
 last=rows.slice((page-1)*20,page*20)
 const counts=new Map()
 if(!scoreFirst)for(const row of rows){
  const date=beijingDay(when(row))
  counts.set(date,(counts.get(date)||0)+1)
 }
 let heading='',cards=''
 for(const r of last){
  const label=feedHeading(r,mode)
  if(label!==heading&&!scoreFirst){
   heading=label
   const size=counts.get(beijingDay(when(r)))
   cards+='<h2><span>'+esc(label)+'</span>'+(mode==='timeline'||label.startsWith(t('刚刚','Just in'))?'':'<small>'+size+t(' 条',' events')+'</small>')+'</h2>'
  }
  cards+=boardCard(r,4,h,true)
 }
 const hint=t('搜索快讯、企业、来源','Search news, companies, sources')
 const f='<form id="flash-filters" role="search">'+icon('search')+'<input name="q" type="text" autocomplete="off" aria-label="'+hint+'" placeholder="'+hint+'" value="'+esc(q.q)+'">'+
  '<button type="button" class="clear-query" aria-label="'+t('清空搜索','Clear search')+'"'+(q.q?'':' hidden')+'>×</button></form>'
 const topics=topicCounts(bucket?base.filter(x=>pulseBucket(when(x),asOf)===bucket):base,asOf)
 const selected=topics.find(item=>item.key===q.tag)||topicAliases.get(q.tag)
 const tag=selected?t(selected.zh,selected.english):q.tag
 const chips=(q.tag?link(feedURL({tag:''}),esc(tag)+' · 24h ×','clear-tag'):'')+
  (bucket?link(feedURL({bucket:''}),stamp(new Date(bucket).toISOString())+'–'+stamp(new Date(bucket+HOUR).toISOString()).slice(-5)+' ×','clear-hour'):'')
 const count='<div class="feed-count">'+(chips?'<span>'+chips+'</span>':'')+'<span>'+rows.length+t(' 条快讯',' results')+' '+link(url('trending'),t('重置','Reset'))+'</span></div>'
 const pager=pages>1?'<div class="pager">'+(page>1?link(feedURL({page:page-1}),t('上一页','Previous')):'')+page+' / '+pages+(page<pages?link(feedURL({page:page+1}),t('下一页','Next')):'')+'</div>':''
 return head(nav().trending,t('今日可读 ','Today · ')+today.length+t(' 条 · ',' events · ')+outletsOf(today.flatMap(reportsOf)).size+t(' 家机构 · 最近采集 ',' organizations · Last collection ')+collectionTime(),link(url('trending',{mode:'hot'}),t('平台热门','Platform charts')+icon('arr'),'more'))+
 '<div class="flash-layout"><div class="flash-filter"><div class="modes">'+modes+f+'</div><div class="desk-filter">'+desk+'</div></div>'+
 feedRail(tagged,asOf,topics,bucket)+'<div class="feed-stream"><div class="flash-alert" aria-live="polite"></div><div class="newsfeed">'+count+
 (cards||'<p class="empty">'+t('当前筛选下未发现匹配的快讯。','No matching events in this view.')+'</p>')+'</div>'+pager+'</div></div>'
}
// A reading position belongs to this browser. The static packet never contains visitor data.
const cursorPrompt=()=>railEmpty(t('打开快讯或停留阅读后，这里会保留你的位置。','Open a story or pause while scrolling to save your place.'))
function feedCursor(){
 const c=prefs.feedPosition
 if(!c||typeof c.event!=='string'||!/^event-[\da-f]{24}$/.test(c.event)||!Number.isFinite(c.readAt)||!Number.isFinite(Date.parse(c.at)))return
 return c
}
function newerCount(cursor){
 const until=Date.parse(db.meta.stamp)
 const events=db.known||Object.fromEntries(news.filter(eligible).map(x=>[x.event,when(x)]))
 return Object.values(events).filter(at=>Date.parse(at)>cursor.readAt&&Date.parse(at)<=until).length
}
function paintCursor(){
 const copy=$('.cursor-copy'),c=feedCursor()
 if(!copy||!c)return
 const item=news.find(x=>hasEvent(x,c.event))
 const title=item?titleOf(leadReport(item)):esc(t(c.zh,c.en))
 const n=newerCount(c)
 copy.innerHTML='<small>'+t('上次读到 ','Last read · ')+esc(stamp(c.at))+'</small><p>'+title+'</p>'+
 '<div>'+button('resume-feed',t('继续阅读','Resume')+icon('arr'),'','rail-link')+
 '<small>'+t('新增 '+n+' 条',n+' new')+'</small></div>'
}
function saveCursor(card){
 const item=last.find(x=>x.event===card.dataset.event)
 if(!item||!eligible(item)||!card.isConnected)return
 const copy=leadReport(item),readAt=Date.now(),c=feedCursor()
 const filters={mode:q.mode||'live',desk:sectionOf(q.desk),q:q.q||'',tag:q.tag||'',bucket:q.bucket||''}
 const page=Math.max(1,Number.parseInt(q.page)||1)
 if(c?.event===item.event&&c.page===page&&readAt-c.readAt<30000&&JSON.stringify(c.filters)===JSON.stringify(filters))return
 prefs.feedPosition={event:item.event,at:when(item),date:beijingDay(when(item)),page,filters,readAt,
  zh:(copy.title_zh||copy.title).slice(0,190),en:(copy.title_en||copy.title).slice(0,240)}
 // Do not overwrite preferences saved by a different tab while this one was open.
 try{localStorage.setItem('pf1',JSON.stringify({...read(),feedPosition:prefs.feedPosition}))}catch{/* Session only. */}
 paintCursor()
}
function resumeFeed(){
 const c=feedCursor()
 if(!c)return
 const p={resume:c.event,page:c.page}
 for(const key of ['mode','desk','q','tag','bucket']){
  const value=c.filters?.[key]
  if(typeof value==='string'&&value)p[key]=value
 }
 if(!['live','priority','timeline','attention'].includes(p.mode))delete p.mode
 navigate(url('trending',p))
}
function resolvePosition(params){
 const key=params.get('resume'),c=feedCursor()
 params.delete('resume')
 if(!c||c.event!==key)return
 let {rows,published}=feedSelection(Object.fromEntries(params))
 let index=rows.findIndex(r=>hasEvent(r,key)),hint=''
 if(index<0&&published.length){
  const exists=published.some(r=>hasEvent(r,key))
  if(!rows.length||exists){
   for(const k of ['mode','desk','q','tag','bucket'])params.delete(k)
   rows=published.sort(newest)
   index=rows.findIndex(r=>hasEvent(r,key))
   hint=t('筛选范围已变化，已在全部快讯中定位。','The story moved outside your filters. Showing it in All.')
  }
  if(index<0){
   const distance=x=>Math.abs(Date.parse(when(x))-Date.parse(c.at))
   index=rows.reduce((best,x,i)=>distance(x)<distance(rows[best])?i:best,0)
   hint=t('原事件已不可用，已定位到相邻时间的快讯。','The original event is unavailable. Showing the closest time.')
  }
 }
 if(index<0)return
 params.set('page',Math.floor(index/20)+1)
 return {event:rows[index].event,hint}
}
let feedSession
function bindFeed(){
 const shell=$('.flash-layout'),rail=$('.feed-context'),stream=$('.newsfeed')
 if(!shell||!rail||!stream)return
 feedSession=new AbortController()
 const {signal}=feedSession
 const listen=(el,type,handler,extra={})=>el.addEventListener(type,handler,{signal,passive:true,...extra})
 paintCursor()
 const fit=()=>{
  const h=Math.ceil(rail.getBoundingClientRect().height)
  const descriptions=[...stream.querySelectorAll('.story-blurb')]
  const folds=descriptions.map(p=>p.scrollHeight>Math.ceil(parseFloat(getComputedStyle(p).lineHeight)*4)+1)
  rail.style.setProperty('--rail-height',h+'px')
  descriptions.forEach((p,i)=>{
   p.classList.toggle('foldable',folds[i])
   if(!folds[i])p.classList.remove('expanded')
   const b=p.nextElementSibling
   if(!b&&folds[i])p.insertAdjacentHTML('afterend','<button type="button" data-act="expand-brief" class="fold-brief" aria-expanded="false">'+t('展开摘要','Show more')+icon('expand')+'</button>')
   else if(!folds[i]&&b?.matches('.fold-brief'))b.remove()
  })
 }
 fit()
 if(!globalThis.ResizeObserver||!globalThis.IntersectionObserver)return
 const resize=new ResizeObserver(fit)
 resize.observe(rail);resize.observe(stream)
 let timeout,armed=false
 const visible=new Set()
 const observe=new IntersectionObserver(entries=>{
  for(const item of entries){
   if(item.intersectionRatio>=.5)visible.add(item.target)
   else visible.delete(item.target)
  }
 },{threshold:[0,.5]})
 for(const card of stream.querySelectorAll('.story'))observe.observe(card)
 function reset(){armed=false;clearTimeout(timeout)}
 function choose(){
  if(!armed||document.hidden||!document.hasFocus()||activeEvent||flight||document.body.classList.contains('open'))return reset()
  const middle=innerHeight*.42
  const distance=card=>{const r=card.getBoundingClientRect();return Math.abs(r.top+r.height/2-middle)}
  const card=[...visible].sort((a,b)=>distance(a)-distance(b))[0]
  if(card)saveCursor(card)
  reset()
 }
 function pause(){clearTimeout(timeout);if(armed)timeout=setTimeout(choose,1800)}
 function intend(){armed=true;pause()}
 listen(window,'wheel',e=>{if(e.isTrusted&&stream.contains(e.target)&&e.deltaY)intend()})
 listen(window,'touchmove',e=>{if(e.isTrusted&&stream.contains(e.target))intend()})
 listen(window,'keydown',e=>{
  if(e.isTrusted&&!e.target.closest('input,textarea,select,dialog')&&['PageDown','PageUp','ArrowDown','ArrowUp',' ','j','k','J','K'].includes(e.key))intend()
 })
 listen(window,'scroll',pause)
 listen(document,'visibilitychange',reset)
 listen(window,'blur',reset)
 listen(window,'pagehide',reset)
 listen(stream,'click',e=>{
  const card=e.target.closest('.story')
  if(!card||!e.isTrusted||document.hidden||!e.target.closest('a,button'))return
  reset();saveCursor(card)
 },{capture:true})
 signal.addEventListener('abort',()=>{reset();observe.disconnect();resize.disconnect()},{once:true})
}
function reportKind(y){
 if(y.attribution?.copy)return 'repeat'
 if(warned(y))return 'notice'
 return y.attribution?.step?'progress':y.source_type||y.attribution?.role||'media'
}
function chronology(x,r,opts){
 const kinds={repeat:t('重复报道','Repeat'),notice:t('更正或撤回','Correction or withdrawal'),progress:t('进展','Development'),...sourceTypes(),unknown:t('其他','Other')}
 const filter=(key,values,label,all)=>'<div class="tabs by-'+(key==='by'?'source':key)+'">'+[...new Set(['',...values])].map(value=>{
  const args={tab:'timeline',by:opts.by||'',kind:opts.kind||'',...(opts.latest?{latest:'1'}:{}),[key]:value}
  return link(eventUrl(x,args),esc(value?label(value):all),value===(opts[key]||'')?'selected':'')
 }).join('')+'</div>'
 const rows=r.filter(y=>(!opts.by||opts.by===source(y))&&(!opts.kind||opts.kind===reportKind(y)))
 return filter('by',r.map(source),s=>s,t('全部来源','All sources'))+
  filter('kind',r.map(reportKind),k=>kinds[k],t('全部类型','All types'))+
  (rows.length?'<ol class="chron">'+rows.map(y=>'<li><time>'+stamp(y.published_at)+'</time><small>'+esc(source(y))+' · '+kinds[reportKind(y)]+'</small><p>'+
    link(path(y),esc(y.title))+' '+link(y.url,t('原文','Original')+icon('up'))+(y.eligible&&briefOf(y)?'<small> · '+esc(briefOf(y))+'</small>':'')+'</p></li>').join('')+'</ol>':
    '<p>'+t('没有匹配的报道。','No matching reports.')+' '+link(eventUrl(x,{tab:'timeline'}),t('清空筛选','Clear filters'))+'</p>')
}
function eventView(x,opts=q,dialog=false){
 if(!x)return '<p>'+link(url('news'),t('返回热点','Back to news'))+'</p>'
 const tab=opts.tab||'summary',r=reportsOf(x),h=+opts.hours||newsWindow()
 const tabs={summary:t('事件概览','Overview'),timeline:t('后续时间线','Timeline'),threads:t('相关讨论','Discussion'),history:t('关注度走势','History')}
 const linked=new Set(r.flatMap(y=>(y.links||[]).filter(l=>l.by!=="mention").map(l=>l.id)))
 const related=[...linked].map(k=>map[k]).filter(Boolean)
 const fallback=t('尚无可核验的关联','No verified links yet')
 const references=new Set(r.flatMap(y=>[...y.attribution?.cited||[],y.attribution?.reference,...(/^https:\/\/(?:github\.com|huggingface\.co)\//.test(y.url)?[y.url]:[])]).filter(u=>u?.startsWith('https://')))
 const labels={coverage:t('机构覆盖','Outlets'),velocity:t('新增来源','New sources'),growth:t('近期报道','Recent coverage'),community:t('社区变化','Community'),freshness:t('时效','Recency'),progress:t('进展','Developments'),authority:t('一手来源','First-hand'),research:t('科研价值','Research'),platforms:t('跨平台','Platforms')}
 const points=x.heat_parts?.[h]?.points
 const score=points?'<details class="score-explainer"><summary>'+t(h+' 小时评分依据',h+'-hour breakdown')+'</summary><p>'+Object.entries(points).map(([k,v])=>esc(labels[k]||k)+' '+esc(v)).join(' · ')+'</p><small>'+
  (x.chains<=1?t('样本仅涉及一家机构。','Single organization sample. '):'')+t('关注度衡量传播量，不代表真实性或学术质量。','Attention measures reach, not accuracy or academic quality.')+'</small></details>':''
 const materials=[...references].map(u=>{
  const domain=new URL(u).hostname
  const type=domain==='github.com'?t('代码与发布','Code & releases'):domain==='huggingface.co'?u.includes('/datasets/')?t('数据集','Dataset'):t('模型与项目','Model or project'):['arxiv.org','doi.org'].includes(domain)?t('相关论文','Paper'):t('原始材料','Reference')
  return '<p>'+link(u,esc(type+' · '+u.slice(8))+' '+icon('up'))+'</p>'
 }).join('')
 const additional=localResources(r)+related.map(y=>'<p>'+link(y.kind==='news'?eventUrl(y):path(y),titleOf(y))+'</p>').join('')
 let html=overviewNote(x)+(additional||materials?'<h2>'+t('相关研究与开源资源','Research & open resources')+'</h2>'+additional+materials:'')+score
 if(tab==='timeline')html=chronology(x,opts.latest?[...r].reverse():r,opts)
 if(tab==='threads')html=x.discussions?.map(s=>'<p>'+link(s,esc(new URL(s).hostname)+' ↗')+'</p>').join('')||'<p>'+fallback+'</p>'
 if(tab==='history')html=windowLinks('events/'+x.event,[1,6,12,24,72,168,720],h,{tab,...(q.via==='live'?{via:'live'}:{})})+[t('30 天口径关注度','30-day score'),t('独立来源','Independent sources'),t('报道','Reports'),t('进展','Updates'),t('讨论','Discussion')].map((v,i)=>'<h3>'+v+'</h3>'+samples(x,h,i+1,true)).join('')+score
 const back=dialog?link(eventUrl(x),t('完整事件详情 ↗','Open full event ↗')):q.via==='live'?link(url('trending'),'← '+nav().trending):link(url('news'),'← '+nav().news)
 const meta=[t('首次报道 ','First report ')+stamp(x.published_at),t('最新报道 ','Latest report ')+stamp(x.latest_report)]
 if(x.advances?.length)meta.push(t('最近进展 ','Last development ')+stamp(x.event_at))
 if(x.discussions?.length)meta.push(t('讨论 ','Discussions ')+x.discussions.length)
 if(x.heat?.[h]!=null)meta.push(t(h+'h 关注度 ',h+'h score ')+x.heat[h])
 if(x.backfill)meta.push(t('历史补录','Backfill'))
 return '<section class="detail eventpage"><div class="event-tools">'+back+feedbackFor(x,'events/'+x.event)+watchButton(x)+save(x)+button('share',icon('link'),x.id,'',t('分享','Share'))+'</div>'+
  '<div class="eyebrow">'+deskLabel(x)+'</div><h1>'+titleOf(x)+'</h1>'+mediaStack(x)+'<p class="dates">'+meta.join(' · ')+' UTC+8</p>'+
  '<div class="tabs event-tabs">'+Object.entries(tabs).map(([k,v])=>link(eventUrl(x,{tab:k}),v,k===tab?'selected':'')).join('')+'</div>'+html+'</section>'
}
let activeEvent
function closeEvent(){
 if(!activeEvent)return
 const {d,focus,y}=activeEvent
 activeEvent=null
 d.close();d.remove()
 focus?.focus({preventScroll:true})
 scrollTo(0,y)
}
async function previewNews(x,analysis=false,fromHistory=false){
 if(!x||activeEvent)return
 cancelVisit()
 const d=document.createElement('dialog')
 const y=scrollY
 activeEvent={d,focus:document.activeElement,y}
 if(!fromHistory)history.pushState({eventReader:x.id,analysis},'',location.href)
 d.className='reader event-reader'
 d.setAttribute('aria-label',t('新闻速读','Event preview'))
 d.innerHTML='<form><button type="button" data-act="dismiss" aria-label="'+t('关闭','Close')+'">× '+t('关闭','Close')+'</button></form><div role="status">'+t('正在载入事件…','Loading event…')+'</div>'
 d.oncancel=e=>{e.preventDefault();history.back()}
 d.addEventListener('click',e=>{
  const a=e.target.closest('a[href]')
  if(!a||a.origin!==location.origin||a.pathname!==url('events/'+x.event)||!a.search||e.button||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return
  if(a.closest('.event-tools'))return
  e.preventDefault()
  const group=a.closest('.by-kind,.by-source,.periods')?.classList[1]||'event-tabs'
  d.querySelector('.eventpage').outerHTML=eventView(x,Object.fromEntries(new URL(a.href).searchParams),true)
  d.querySelector('.'+group+' .selected')?.focus({preventScroll:true})
 })
 document.body.append(d)
 d.showModal()
 let error=''
 try{
  const rows=await readJSON('./chunks/'+x.event+'.json')
  if(activeEvent?.d!==d)return
  if(!Array.isArray(rows)||!rows.some(r=>r.id===x.id))throw Error('unavailable')
  for(const row of rows)map[row.id]=Object.assign(map[row.id]||{},row)
 }catch{
  if(activeEvent?.d!==d)return
  error='<p class="alert">'+t('详细材料暂不可用，请查看原文或完整事件。','Detailed sources unavailable. Try the full event or original.')+'</p>'
 }
 if(!error&&watchKey(x))recordWatch(x)
 d.querySelector('[role=status]').outerHTML=error+eventView(x,{},true)
 if(analysis)d.querySelector('.evnote')?.scrollIntoView({block:'start'})
}
function freshEvents(manifest,rows,windowHours){
 const publishedAt=Date.parse(manifest.stamp)
 const known=new Map(rows.filter(eligible).map(x=>[x.event,Date.parse(when(x))]))
 return Object.entries(manifest.events).filter(([key,value])=>{
  const at=Date.parse(value)
  return at<=publishedAt&&publishedAt-at<=windowHours*36e5&&(!known.has(key)||at>known.get(key))
 }).length
}
// Poll a small manifest only in foreground. Loading the next observation is always explicit.
let nextCheck=0
async function checkFlashes(){
 if(!$('.flash-alert')||document.hidden||activeEvent||Date.now()<nextCheck)return
 nextCheck=Date.now()+180000
 const currentStamp=Date.parse(db.meta.stamp)
 try{
  const manifest=await readJSON('./flashes.json')
  if(!$('.flash-alert')||Date.parse(db.meta.stamp)!==currentStamp||Date.parse(manifest.stamp)<=currentStamp)return
  // The alert counts the whole feed, not just the currently selected topic.
  const n=db.known?Object.entries(manifest.events).filter(([key,at])=>
   Date.parse(at)<=Date.parse(manifest.stamp)&&(!db.known[key]||Date.parse(at)>Date.parse(db.known[key]))).length:
   freshEvents(manifest,news,Infinity)
  $('.flash-alert').innerHTML=n?button('load-flashes',t('↑ 全站有 '+n+' 条新快讯，点击查看','↑ View '+n+' new updates across all topics'),'','primary'):''
 }catch{/* Keep the current issue visible on a transient network failure. */}
}
async function refreshFlashes(btn){
 btn.disabled=true
 try{
  const fresh=await readJSON('./start.json'),reading=await readIndex(fresh)
  if(!$('.flash-alert')||activeEvent)return
  if(Date.parse(fresh.meta.stamp)<=Date.parse(db.meta.stamp))throw Error('stale index')
  const data={...fresh,wireOnly:reading.wireOnly,rows:reading.news,issues:reading.issues,pulse:reading.pulse,directory:reading.directory}
  install(data)
  shell=fresh;revision=shell.revision;indexRequest=Promise.resolve(fresh);pages.clear();activePage=null
  const target=new URL(location.href);target.searchParams.delete('page')
  history.replaceState(history.state,'',target)
  current=address()
  render()
  $('.newsfeed')?.scrollIntoView({block:'start'})
 }catch{toast(t('新数据暂不可用，请稍后重试。','Unable to load the update. Try again later.'))}
 finally{btn.disabled=false}
}
function feedTopExpired(){
 const tiles=[...document.querySelectorAll('.rail-top li')]
 return tiles.length>0&&tiles.map(n=>n.dataset.event).join()!==rankedStories(news).slice(0,5).map(x=>x.event).join()
}
if(typeof setInterval==='function')setInterval(()=>{
 if(db&&!document.hidden&&!activeEvent)syncDates()
 if(doc==='trending'&&!document.hidden&&!activeEvent&&!flight&&!id&&$('.rail-top')&&feedTopExpired()){
  if(activePage?.packet.lite===db)loadRoute(true)
  else $('.rail-top').outerHTML=topPanel()
 }
 if(doc==='news'&&!document.hidden&&!activeEvent&&$('.ranking')&&[...document.querySelectorAll('.ranking .story')].map(n=>n.dataset.event).join()!==rankedStories(news).map(x=>x.event).join())loadRoute(true)
},60000)
if(typeof setInterval==='function'){
 setInterval(checkFlashes,180000)
 document.addEventListener('visibilitychange',checkFlashes)
}
function trending(){
 if(!q.platform&&!q.type&&(!q.mode||['live','priority','timeline','attention'].includes(q.mode)))return feedView()
 const pulse=db.pulse,hours=Number(q.hours)||24,mode=q.mode||'hot'
 const tabs={hot:t('当前热门','Popular'),latest:t('最新发布','Latest'),growth:t('增长最快','Fastest growth'),multi:t('多平台关注','Cross-platform'),new:t('新上榜','New'),rising:t('持续升温','Rising'),release:t('重要发布','Releases')}
 const choose=(key,v,txt,active)=>link(url('trending',{...q,page:1,[key]:v}),esc(txt),active?'selected':'')
 let rows=pulse.events.filter(x=>observed(x,hours)&&(!q.type||x.items[0].kind===q.type)&&(!q.topic||x.tags.includes(q.topic))&&(!q.platform||x.platforms.includes(q.platform))&&(!q.q||match(x)))
 if(mode==='latest')rows.sort((a,b)=>Date.parse(b.updated)-Date.parse(a.updated))
 if(mode==='growth')rows=rows.filter(x=>x.parts.growth>0).sort((a,b)=>b.parts.growth-a.parts.growth)
 if(mode==='multi')rows=rows.filter(x=>x.platforms.length>1||x.news)
 if(mode==='new')rows=rows.filter(x=>Date.parse(pulse.stamp)-Date.parse(x.first)<=hours*3600000).sort((a,b)=>b.first.localeCompare(a.first))
 if(mode==='rising')rows=rows.filter(x=>x.items.some(r=>r.rising))
 if(mode==='release')rows=rows.filter(x=>x.items.some(r=>r.released&&Date.parse(pulse.stamp)-Date.parse(r.released)<=hours*3600000))
 const pages=Math.ceil(rows.length/12),page=Math.max(1,Math.min(pages,parseInt(q.page)||1))
 last=rows.slice((page-1)*12,page*12)
 return head(nav().trending,t('按最近观测筛选 · 定时采集 ','Periodic observations · ')+stamp(pulse.stamp)+' UTC+8 · '+t('平台内归一化，社区消息待核实','Platform-normalized, community claims unverified'))+streamTabs()+
 '<div class="tabs">'+Object.entries(tabs).map(([v,name])=>choose('mode',v,name,v===mode)).join('')+'</div>'+
 '<section><form id="filters"><input name="q" aria-label="Search" value="'+esc(q.q)+'" placeholder="'+t('项目、技术或关键词','Project or topic')+'"><button class="primary">'+icon('search')+t('检索','Search')+'</button>'+
 select('platform',t('所有平台','Platforms'),Object.keys(pulse.units))+select('type',t('资源类型','Type'),['repo','models','datasets','spaces','story'].map(k=>[k,pulseKind(k)]))+select('topic',t('全部方向','Topics'),Object.keys(pulse.topics).map(k=>[k,interestText(k)]))+'<input type="hidden" name="hours" value="'+esc(hours)+'"></form>'+
 '<div class="tabs periods">'+[1,6,12,24,72,168,720].map(n=>choose('hours',n,n>24?n/24+' d':n+' h',n===hours)).join('')+'</div>'+
 '<div class="results"><b>'+rows.length+t(' 个事件',' events')+'</b>'+link(url('trending'),t('清空条件','Reset'))+'</div>'+
 (last.map(pulseCard).join('')||'<p class="empty">'+t('该时间窗口内暂无符合条件的观测。增长榜要求有可比历史。','No matching samples. Growth requires comparable snapshots.')+'</p>')+
 '<div class="pager">'+(page>1?choose('page',page-1,t('上一页','Previous')):'')+(page<pages?choose('page',page+1,t('下一页','Next')):'')+'</div></section>'+
 '<section class="detail"><h2>'+t('采样状态','Sampling status')+'</h2><p>'+Object.entries(pulse.health).map(([k,v])=>esc(k)+' · '+v.status+' '+v.count+' ('+stamp(v.checked)+')').join(' / ')+'</p><p>X · Reddit · '+t('待授权，未采集。增长榜为本站样本，非平台官方排名。','Awaiting authorization. Rankings reflect our sample only.')+'</p></section>'
}
function dailyLinks(){
 const archive=id==='archive'
 return '<div class="tabs discovery">'+link(url('daily'),t('今日精选','Highlights'),archive?'':'selected')+link(url('daily/archive'),t('历史日报','Archive'),archive?'selected':'')+'</div>'
}
// Keep the static tab links and their focus intact while the results change.
let paperNav=document.querySelector('main > [data-paper-nav]')
let paperTabs=new Map(Array.from(paperNav?.children||[],a=>[a.dataset.paperTab,a]))
const explorerModes=['matrix','graph','topics','trends']
function selectPaperTab(){
 const c=db.collections?.[doc]?.venue
 const journal=route==='venues'&&(q.venueKind==='journal'||db.collections?.[doc]?.publication==='journal'||db.directory?.journals?.[q.venue||c])
 const active=route==='venues'?(journal?'journals':'conferences'):doc.startsWith('papers/topics/')||explorerModes.includes(q.mode)?'explore':q.mode
 const selected=paperTabs.get(active)||paperTabs.get('')
 for(const a of paperTabs.values()){
  a.classList.toggle('selected',a===selected)
  if(a===selected)a.setAttribute('aria-current','page')
  else a.removeAttribute('aria-current')
 }
}
function paperURL(params){
 const p={...params},v=p.mode
 let dest='papers'
 if(['latest','preprints','conferences','journals','matrix'].includes(v)){
  dest+='/'+(v==='matrix'?'explore':v)
  delete p.mode
 }
 return url(dest,p)
}
const beijingDay=value=>!value?'':value.includes('T')&&Number.isFinite(Date.parse(value))?new Date(Date.parse(value)+28800000).toISOString().slice(0,10):value.slice(0,10)
const admitted=x=>x.indexedDay||beijingDay(x.first_indexed_at)
const streamDate=()=>isoDate(q.on)&&q.on>= '1900-01-01'&&q.on<=day()?q.on:day()
const changeDay=(row,date,change)=>{
 if(['version','open','reading'].includes(change))return row.activity?.[change]?.includes(date)
 if(admitted(row)!==date)return false
 if(change==='backfill')return !!row.backfill
 if(change==='promotion')return !!row.promoted
 if(change==='new')return !row.backfill&&isoDate(row.date)&&row.date<=date&&row.date>=offsetDay(date,-7)
 return true
}
function streamStatus(date){
 const past=db.issues.find(i=>i.day===date)?.stats?.status
 if(date===day())return paperState()
 return past||(db.meta.tasks?.papers?.last_success_day===date?'success':'unknown')
}
function latestPanel(rows){
 const date=streamDate(),state=streamStatus(date)
 const go=(d,label)=>link(paperURL({...q,on:d,page:1}),label,date===d?'chosen':'')
 const last=db.meta.tasks?.papers?.last_success_day
 const message={waiting:t('今日尚未开始采集','Not started'),running:t('采集中','Collecting'),delayed:t('网站数据更新延迟','Update delayed'),failed:t('数据源异常','Source failure'),partial:t('部分来源未完成','Partial coverage'),unknown:t('没有完整采集凭证','Coverage unknown'),success:t('采集完成','Complete')}
 const options=[['','首次收录','Admissions'],['new','近期发表','Recent'],['backfill','历史补录','Backfills'],['promotion','复核通过','Promoted'],['version','版本更新','Revisions'],['open','新增开源','Resources'],['reading','全文与解读','Reading']]
 return '<section class="stream-day"><div class="days">'+go(offsetDay(date,-1),'‹ '+t('前一天','Prev'))+'<input id="stream-date" aria-label="'+t('收录日期','Admission date')+'" type="date" min="1900-01-01" max="'+day()+'" value="'+date+'">'+(date<day()?go(offsetDay(date,1),t('后一天','Next')+' ›'):'')+
 '<small>'+t('北京时间','UTC+8')+' · '+(message[state]||message.unknown)+'</small>'+(last&&last!==date?go(last,t('上次成功 ','Last success ')+esc(last)):'')+'</div>'+
 '<div class="pills calendar">'+Array.from({length:7},(_,i)=>go(offsetDay(day(),-i),i?offsetDay(day(),-i).slice(5):t('今天','Today'))).join('')+'</div>'+
 '<div class="pills">'+options.map(([k,z,en])=>{
  const n=rows.filter(x=>changeDay(x,date,k)).length
  return link(paperURL({...q,change:k,on:date,page:1}),t(z,en)+' '+(n||(state==='success'&&!k?0:'—')),(q.change||'')===k?'chosen':'')
 }).join('')+'</div><small>'+t('按首次正式收录日统计。补录和复核可重叠，版本与材料更新不重复计入新增。','First admission date. Backfills may overlap promotions. Updates do not count as new papers.')+'</small></section>'
}
function journals(x){
 const d=db.directory
 const code=x.venue_code
 if(!code||x.venue_kind!=='journal'||!d?.journals?.[code])return ''
 const labels=x.quartiles||[]
 return labels.length?' · JCR '+labels.join(' / '):''
}
function outlets(rows){
 const d=db.directory,isP=q.mode==='preprints',isJ=q.mode==='journals',list=isP?Object.fromEntries(d.platforms.map(k=>[k,k])):isJ?d.journals:d.conferences
 const total=new Map()
 rows.filter(x=>(!q.rank||x.quartiles?.includes(q.rank))&&(!q.track||x.track===q.track)).forEach(x=>total.set(isP?x.platform:x.venue_code,1+(total.get(isP?x.platform:x.venue_code)||0)))
 const entries=Object.keys(list).filter(k=>!isJ||!q.rank||list[k][4].some(v=>v[1]===q.rank))
 entries.sort((a,b)=>(total.get(b)||0)-(total.get(a)||0)||a.localeCompare(b))
 const label=k=>({'National Science Review':'NSR','Nature Machine Intelligence':'Nat. Mach. Intell.','IEEE Transactions on Artificial Intelligence':'TAI','npj Digital Medicine':'npj Digit. Med.','Medical Physics':'Med. Phys.','Science Robotics':'Sci. Robot.','ACM ICMR':'ICMR','Eurographics':'EG','SPIE Medical Imaging':'SPIE MI','Nature Communications':'Nat. Commun.','Nature Computational Science':'Nat. Comput. Sci.'}[k]||k)
 const explanation=k=>!isJ?list[k]:[list[k][0],list[k][1],list[k].slice(2,4).filter(Boolean).join(' · '),'JCR '+d.release+' · JIF '+d.year,...list[k][4].map(([name,rank])=>name+' · '+rank)].join('\n')
 const chip=k=>'<a class="'+(k===q.venue?'chosen':'')+'" href="'+esc(paperURL({...q,venue:k,page:1}))+'" title="'+esc(explanation(k))+'">'+esc(label(k))+' <small>'+ (total.get(k)||0)+'</small></a>'
 const bar=(param,values)=>'<div class="pills">'+values.map(([v,z])=>{
  const p={...q,[param]:v,page:1}
  if(!v)delete p[param]
  if(param==='rank')delete p.venue
  return link(paperURL(p),z,(q[param]||'')===v?'chosen':'')
 }).join('')+'</div>'
 const ref=isP?t('按预印原始平台统计，推荐渠道不单独计数。','Original servers only. Discovery channels do not count twice.'):isJ?link(d.source,'JCR '+d.release+' · JIF '+d.year+' ↗')+' · '+t('按相关学科保留并列分区。','Matching categories may differ.'):link(url('venues'),t('历年目录与覆盖情况','Proceedings and coverage'))
 if(entries.includes(q.venue))entries.unshift(...entries.splice(entries.indexOf(q.venue),1))
 const help=t('来源与统计说明','Coverage and counts')
 return '<section class="outlets">'+(isP?'':isJ?bar('rank',[['',t('全部分区','All quartiles')],['Q1','JCR Q1'],['Q2','JCR Q2']]):bar('track',[['',t('全部轨道','All tracks')],['main','Main'],['workshop','Workshop'],['findings','Findings'],['demo','Demo']]))+
 '<div class="strip"><div class="pills" id="outlet-list">'+link(paperURL({...q,venue:'',page:1}),t('全部','All'),q.venue?'':'chosen')+entries.map(chip).join('')+'</div>'+
 '<button type="button" aria-controls="outlet-list" aria-expanded="false" aria-label="'+t('展开或收起来源','Toggle sources')+'" hidden><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 7l6 6 6-6"/></svg></button></div>'+
 '<details><summary title="'+help+'" aria-label="'+help+'">ⓘ</summary><p>'+ref+' '+t('数字仅指本站正式收录。','Counts refer to indexed records here.')+
 (q.venue&&Object.hasOwn(list,q.venue)?'<br>'+esc(explanation(q.venue)).replaceAll('\n',' · '):'')+'</p></details></section>'
}
let stripObserver
function fitOutlets(){
 stripObserver?.disconnect()
 const list=$('#outlet-list')
 if(!list||!list.children?.length)return
 const toggle=list.nextElementSibling
 let expanded=false
 const measure=()=>{
  toggle.hidden=true
  const links=[...list.children],first=links[0]
  const wraps=a=>a.offsetTop>first.offsetTop+first.offsetHeight/2
  toggle.hidden=!links.some(wraps)
  toggle.setAttribute('aria-expanded',String(expanded))
  for(const a of links)a.inert=!expanded&&wraps(a)
  list.style.maxHeight=(expanded?list.scrollHeight:Math.max(...links.filter(a=>!wraps(a)).map(a=>a.offsetHeight)))+'px'
 }
 toggle.onclick=()=>{expanded=!expanded;measure()}
 measure()
 if(typeof ResizeObserver!=='undefined'){
  let width=list.parentElement.clientWidth
  stripObserver=new ResizeObserver(()=>{if(width!==list.parentElement.clientWidth){width=list.parentElement.clientWidth;measure()}})
  stripObserver.observe(list.parentElement)
 }
}
function preprintLink(x){
 const doi=x.linked_preprint||x.verification?.related
 const src=x.arxiv_id?'https://arxiv.org/abs/'+encodeURIComponent(x.arxiv_id):doi?'https://doi.org/'+doi:x.preprint_record?url('papers/'+x.preprint_record):''
 return src?link(src,esc(x.platform||t('预印','Preprint'))+' ↗'):''
}
function lineage(x){
 const rows=[]
 if(['published','accepted'].includes(x.status))rows.push([x.published_at||'',(x.venue_code||x.venue||'')+' · '+status(x.status),x.doi?'https://doi.org/'+x.doi:x.url])
 const versions=Object.entries(x.versions||{})
 if(x.version&&!versions.some(([v])=>v===x.version))versions.push([x.version,x.version_at||''])
 for(const [v,at] of versions){
  const date=v===x.version&&x.version_at||v==='v1'&&x.first_public_at
  rows.push([date||at||'',(x.platform||'')+' '+v+(date?'':t(' · 观测',' · observed')),x.arxiv_id?'https://arxiv.org/abs/'+encodeURIComponent(x.arxiv_id+v):x.url])
 }
 if(!versions.length&&x.status==='preprint')rows.push([x.first_public_at||x.version_at||'',x.platform||status(x.status),x.url])
 for(const [id,name] of [[x.publication_record,t('正式版本','Published version')],[x.extension_of,t('扩展自','Extended from')],[x.version_of,t('关联版本','Related version')]])if(id)rows.push(['',name,url('papers/'+id)])
 const links=preprintLink(x)+(x.linked_published?link('https://doi.org/'+x.linked_published,t('出版方关联','Publication link')):'')
 if(!rows.length&&!links)return ''
 return '<div class="lineage"><b>'+t('论文版本','Publication history')+'</b>'+rows.sort((a,b)=>b[0].localeCompare(a[0])).map(([at,name,href])=>'<p><time>'+esc(at.slice(0,10))+'</time> '+link(href,esc(name))+'</p>').join('')+links+'</div>'
}
function discoveryOrder(rows){
 const score=x=>{
  const v=x.quality||{},age=isoDate(x.date)?Math.max(0,(Date.parse(day())-Date.parse(x.date))/86400000):365
  return (v.P||0)*.28+(v.R||0)*.18+priority(x)*4+(v.Q?.score||0)*.10+(v.depth||0)*2+
    (x.repository?4:0)+(x.domains?.length>1?2:0)+20/(1+age/12)
 }
 const result=rows.map(x=>[x,score(x)]).sort((a,b)=>b[1]-a[1]||a[0].id.localeCompare(b[0].id))
 const chosen=[],topics=new Map()
 while(result.length&&chosen.length<24){
  let best=-Infinity,next=0
  for(let i=0;i<Math.min(60,result.length);i++){
   const [x,n]=result[i],penalty=topics.get(x.directions[0])||0
   if(n-penalty>best){best=n-penalty;next=i}
  }
  const x=result.splice(next,1)[0][0],key=x.directions[0]
  topics.set(key,3+(topics.get(key)||0));chosen.push(x)
 }
 return chosen.concat(result.map(pair=>pair[0]))
}
const deepReading=()=>['full','seven','abstract','readable'].includes(q.qualification)||q.mode==='focus'||q.shelf==='deep'
function paperState(now=Date.now()){
 const row=db.meta.tasks?.papers,date=new Date(now+28800000).toISOString()
 if(row?.finished_at&&new Date(Date.parse(row.finished_at)+28800000).toISOString().slice(0,10)===date.slice(0,10))return row.status
 if(!row||row.status==='unknown')return 'unknown'
 if(row.status==='running'&&now-Date.parse(row.started_at)<3600000)return 'running'
 return date.slice(11,16)<'08:17'?'waiting':'delayed'
}
function updateNote(){
 const state=paperState(),msg={
  waiting:t('今日更新等待中','Waiting for today’s collection'),
  running:t('今日检索中','Collection in progress'),
  delayed:t('今日更新延迟，当前展示最近一期完整日报。','Update delayed. Showing the latest available issue.'),
  failed:t('今日更新异常，当前展示最近一期完整日报。','Update failed. Showing the latest available issue.'),
  partial:t('部分数据源更新完成，当前统计仍在补充。','Partial coverage. Counts may grow.'),
  unknown:t('更新状态待核实','Update status unverified'),
  success:t('今日论文检索完成','Paper retrieval complete')
 }
 return '<p class="guide" data-health="'+esc(state)+'">'+link(url('thanks'),icon('pulse')+' '+msg[state])+'</p>'
}
function taskHealth(){
 const names={papers:t('论文检索','Papers'),news:t('新闻','News'),trending:t('实时快讯','Live Feed'),reading:t('中文解读','Reading'),fulltext:t('全文核验','Full text'),assessment:t('语义评估','Assessment'),daily:t('日报','Daily'),deployment:t('上次已验证的部署','Previously verified deployment')}
 return '<section>'+section(t('独立任务状态','Task health'))+updateNote()+Object.entries(db.meta.tasks||{}).map(([k,v])=>'<p><b>'+esc(names[k])+'</b> · '+esc(k==='papers'?paperState():v.status)+' · '+t('最近记录 ','Observed ')+stamp(v.finished_at)+' · '+t('上次成功 ','Last success ')+stamp(v.last_success_at)+(v.workflow_run_id?' · '+link(repo+'/actions/runs/'+encodeURIComponent(v.workflow_run_id),'Actions'):'')+'</p>').join('')+'</section>'
}
function metric(stats,k){
 const n=stats?.[k]?.length
 return n>0||n===0&&(['reports','events'].includes(k)?stats.news_status:stats.status)==='success'?n:'—'
}
function dailyStats(i){
 if(!i)return ''
 const s=i.stats,labels={indexed:t('新增收录','Newly indexed'),picks:t('今日精选','Daily picks'),resources:t('新增开源','New resources'),fulltext:t('新增全文','Full text'),candidates:t('新增候选','Candidates'),pending:t('待复核','Pending'),backfill:t('历史补录','Backfills'),published:t('当日发表','Published'),changed:t('版本与资源变化','Changes'),abstracts:t('新增摘要解读','Abstracts')}
 let keys=s?.frontier?['frontier','picks','resources','versions','indexed','fulltext','candidates','pending','backfill','published','changed','abstracts']:Object.keys(labels)
 if(i.digest){
  labels.reports=t('科技新闻','Reports');labels.events=t('热点事件','Events')
  keys=['reports','events','frontier','resources',...keys.filter(k=>!['frontier','resources'].includes(k))]
 }
 labels.frontier=t('前沿新作 · 7 日','Frontier · 7 days')
 labels.versions=t('版本更新','Revisions')
 const to=k=>url(['reports','events'].includes(k)?'news':k==='resources'?'code':'papers',{issue:i.day,metric:k})
 const row=k=>link(to(k),labels[k]+' <b>'+metric(s,k)+'</b>', 'metric-'+k)
 return '<section class="issue-stats"><strong class="sr-only">'+esc(i.day)+' · '+t('第 '+String(i.number).padStart(3,'0')+' 期','Issue '+i.number)+'</strong>'+
 (s?'<div class="issue-metrics">'+keys.slice(0,4).map(row).join('')+'</div><details><summary>'+t('检索明细','Collection details')+'</summary><div class="pills">'+keys.slice(4).map(row).join('')+'</div><p>'+t('五个核心来源返回 ','Core results ')+(s.raw|| (s.status==='success'&&s.raw===0?0:'—'))+t(' · 初筛保留 ',' · Retained ')+(s.retained|| (s.status==='success'&&s.retained===0?0:'—'))+t(' · 合并重复 ',' · Merged duplicates ')+(s.duplicates|| (s.complete_audit&&s.status==='success'?0:'—'))+(s.complete_audit?'':t('（仅可追溯批次）',' (audited batches only)'))+' · '+link(url('papers'),t('累计正式收录 ','Indexed ')+s.total.toLocaleString())+' · '+t('完整来源 ','Complete sources ')+Object.values(s.sources).filter(x=>x==='success').length+' / '+Object.keys(s.sources).length+' · '+esc(Object.keys(s.sources).filter(k=>s.sources[k]!=='success').map(k=>db.sources[k]).join(' / '))+'</p></details>':' · '+t('历史期次未记录分项统计','No historical breakdown'))+'</section>'
}
function discovery(picks,hot){
 const days=q.span==='30'?30:7
 const w=db.summary.atlas?.[days]
 if(!w)return ''
 const names=t(['计算机视觉','多模态','世界模型','医学影像','遥感','三维视觉','基础模型','生成模型'],['Vision','Multimodal','World models','Medical','Remote sensing','3D vision','Foundation','Generative'])
 const xy=[[238,130],[417,95],[555,58],[85,57],[78,201],[343,222],[212,38],[511,201]]
 const points='A01 A02 A03 B02 B03 A06 A04 A05'.split(' ').map((k,i)=>{
  const series=w.fields[k]
  const n=series.reduce((a,b)=>a+b,0),r=6+16*Math.sqrt(n/Math.max(w.sample,1))
  const [x,y]=xy[i]
  return {k,n,r,x:x+(n%7-3)*2,y:y+(n%5-2)*2,label:names[i],series,href:url('papers',{[k[0]]:k,basis:'first',start:w.start,end:w.end})}
 })
 const peak=Math.max(1,...Object.values(w.edges))
 let lines=Object.entries(w.edges).map(([pair,n])=>{
  const [u,v]=pair.split('-').map(k=>points.find(p=>p.k===k))
  const d='M'+u.x+' '+u.y+' Q'+(u.x+v.x)/2+' '+((u.y+v.y)/2-23)+' '+v.x+' '+v.y
  return '<path d="'+d+'" opacity="'+(.18+n/peak*.66)+'" stroke-width="'+(.7+3*n/peak)+'"><title>'+u.label+' × '+v.label+' · '+n+'</title></path>'+(n>peak*.36?'<path class="flow" d="'+d+'"/>':'')
 }).join('')
 let nodes=points.map(({k,n,x,y,r,label,href})=>'<a href="'+esc(href)+'" aria-label="'+label+' '+n+'"><title>'+label+' · '+n+'</title><g transform="translate('+x+' '+y+')"><circle r="'+(r+6)+'" opacity=".17"/><circle r="'+r+'"/><text y="'+(y<72?r+21:-r-10)+'">'+label+' '+n+'</text></g></a>').join('')
 const cards=[...picks.slice(0,1),...news.filter(x=>x.date>=w.start&&eligible(x)).slice(0,2),...hot.slice(0,2),...picks.slice(1)].slice(0,5)
 const five=cards.map((x,i)=>'<a href="'+esc(x.event&&!x.items?eventUrl(x):path(x))+'"><b>0'+(i+1)+'</b><span><strong>'+esc(en()?x.title:x.title_zh||x.title)+'</strong><small>'+esc(x.items?x.platforms.join(' · '):source(x))+' · '+esc(x.items?stamp(x.first):x.date)+' · '+(x.items?t('观测','Observed'):x.kind==='paper'?t('论文','Paper'):t('报道','Report'))+'</small></span></a>').join('')
 const follow=prefs.interests.map(k=>link(url('papers',{[k[0]]:k,sort:'latest'}),esc(db.topics[k]||db.axes[k[0]]?.[k]||k))).join('')
 return '<div class="observatory"><div class="atlas"><div class="atlas-head"><h2>'+t('研究共现图','Research map')+'</h2><div>'+[7,30].map(d=>link(url('home',{span:d}),d+t(' 天','d'),days===d?'chosen':'')).join('')+'</div></div><small>'+w.start+' — '+w.end+' · '+w.sample+t(' 篇首次公开 · 连线表示共现，非引用',' first releases · Links show co-occurrence')+'</small>'+
 '<svg class="sky" viewBox="0 0 640 264" role="group" aria-label="'+t('研究方向共现','Research co-occurrence')+'">'+lines+nodes+'</svg><div class="field-values">'+points.map(p=>link(p.href,p.label+' '+p.n)).join('')+'</div>'+
 '<div class="model-line">'+w.models.map(([k,n])=>link(url('papers',{model:k,start:w.start,end:w.end}),esc(k)+' · '+n)).join('')+'</div></div>'+
 '<section class="five"><h2>'+t('今日值得关注','On the radar')+'</h2>'+five+'</section></div>'+
 '<div class="live-fields">'+points.sort((a,b)=>b.n-a.n).slice(0,4).map(p=>link(p.href,p.label+' <b>'+p.n+'</b><svg class="spark" viewBox="0 0 100 26"><polyline points="'+p.series.map((v,i)=>i*100/(days-1)+','+(24-v*21/Math.max(...p.series,1))).join(' ')+'"/></svg>')).join('')+'</div>'+
 (follow?'<div class="pills">'+t('关注方向 · 最新','Following')+follow+'</div>':'')
}
function landingStory(x){
 return '<div class="brief"><small>'+esc(source(x))+' · '+stamp(when(x))+' · '+esc(deskName(deskOf(x)))+'</small>'+link(eventUrl(x),titleOf(x))+'<p>'+esc(briefOf(x))+'</p></div>'
}
async function homeFollowing(){
 const box=$('#following')
 if(!box)return
 try{
  const data=await readJSON(shell.reading)
  if(!box.isConnected)return
  const byId=new Map(data.news.map(y=>[y.id,y]))
  const rows=data.news.filter(x=>x.reports?.[0]===x.id&&watchKey(x)).sort(newest)
  const items=rows.map(x=>{
   const reports=x.reports.map(k=>byId.get(k)).filter(Boolean)
   const n=unreadEvent(x,reports)
   return n?'<p>'+link(eventUrl(x,{tab:'timeline',latest:'1'}),titleOf(x))+' <b class="unseen">'+n+t(' 条新进展',' updates')+'</b></p>':''
  }).filter(Boolean)
  box.innerHTML=section(t('关注事件更新','Following'),url('saved',{mode:'watch'}),'bell')+(items.slice(0,4).join('')||'<p>'+t('暂无未读进展','No unread updates')+'</p>')
 }catch{/* Keep the visible link to the library. */}
}
function home(){
 const stories=news.filter(eligible)
 const ranked=rankedStories(stories).slice(0,3)
 const latest=stories.filter(x=>!ranked.includes(x)).sort(newest).slice(0,4)
 const today=day(),now=new Date(today+'T12:00:00Z'),chosen=new Set(db.issues[0]?.stats?.picks||[])
 const picks=papers.filter(x=>x.level>=3).sort((a,b)=>Number(chosen.has(b.id))-Number(chosen.has(a.id))||priority(b)-priority(a)).slice(0,3)
 const hot=db.pulse.events.filter(x=>x.current&&!x.news).slice(0,5)
 const projects=db.pulse.events.filter(x=>x.rid&&!hot.includes(x)).slice(0,4)
 const stats=[['news',t('科技新闻','News'),db.summary.news,'news'],['trending',t('24h 社区动态','24h activity'),db.summary.trending,'trending?mode=hot'],['papers',t('今日收录','Indexed today'),metric(db.issues.find(i=>i.day===today)?.stats,'indexed'),'papers/latest?on='+today],['code',t('开源线索','Projects'),db.summary.resources,'code']]
 let lead='<div class="hero welcome"><div><div class="date">'+icon('calendar')+now.toLocaleDateString(t('zh-CN','en-GB'),{year:'numeric',month:'long',day:'numeric',weekday:'long',timeZone:'Asia/Shanghai'})+'</div><h1>'+t('总览','Overview')+'</h1></div>'+link(url('papers'),icon('papers')+t('学术论文','Papers'),'to-gallery')+link(url('daily'),icon('daily')+t('今日日报 · 第 '+(db.issues[0]?.number||'—')+' 期','Read latest issue')+icon('arr'),'cta')+'</div>'
 return lead+updateNote()+'<div class="stats">'+stats.map(([k,name,n,r])=>link(url(r.split('?')[0],new URLSearchParams(r.split('?')[1])),'<em>'+icon(k)+'</em><span>'+name+'<strong>'+n.toLocaleString()+'</strong></span>',k)).join('')+'</div>'+
 '<div class="info">'+link(url('thanks'),icon('pulse')+t('论文检索 ','Papers checked ')+stamp(db.meta.tasks?.papers?.finished_at)+' UTC+8 · '+db.meta.gaps+t(' 个待补查窗口',' gaps'))+link(url('papers',{issue:today,metric:'changed'}),t('今日版本与资源变化 ','Changes today ')+metric(db.issues.find(i=>i.day===today)?.stats,'changed'))+link(url('papers',{mode:'focus'}),t('重点推荐','Recommendations'))+'</div>'+
 discovery(picks,hot)+'<div class="cols landing"><div>'+'<section>'+section(t('科研精选','Research picks'),url('daily'),'papers')+picks.map(x=>card(x,true)).join('')+'</section>'+
 '<section>'+section(nav().news,url('news'),'news')+ranked.map(landingStory).join('')+'</section></div>'+
 '<div>'+(Object.keys(prefs.watch).length?'<section id="following">'+section(t('关注事件更新','Following'),url('saved',{mode:'watch'}),'bell')+'</section>':'')+
 '<section>'+section(t('最新快讯','Latest updates'),url('trending'),'trending')+'<small>'+t('最近采集 ','Last collection ')+collectionTime()+'</small>'+
 (latest.map(landingStory).join('')||'<p>'+t('暂无其他快讯','No further updates')+'</p>')+'</section>'+
 '<section>'+section(t('社区与开源动态','Community & releases'),url('trending',{mode:'hot'}),'pulse')+
 (hot.slice(0,3).map((x,i)=>'<div class="brief pulse-row"><b>'+String(i+1).padStart(2,'0')+'</b><div>'+link(path(x),esc(x.title))+'<small>'+esc(x.platforms.join(' · '))+' · '+esc(meter(x.items[0]))+'</small></div></div>').join('')||'<p>'+t('暂无近期观测','No recent samples')+'</p>')+'</section>'+
 '<section>'+section(t('开源项目与模型','Projects & models'),url('code'),'code')+'<div class="pills">'+link(url('trending',{platform:'GitHub',mode:'growth'}),t('GitHub 增长','GitHub growth'))+link(url('trending',{type:'models'}),t('热门模型','Top models'))+'</div>'+projects.map(x=>'<div class="brief">'+link(url('code/'+x.rid),esc(x.title))+'<small>'+esc(pulseKind(x.items[0].kind))+' · '+esc(meter(x.items[0]))+'</small></div>').join('')+'</section>'+
 '<section>'+section(t('重点会刊与趋势','Venues & trends'),url('venues'),'venues')+'<div class="pills">'+link(url('papers',{mode:'trends'}),t('研究趋势','Trends'))+link(url('papers',{mode:'matrix'}),t('研究矩阵','Matrix'))+link(url('papers'),t('全部论文','All papers'))+'</div></section>'+trend()+'</div></div>'
}

// Counts are computed from the screened search index, never from the home sample.
const lens=(r,k)=>!['A','B','C','M','D','Y','V','J','T','W','G'].includes(k)?[]:({
 A:r.directions,B:r.domains,C:r.facets?.['任务'],M:r.models,D:r.datasets,Y:[r.date.slice(0,4)],
 V:r.venue_kind==='conference'&&r.status==='published'?[r.venue_code]:[],
 J:r.venue_kind==='journal'&&r.status==='published'?[r.venue_code]:[],
 T:r.topics,W:Object.keys(r.clues||{}),G:r.facets?.['机制']
}[k]||[]).filter(Boolean)
const axesLabels=()=>({A:t('方向','Field'),B:t('领域','Domain'),C:t('任务','Task'),M:t('模型','Model'),D:t('数据集','Dataset'),Y:t('年份','Year'),V:t('会议','Conference'),J:t('期刊','Journal'),T:t('专题','Topic'),W:t('关键词','Keyword'),G:t('机制','Method')})
const namesFor=(k,v)=>k==='T'?db.topics[v]||v:['A','B'].includes(k)?label(v):v
function counts(rows,k){
 const m=new Map()
 for(const r of rows)for(const x of new Set(lens(r,k)))m.set(x,(m.get(x)||0)+1)
 return [...m].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]))
}
function cross(){
 const types=['AB','AC','AM','BY','MD','VA','JB','TB'], pair=types.includes(q.pair)?q.pair:'AB', [a,b]=pair,h=axesLabels()
 const controls='<div class="pills">'+types.map(k=>link(url('papers',{mode:'matrix',pair:k}),h[k[0]]+' × '+h[k[1]],pair===k?'chosen':'')).join('')+'</div>'
 if(pair==='AB')return controls+matrix()
 const columns=counts(papers,b).slice(0,14),rows=counts(papers,a).slice(0,24)
 const grid=rows.map(([v])=>{
  const match=new Map(counts(papers.filter(r=>lens(r,a).includes(v)),b))
  return '<tr><th>'+esc(namesFor(a,v))+'</th>'+columns.map(([u])=>'<td>'+(match.has(u)?link(url('papers',{pair,left:v,right:u}),match.get(u)):'—')+'</td>').join('')+'</tr>'
 }).join('')
 return controls+'<section><h2>'+h[a]+' × '+h[b]+'</h2><p>'+t('正式收录 · 每格按论文去重，最多显示前 24 行、14 列。','Unique indexed studies per cell. Up to 24 rows and 14 columns.')+'</p><div class="grid-scroll">'+(grid&&columns.length?'<table><thead><tr><th>'+h[a]+'</th>'+columns.map(([v])=>'<th>'+esc(namesFor(b,v))+'</th>').join('')+'</tr></thead><tbody>'+grid+'</tbody></table>':t('共现样本不足','Too few co-occurrences'))+'</div></section>'
}
const axisDate=(r,k)=>k==='indexed'?admitted(r):k==='pub'?(r.status==='published'?(r.published_at||r.issue_at||r.online_at||'').slice(0,10):''):k==='add'?r.added:(r.first_public_at||'').slice(0,10)
const isoDate=s=>/^\d{4}-\d\d-\d\d$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s
const offsetDay=(d,n)=>new Date(Date.parse(d)+n*86400000).toISOString().slice(0,10)
function explore(){
 const basis=['pub','add','indexed'].includes(q.basis)?q.basis:'first',end=isoDate(q.end)&&q.end>='1900-01-01'&&q.end<=db.meta.day?q.end:db.meta.day
 const span=[7,30,90,365].includes(+q.span)?+q.span:30
 const start=isoDate(q.start)&&q.start<=end&&q.start>='1900-01-01'?q.start:offsetDay(end,1-span)
 const period=(Date.parse(end)-Date.parse(start))/86400000+1
 const prev=offsetDay(start,-period),get=(a,b)=>papers.filter(r=>{const d=axisDate(r,basis);return d&&d>=a&&d<=b})
 const rows=get(start,end),before=get(prev,offsetDay(start,-1))
 const change=fields=>url('papers',{mode:'trends',basis,start,end,...fields}),visit=fields=>url('papers',{basis,start,end,...fields})
 const field=['A','C','M','D','T','W'].includes(q.field)?q.field:'A'
 let out='<section class="lab"><h2>'+t('研究趋势','Research trends')+'</h2><div class="pills">'+Object.entries({first:t('首次公开','First public'),pub:t('正式发表','Published'),add:t('首次发现','First seen'),indexed:t('首次正式收录','First indexed')}).map(([k,n])=>link(change({basis:k,field}),n,basis===k?'chosen':'')).join('')+'</div>'
 out+='<div class="pills">'+[7,30,90,365].map(n=>link(url('papers',{mode:'trends',span:n,basis,field}),n+t(' 天',' days'),period===n?'chosen':'')).join('')+link(change({start:'1900-01-01',field}),t('历年','All years'))+'</div>'
 out+='<form class="period" action="'+url('papers')+'"><input type="hidden" name="mode" value="trends"><input type="hidden" name="basis" value="'+basis+'"><input type="hidden" name="field" value="'+field+'"><input aria-label="Start" name="start" type="date" value="'+esc(start)+'"> — <input aria-label="End" name="end" type="date" value="'+esc(end)+'"><button>'+t('应用','Apply')+'</button></form>'
 const ratio=n=>rows.length?Math.round(n*100/rows.length)+'%':'—'
 out+='<div class="indicators">'+[['',t('论文','Papers'),rows.length],['picks',t('重点','Priority'),rows.filter(r=>r.level>=3).length],['pub',t('已发表','Published'),rows.filter(r=>r.status==='published').length],['code',t('代码线索','Code'),ratio(rows.filter(r=>r.repository).length)],['pre',t('预印本','Preprints'),ratio(rows.filter(r=>r.status==='preprint').length)],['study',t('全文评阅','Full text'),ratio(rows.filter(r=>r.evidence==='E2').length)]].map(([stat,k,n])=>link(visit({stat}),'<small>'+k+'</small><b>'+n+'</b>')).join('')+'</div>'
 const annual=period>370,units=annual?4:period>35?7:10
 const dates=new Map()
 for(const row of rows){const s=axisDate(row,basis).slice(0,units);dates.set(s,(dates.get(s)||0)+1)}
 const peak=Math.max(...dates.values(),1)
 out+='<div class="spark">'+[...dates].sort().map(([s,n])=>link(visit({bucket:s}),'<b>'+n+'</b><i style="height:'+Math.ceil(108*n/peak)+'px"></i><small>'+esc(s.length===10?s.slice(5):s)+'</small>')).join('')+'</div><p class="guide">'+t('仅显示有样本的日期，按研究 ID 去重。来源扩展、历史补录与 筛选调整会影响覆盖。收录时间不可用于判断研究爆发。待补查窗口 ','Only observed periods. Source expansion, screening and backfill affect coverage. Indexing dates do not measure research growth. Open gaps ')+db.meta.gaps+'</p></section>'
 const old=new Map(counts(before,field))
 const hot=counts(rows,field).map(([v,n])=>[v,n,old.get(v)||0])
 const enough=rows.length>=10&&before.length>=10&&!['add','indexed'].includes(basis)
 out+='<section class="lab"><h2>'+t('与上一等长窗口比较','Previous equal window')+'</h2><p>'+prev+' — '+offsetDay(start,-1)+' · '+before.length+t(' 篇',' papers')+'</p><div class="pills">'+['A','C','M','D','T','W'].map(k=>link(change({field:k}),axesLabels()[k],k===field?'chosen':'')).join('')+'</div>'
 if(!enough)out+='<p>'+t('覆盖或样本不足，仅显示频次。','Insufficient coverage for growth estimates.')+'</p>'
 return out+hot.slice(0,14).map(([v,n,b])=>link(visit({field,value:v}),'<span>'+esc(namesFor(field,v))+'</span><b>'+b+' → '+n+'</b><small>'+(enough&&n>=5&&b>=5?Math.round(100*(n-b)/b)+'%':'—')+'</small>','frequency')).join('')+'</section>'
}

function constellation(){
 const origin=papers.find(r=>r.id===q.center)||papers.find(r=>r.evidence==='E2'&&(r.models?.length||r.datasets?.length))||papers.find(r=>r.evidence==='E2')||papers[0]
 if(!origin)return head(t('暂无可用记录','No indexed records'))
 const group=['T','M','D','C','A','G','author'].includes(q.edge)?q.edge:''
 const relations=(r)=>{
  const list=[]
  for(const k of (group?[group]:['D','M','C','G','author','T','A'])){
   const field=x=>k==='author'?x.authors||[]:lens(x,k)
   const v=field(r).find(n=>field(origin).includes(n))
   if(v)list.push([k,v])
  }
  return list
 }
 const near=papers.filter(r=>r.id!==origin.id).map(r=>[r,relations(r)]).filter(x=>x[1].length)
 near.sort((a,b)=>b[1].length-a[1].length||b[0].level-a[0].level)
 const nodes=near.slice(0,q.expand?28:20)
 const hop=(row,extra={})=>url('papers',{mode:'graph',center:row.id,edge:group,...extra})
 const edgeName=(k,v)=>(k==='author'?t('作者同名','Name match'):axesLabels()[k])+' · '+namesFor(k,v)
 const controls=['','T','M','D','C','G','A','author'].map(k=>link(hop(origin,{edge:k}),k?(k==='author'?t('作者','Author'):axesLabels()[k]):t('全部关联','All'),k===group?'chosen':'')).join('')
 const tile=(x,y,name,text,href,size=18)=>'<a href="'+esc(href)+'"><title>'+esc(text)+'</title><circle cx="'+x+'" cy="'+y+'" r="'+size+'"/><text x="'+x+'" y="'+(y+5)+'" text-anchor="middle">'+esc(name)+'</text></a>'
 const points=nodes.map(([row,why],i)=>{
  const angle=2*Math.PI*i/nodes.length
  const x=320+Math.round(Math.cos(angle)*265),y=195+Math.round(Math.sin(angle)*154)
  const name=en()?row.title:row.title_zh||row.title
  const caption=name.slice(0,5)+(name.length>5?'…':'')
  return '<line x1="320" y1="195" x2="'+x+'" y2="'+y+'"/>'+tile(x,y,i+1,row.title+' · '+edgeName(...why[0]),hop(row),q.expand?14:16)+(q.expand||Math.abs(Math.cos(angle))>.76?'':'<text class="caption" x="'+x+'" y="'+(y<195?y-23:y+29)+'" text-anchor="middle">'+esc(caption)+'</text>')
 }).join('')
 const facts=[]
 for(const k of ['M','D','C','A','V','J','B','T']){
  const v=lens(origin,k).find(value=>value!=='B00')
  if(v)facts.push([k,edgeName(k,v),url('papers',{field:k,value:v})])
 }
 const resource=origin.repository||origin.cards?.[0]?.url
 if(resource&&db.resources[resource])facts.push(['R',t('项目','Project')+' · '+resource.split('/').at(-1),url('code/'+db.resources[resource])])
 const context=facts.map(([k,name,target])=>link(target,'<b>'+k+'</b> '+esc(name))).join('')
 const orbit=facts.map(([k,name,target],i)=>{
  const theta=2*Math.PI*i/facts.length
  const x=320+Math.round(Math.cos(theta)*134),y=195+Math.round(Math.sin(theta)*78)
  return '<line x1="320" y1="195" x2="'+x+'" y2="'+y+'"/><g class="fact">'+tile(x,y,k,name,target,17)+'</g>'
 }).join('')
 const list=nodes.map(([r,why],i)=>'<article><small>'+(i+1)+'　'+esc(why.slice(0,3).map(p=>edgeName(...p)).join(' / '))+'</small><h3>'+link(path(r),esc(r.title_zh||r.title))+'</h3>'+link(hop(r),t('设为中心','Recenter'),'btn')+(prefs.saved.includes(r.id)?' ★':'')+(prefs.read.includes(r.id)?' ✓':'')+'</article>').join('')
 return '<div class="pills">'+controls+'</div><section class="lab"><small>'+t('数字为相邻论文，字母为中心论文的标签与资源','Numbers open neighboring studies. Letters open topics or resources.')+'</small><h2>'+link(path(origin),esc(origin.title_zh||origin.title))+'</h2><div class="pills">'+context+'</div><p>'+t('连线表示共享标签或同名线索，不代表真实引用、方法继承或作者身份已核验。','Shared labels or names only. No citation, lineage or author identity is inferred.')+'</p><div class="actions">'+link(hop(origin,{expand:q.expand?'':'1'}),q.expand?t('收起','Fewer'):t('展开邻域','More'),'btn')+'<button id="plus">＋</button><button id="minus">−</button><button id="reset-view">'+t('复位','Reset')+'</button></div><svg role="group" aria-label="Local research graph" id="research-map" viewBox="0 0 640 390">'+points+orbit+tile(320,195,'PF',origin.title,path(origin),28)+'</svg></section><section>'+(list||t('没有匹配的邻居','No matching neighbors'))+'</section>'
}
function bindGraph(){
 const el=$('#research-map')
 if(!el)return
 let x=320,y=195,z=1,drag,block=false
 const paint=()=>el.setAttribute('viewBox',[x-320/z,y-195/z,640/z,390/z].join(' '))
 $('#plus').onclick=()=>{z=Math.min(z*1.3,4);paint()}
 $('#minus').onclick=()=>{z=Math.max(z/1.3,.6);paint()}
 $('#reset-view').onclick=()=>{x=320;y=195;z=1;paint()}
 el.onpointerdown=e=>{block=false;drag=[x,y,e.clientX,e.clientY]}
 el.onpointermove=e=>{
  if(!drag||!e.buttons)return
  const dx=e.clientX-drag[2],dy=e.clientY-drag[3]
  if(Math.abs(dx)+Math.abs(dy)<5)return
  block=true;el.setPointerCapture(e.pointerId)
  x=drag[0]-dx*640/el.clientWidth/z;y=drag[1]-dy*640/el.clientWidth/z;paint()
 }
 el.onpointerup=el.onpointercancel=()=>{drag=null}
 el.addEventListener('click',e=>{if(block){e.preventDefault();e.stopPropagation();block=false}},true)
}

function matrix(short=false){
 return '<section>'+section(t('研究矩阵','Research matrix'),short?url('papers',new URLSearchParams('mode=matrix')):'','home')+'<div class="matrix"><span></span>'+['B01','B02','B03'].map(k=>'<small>'+label(k)+'</small>').join('')+Object.keys(db.axes.A).slice(0,short?3:10).map(A=>'<span>'+label(A)+'</span>'+['B01','B02','B03'].map(B=>link(url('papers',{A,B}),db.summary.matrix[A+B]||0)).join('')).join('')+'</div><p>'+t('按研究 ID 去重，含主次方向，多标签不能直接相加。','Distinct studies including secondary tags. Counts overlap.')+'</p></section>'
}
function insights(){
 const n=[7,30,90].includes(+q.days)?+q.days:7
 const floor=new Date(Date.parse(day())-(n-1)*86400000).toISOString().slice(0,10)
 const rows=papers.filter(x=>x.added>=floor&&x.added<=day())
 function top(key,items,caption){
  const counts=new Map()
  for(const x of rows)for(const value of new Set(items(x)||[]))counts.set(value,(counts.get(value)||0)+1)
  const rank=[...counts].sort((a,b)=>b[1]-a[1]).slice(0,6)
  return '<section>'+section(caption)+(rank.length?rank.map(([k,c])=>link(url('papers',{[key]:k,since:floor}),'<span>'+esc(label(k))+'</span><i style="width:'+Math.max(1,c/rows.length*100)+'%"></i><b>'+c+'</b>','rank')).join(''):'<p>'+t('暂无可核记录','Insufficient evidence')+'</p>')+'</section>'
 }
 const seen=new Set(rows.map(x=>x.added))
 return '<p class="range">'+esc(floor)+' — '+day()+' · '+rows.length+t(' 篇收录，含历史补录。',' records including backfills. ')+
 (seen.size<n?t('有新增的日期不足整个窗口，暂不判断增长。','Partial history. Growth estimates withheld.'):'')+'</p><div class="insights">'+
 top('keyword',x=>Object.keys(x.clues||{}),t('题名关键词','Title keywords'))+top('A',x=>x.directions,t('研究方向','Directions'))+top('B',x=>x.domains,t('应用分布','Domains'))+
 top('model',x=>x.models,t('模型提及','Model mentions'))+top('dataset',x=>x.datasets,t('数据集提及','Dataset mentions'))+
 top('institution',x=>x.institutions,t('机构署名','Institutions'))+top('T',x=>x.topics,t('研究专题','Topics'))+'</div>'
}
function seriesMatch(x,key){
 if(key==='resource')return !!(x.repository||x.cards?.length)
 if(key==='fresh')return !!x.date&&x.date===x.added
 if(key==='archive')return Date.parse(x.added)-Date.parse(x.date)>7*86400000
 return x.domains?.includes(key)
}
function trend(){
 const n=[7,30,90].includes(+q.days)?+q.days:7
 const group=['B02','B03','resource','fresh','archive'].includes(q.series)?q.series:''
 let series=papers
 if(group)series=papers.filter(x=>seriesMatch(x,group))
 let counts=Array.from({length:n},(_,i)=>{let d=new Date(Date.parse(day())-(n-1-i)*86400000).toISOString().slice(0,10);let sample=group?series.filter(x=>x.added===d).length:db.summary.added[d];return [d,sample||null]})
 return '<section>'+section(t('首次发现趋势','Discovery dates'))+'<div class="pills">'+[7,30,90].map(k=>link(url('papers',{mode:'matrix',days:k}),k+t(' 天',' days'),k===n?'chosen':'')).join('')+'</div>'+(route==='papers'?'<div class="pills">'+[['',t('全部','All')],['B02',label('B02')],['B03',label('B03')],['fresh',t('同日公开','Same day')],['archive',t('补录','Backfills')],['resource',t('有资源','With resources')]].map(([key,name])=>link(url('papers',{mode:'matrix',days:n,series:key}),name,group===key?'chosen':'')).join('')+'</div>':'')+'<div class="bars">'+counts.map(([d,c])=>'<a href="'+esc(url('papers',{added:d,...(group?{series:group}:{})}))+'" title="'+d+' · '+(c??'—')+'" style="height:'+Math.max(3,c/Math.max(1,...counts.map(x=>x[1]))*96)+'px">'+(n===7?c??'—':'')+'</a>').join('')+'</div><p>'+counts[0][0]+' — '+day()+'<br>'+t('按当前正式库的首次发现日统计，含补录。无记录日留空。','Includes backfills. Missing days are unobserved.')+'</p></section>'
}
// Keep the default static page usable without scripts. A cached copy or a
// translated view can wait until More filters opens to create thousands of options.
function packChoices(values){
 return JSON.stringify(values.map(([id,label])=>id===label?id:[id,label]))
}
function compactFilters(main){
 const list=main.querySelector('#filters details select[name="institution"]')
 if(list&&list.options.length>129){
  const small=list.cloneNode(false)
  small.dataset.choices=packChoices(Array.from(list.options,o=>[o.value,o.textContent]).slice(1))
  small.append(list.options[0].cloneNode(true))
  if(list.selectedIndex>0)small.append(list.options[list.selectedIndex].cloneNode(true))
  list.replaceWith(small)
 }
 return main
}
function restoreChoices(details){
 const list=details.querySelector('select[data-choices]')
 if(!details.open||!list)return
 const selected=list.value,options=document.createDocumentFragment()
 for(const entry of JSON.parse(list.dataset.choices)){
  const [id,label]=Array.isArray(entry)?entry:[entry,entry]
  options.append(new Option(label,id,selected===id,selected===id))
 }
 list.replaceChildren(list.options[0],options)
 delete list.dataset.choices
}
function select(k,name,values){
 let extra=''
 if(k==='institution'&&values.length>128&&(typeof building==='undefined'||!building||en())){
  extra=' data-choices="'+esc(packChoices(values))+'"'
  values=values.filter(([id])=>id===q[k])
 }
 return '<select name="'+k+'" aria-label="'+esc(name)+'"'+extra+'><option value="">'+esc(name)+'</option>'+values.map(v=>{let [a,b]=Array.isArray(v)?v:[v,v];return '<option value="'+esc(a)+'" '+(q[k]===a?'selected':'')+'>'+esc(b)+'</option>'}).join('')+'</select>'
}
function resourceGroup(x){
 if(['models','datasets'].includes(x.hub?.kind))return x.hub.kind
 if(x.paper)return 'paper'
 return x.hub?.kind==='spaces'||/\b(toolkit|tool|tools|cli|plugin|sdk)\b/i.test(x.title+' '+x.brief)?'tools':'project'
}
const opts=arr=>[...new Set(arr.filter(Boolean))].sort()
function filters(rows){
 const f=(k,l,list)=>select(k,term(l),opts(list).map(x=>[x,term(x)]))
 let common=select('A',t('研究方向','Direction'),Object.keys(db.axes.A).map(k=>[k,label(k)]))+select('B',t('应用领域','Domain'),Object.keys(db.axes.B).map(k=>[k,label(k)]))
 let more=select('src',t('来源','Source'),Object.entries(db.sources))+f('year',t('年份','Year'),rows.map(x=>x.date.slice(0,4)))+select('state',t('阅读状态','Reading'),[['yes',t('已读','Read')],['no',t('未读','Unread')],['saved',t('收藏','Saved')]])
 if(route==='saved')common+=select('kind',t('收藏类型','Type'),Object.entries({paper:t('论文','Papers'),news:t('新闻','News'),trending:t('实时快讯','Live Feed'),shelf:t('会刊与方向','Topics & venues'),resource:t('资源','Resources'),daily:t('日报','Daily')}))
 if(route==='code')common+=select('resource',t('资源类型','Type'),[['spaces','Spaces'],['code','GitHub'],['models',t('模型卡','Models')],['datasets',t('数据集卡','Datasets')]])+f('license',t('许可','License'),rows.map(x=>x.hub?.license||x.repo_info?.license||'—'))
 if(route==='venues')common+=select('venueKind',t('会刊类别','Venue type'),[['journal',t('期刊','Journals')],['conf',t('会议','Conferences')]])+f('track',t('会议轨道','Tracks'),rows.map(x=>x.track))
 if(route==='news') common+=select('hours',t('全部时间','Any time'),[['24','24 h'],['72','72 h'],['168','7 d'],['720','30 d']])+select('category',t('类别','Type'),opts(rows.map(deskOf)).map(k=>[k,deskName(k)]))
 if(['papers','venues','search'].includes(route)){
 common+=select('status',t('发表状态','Status'),['published','accepted','preprint','unknown'].map(k=>[k,status(k)]))
 more+=select('format',t('出版类型','Format'),[['conference',t('会议','Conference')],['journal',t('期刊','Journal')],['preprint',t('预印本','Preprint')]])+
 select('rank',t('学科分区','JIF quartile'),[['Q1','JCR Q1'],['Q2','JCR Q2']])+f('institution',t('机构','Institution'),rows.flatMap(x=>x.institutions||[]))+
 select('window',t('首次公开窗口','First public'),[['1',t('今日','Today')],['7','7 d'],['30','30 d'],['90','90 d']])
 if(route!=='venues')more+=f('track',t('会议轨道','Track'),rows.map(x=>x.track))+f('presentation',t('展示形式','Presentation'),rows.map(x=>x.presentation))
 more+=select('history',t('版本关系','Publication history'),[['preprint',t('有预印版本','Has preprint')],['published',status('published')],['accepted',status('accepted')],['revision',t('有修订版本','Revised')],['extension',t('有扩展研究','Extended')]])
 more+=select('depth',t('阅读深度','Reading depth'),[0,1,2,3,4].map(depth=>[String(depth),depthName({quality:{depth}})]))
 more+=select('level',t('阅读推荐','Priority'),levels().map((n,i)=>[String(i),n]).slice(2))+select('analysis',t('解读范围','Analysis'),[['completed',t('摘要解读','Abstract analysis')],['title_only',t('题名导读','Title brief')],['edited',t('校订译读','Edited translation')],['needs_review',t('待复核','Review required')],['pending',t('等待处理','Pending')]])
 more+=f('venue',q.mode==='preprints'?t('平台','Platform'):t('会刊','Venue'),rows.map(x=>q.mode==='preprints'?x.platform:x.venue_code||x.venue))+select('T',t('专题','Topic'),Object.entries(db.topics))+f('model',t('模型','Model'),rows.flatMap(x=>x.models||[]))+f('dataset',t('数据集','Dataset'),rows.flatMap(x=>x.datasets||[]))+select('evidence',t('证据','Evidence'),['E0','E1','E2'])+select('open',t('资源','Resources'),[['yes','GitHub'],['models',t('模型卡','Models')],['datasets',t('数据集卡','Datasets')]])+select('qualification',t('证据与出处','Evidence and venue'),[['abstract',t('摘要解读及以上','Abstract or deeper')],['readable',t('全文可读','Readable text')],['conference',t('重点会议','Conference')],['journal',t('重点期刊','Journal')],['full',t('全文证据','Full text')],['rated',t('五维已评价','Legacy rating')],['seven',t('七维已评价','Seven dimensions')]])
 for(const k of ['任务','模态','架构','学习','机制','类型','对象'])more+=f(k,k,rows.flatMap(x=>x.facets?.[k]||[]))
 for(const [key,value] of Object.entries({date:t('公开日期','Public date'),published_at:t('发表日','Publication'),added:t('发现日','Discovered'),fromDate:t('公开自','Public from'),toDate:t('公开至','Public until'),changed:t('更新日','Updated')}))more+='<label>'+value+'<input type="date" name="'+key+'" value="'+esc(q[key])+'"></label>'
 }
 return '<form id="filters"><input name="q" value="'+esc(q.q)+'" placeholder="'+t('关键词、作者、机构、-排除词','Search within results, -exclude')+'" aria-label="Search"><button class="primary">'+icon('search')+t('检索','Search')+'</button>'+common+select('sort',route==='papers'&&!q.mode?t('综合发现','Discover'):t('最新优先','Newest'),[['newest',t('最新发表','Publication date')],...(route==='papers'?[['quality',t('学术评价','Academic grade')],['relevant',t('研究相关度','Relevance')],['popularity',t('社区关注 · 有可比观测','Community activity')],['open',t('开源优先','Code first')]]:[]),['priority',t('优先阅读','Reading priority')],['old',t('最早','Oldest')],['added',t('收录时间','Indexed')],['title',t('标题','Title')]])+
 '<details><summary>'+icon('filter')+t('更多筛选','More filters')+'</summary><div>'+more+'</div></details></form>'
}
function publication(x){
 const v=q.edition==='version'?x.version_at:x.status==='published'?x.published_at||x.online_at||x.issue_at:x.first_public_at||x.date
 return v&&isoDate(v.slice(0,10))?v:''
}

function match(x){
 if(q.mode==='latest'&&!changeDay(x,streamDate(),q.change))return false
 if(q.history&&!({preprint:x.platform||x.linked_preprint||x.verification?.related,published:x.status==='published',accepted:x.status==='accepted',revision:x.has_revision||Number(x.version?.slice(1))>1,extension:x.extension_of||x.extended_by})[q.history])return false
 if(q.rank&&!x.quartiles?.includes(q.rank))return false
 if(q.format&&q.format!==(x.venue_kind||(x.status==='preprint'?'preprint':'unknown')))return false
 if(q.presentation&&q.presentation!==x.presentation)return false
 if(q.fromDate&&(!isoDate(x.date)||x.date<q.fromDate)||q.toDate&&(!isoDate(x.date)||x.date>q.toDate))return false
 if(q.window&&(!isoDate(x.date)||x.date>day()||x.date<offsetDay(day(),1-Number(q.window))))return false
 if(q.group&&q.group!==resourceGroup(x))return false
 if(q.recent){
  const n=Number(q.recent),d=q.mode==='latest'?publication(x).slice(0,10):x.date
  if(!/^\d{4}-\d{2}-\d{2}$/.test(d)||d>day()||![1,3,7,30,90].includes(n))return false
  if(n===1){
   const precise=q.mode==='latest'?publication(x):x.first_public_at||x.published_at
   if(!precise?.includes('T')||!(Date.now()-Date.parse(precise)>=0&&Date.now()-Date.parse(precise)<=86400000))return false
  }else if(Date.parse(day())-Date.parse(d)>=n*86400000)return false
 }
 if(q.pair&&q.left&&q.right&&(!lens(x,q.pair[0]).includes(q.left)||!lens(x,q.pair[1]).includes(q.right)))return false
 if(q.field&&q.value&&!lens(x,q.field).includes(q.value))return false
 if(q.start&&q.end){
  const d=axisDate(x,q.basis)
  if(!d||d<q.start||d>q.end||q.bucket&&!d.startsWith(q.bucket))return false
  if(q.stat&&!({picks:x.level>=3,pub:x.status==='published',code:!!x.repository,pre:x.status==='preprint',study:x.evidence==='E2'})[q.stat])return false
 }
 if(q.q){
 const hay=[x.title,x.title_zh,x.title_en,x.brief_en,x.desk,...x.sections||[],...x.fine_tags||[],x.nature,x.brief,x.reason,...(x.authors||[]),...(x.institutions||[]),x.doi,x.pmid,x.arxiv_id,x.venue,x.venue_code,x.paper?.title,x.category,source(x),...Object.keys(x.clues||{}),...Object.values(x.clues||{}),...(x.models||[]),...(x.datasets||[]),...x.topics.map(k=>db.topics[k]),...[...x.directions,...x.domains].flatMap(k=>[axes[k],db.axes[k[0]][k]]),...Object.values(x.facets||{}).flat()].join(' ').toLowerCase()
 if(q.q&&!q.q.toLowerCase().split(/\s+/).every(s=>s.startsWith('-')?!hay.includes(s.slice(1)):hay.includes(s)))return false
 }
 if(q.qualification&&(q.qualification==='abstract'?(x.quality?.depth||0)<2:q.qualification==='readable'?!x.quality?.readable:q.qualification==='full'?!['E2','E3','E4'].includes(x.evidence):q.qualification==='seven'?x.quality?.Q?.score==null:q.qualification==='rated'?!x.grade||x.grade==='U':x.venue_kind!==q.qualification))return false
 if(q.level!=null&&String(x.level)!==q.level)return false
 if(q.analysis&&(q.analysis==='pending'?!!x.brief||x.status==='notice'||x.ai_state==='edited':q.analysis!==x.ai_state))return false
 if(q.track&&q.track!==x.track||q.venueKind&&q.venueKind!==(x.track?'conf':'journal'))return false
 if(q.resource&&q.resource!==(x.hub?.kind||'code')||q.license&&q.license!==(x.hub?.license||x.repo_info?.license||'—'))return false
 const fields={keyword:Object.keys(x.clues||{}),A:x.directions,B:x.domains,T:x.topics,model:x.models,dataset:x.datasets,src:x.sources,...x.facets}
 for(const [k,v] of Object.entries(q)){
  if((Object.hasOwn(fields,k)||['任务','模态','架构','学习','机制','类型','对象'].includes(k))&&!fields[k]?.includes(v))return false
  if(k==='category'&&deskOf(x)!==v&&x.category!==v&&x.desk!==v&&!x.sections?.includes(v))return false
  if(['status','added','date','changed','evidence','kind'].includes(k)&&x[k]!==v)return false
 }
 if(q.collection&&!x.groups?.includes(q.collection))return false
 if(q.depth&&String(x.quality?.depth)!==q.depth)return false
 if(q.shelf==='deep'&&!(x.evidence==='E2'&&x.quality?.Q?.score!=null))return false
 if(q.shelf&&q.shelf!=='deep'&&!x.quality?.shelves?.includes(q.shelf))return false
 if(q.series&&!seriesMatch(x,q.series))return false
 if(q.since&&x.added<q.since||q.institution&&!x.institutions?.includes(q.institution))return false
 if(q.published_at&&x.published_at?.slice(0,10)!==q.published_at||q.venue&&q.venue!==(q.mode==='preprints'?x.platform:x.venue_code||x.venue)||(q.open==='yes'&&!x.repository||['models','datasets'].includes(q.open)&&!x.cards?.some(c=>c.kind===q.open))||q.year&&!(route==='venues'?(x.venue_year||x.date):x.date).startsWith(q.year))return false
 if(q.state==='yes'&&!prefs.read.includes(x.id)||q.state==='no'&&prefs.read.includes(x.id)||q.state==='saved'&&!prefs.saved.includes(x.id))return false
 if(q.hours&&(Date.parse(db.meta.stamp)-Date.parse(x.event_at||x.published_at)>+q.hours*3600000))return false
 switch(q.mode){
 case 'focus':return x.focus
 case 'today':return db.issues.find(i=>i.day===day())?.stats?.indexed.includes(x.id)
 case 'changes':return x.changed===day()
 case 'archive':return route==='news'||!!x.date&&Date.parse(x.first_indexed_at?new Date(Date.parse(x.first_indexed_at)+28800000).toISOString().slice(0,10):x.added)-(x.date.length===4?Date.parse(x.date+'-12-31'):x.date.length===7?Date.UTC(+x.date.slice(0,4),+x.date.slice(5),0):Date.parse(x.date))>7*86400000
 case 'published':return x.status==='published'
 case 'progress':return Boolean(x.progress||x.changed||['correction','withdrawal'].includes(x.action))
 }
 return true
}
let results=[],preview,anchorBefore,requestNo=0
function tile(x){
 const title=en()?x.title:x.title_zh||x.title
 const subtitle=!en()&&x.title_zh?x.title:en()?x.title_zh:''
 return '<article class="tile" data-paper="'+esc(x.id)+'">'+save(x)+'<small>'+esc((x.publication==='preprint'?[x.platform,x.version].filter(Boolean).join(' · '):[x.venue_code||source(x),x.venue_kind==='conference'&&x.venue_year].filter(Boolean).join(' '))+journals(x)+(x.track&&x.track!=='unknown'?' · '+x.track:'')+(x.presentation?' · '+x.presentation:''))+' · '+esc(x.date)+(q.mode==='latest'?(x.backfill?' · '+t('补录','Backfill'):'')+(x.promoted?' · '+t('复核','Promoted'):''):'')+'</small><h3 lang="'+(!en()&&x.title_zh?'zh':'en')+'"><a class="read-paper" href="'+path(x)+'" title="'+esc(title)+'">'+esc(title)+'</a></h3>'+
 (subtitle?'<p class="subtitle" lang="'+(en()?'zh':'en')+'" title="'+esc(subtitle)+'">'+esc(subtitle)+'</p>':'')+
 '<small class="byline">'+esc(x.authors.slice(0,3).join(', '))+(x.authors.length>3?' et al.':'')+'</small>'+
 (!en()&&(x.brief||x.reason)?'<p class="abstract">'+esc(x.brief||x.reason)+'</p>':'')+
 '<div class="tilemeta">'+(x.level>=3?'<b>'+t('重点','Pick')+'</b> ':'')+[...x.domains,...x.directions].slice(0,3).map(k=>esc(label(k))).join(' · ')+'</div>'+
 '<div class="tilefoot"><small>'+esc(depthName(x))+(x.pdf?' · PDF':'')+(x.repository?' · GitHub':'')+'</small>'+(x.publication!=='preprint'?preprintLink(x):'')+link(x.url,t('原文','Source')+icon('up'))+'</div></article>'
}
function dismiss(){
 requestNo++
 if(!preview)return
 preview.querySelector("iframe")?.remove();preview.close();preview.remove();preview=null
 anchorBefore?.focus({preventScroll:true})
}
// A paper's immutable detail shard extends one exact search row. Sparse first
// views can fetch both hashes concurrently, without walking the whole index.
async function completePaper(x,active){
 const path=x.part
 const [details,index]=await Promise.all([readJSON(path),x.summaryPage?readJSON(x.summaryPage):null])
 if(!active())return false
 const row=details.find(r=>r.id===x.id)
 const base=index?index.find(r=>r.id===x.id):x
 if(!row||!base||base.part!==path||!row.title)throw Error('paper version')
 Object.assign(x,base,row,{title:cleanTitle(row.title),readerReady:true})
 delete x.summaryPage
 // Keep the shard reference for other views using the same cached index.
 return true
}

async function openPaper(x,how='push'){
 if(!x)return
 cancelVisit()
 const seq=++requestNo
 if(how==='push'){
  anchorBefore=document.activeElement
  for(const a of document.querySelectorAll('main a[href]'))if(typeof a.href==='string'&&!a.getAttribute('href').startsWith('#'))a.href=a.href
  // Keep relative assets bound to this document across history entries.
  for(const tag of document.querySelectorAll('head link[href]'))tag.href=tag.href
 }
 const p=results.indexOf(x)
 if(how!=='pop'){
  const state={reading:x.id,from:current}
  if(how==='push'){remember();history.pushState(state,'',path(x))}
  else history.replaceState(state,'',path(x))
 }
 if(!preview){
  preview=document.createElement('dialog')
  preview.className='reader paper-reader'
  preview.setAttribute('aria-label',t('论文阅读','Paper reader'))
  document.body.append(preview)
  preview.oncancel=e=>{e.preventDefault();history.back()}
  preview.addEventListener('click',e=>{
   if(e.target!==preview)return
   const r=preview.getBoundingClientRect()
   if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)history.back()
  })
  preview.showModal()
 }
 const close=button('dismiss','×','','close-reader',t('关闭','Close'))
 preview.innerHTML='<div class="bar">'+close+titleOf(x)+'</div>'
 try{
  if(['home','daily'].includes(route)&&!x.part&&!x.readerReady){
   for(const page of shell.search){
    const rows=await readJSON(page)
    if(seq!==requestNo)return
    for(const row of rows)if(Object.hasOwn(map,row.id)&&!map[row.id].readerReady)Object.assign(map[row.id],row)
    if(x.part)break
   }
  }
  if(x.part&&!x.readerReady&&!await completePaper(x,()=>seq===requestNo))return
  if(seq!==requestNo)return
  const layout=document.createElement('div')
  layout.innerHTML=detail(x)
  layout.querySelector('[data-act=back]')?.remove()
  for(let b of layout.querySelectorAll('.detail>.star,.detail>.actions>[data-act=read],.detail>.actions>[data-act=copy],.detail>.actions>[data-act=share],.toc a:last-child'))if(!b.href||b.href.includes('/papers/paper-'))b.remove()
  const tabs=button('guide',t('导读','Guide'))+button('intensive',t('精读','Deep read'),x.id)+button('pdf','PDF',x.id)
  layout.querySelector('.review')?.remove()
  layout.querySelector('[data-key=reading]')?.setAttribute('data-act','intensive')
  preview.innerHTML='<div class="bar">'+tabs+'<span></span>'+link(x.url,t('原文','Source')+' ↗')+(x.repository?link(x.repository,'GitHub ↗'):'')+save(x)+button('share',icon('link'),x.id,'',t('分享','Share'))+close+'</div>'+
   '<div class="guidebox"><a class="permalink" href="'+path(x)+'" target="_blank" rel="noopener">'+t('独立页面','Permalink')+' ↗</a>'+layout.innerHTML+'</div><div class="deepbox" hidden></div><div class="pdfbox" hidden></div>'+
   '<div class="bar foot">'+(p>0?button('move','← '+t('上一篇','Prev'),results[p-1].id):'')+'<small>'+(p+1)+' / '+results.length+'</small><span></span>'+button('read',prefs.read.includes(x.id)?t('已读','Read'):t('标为已读','Mark read'),x.id)+button('queue',prefs.queue.includes(x.id)?t('移出待读','Unqueue'):t('待读','Later'),x.id)+button('copy',t('复制引用','Copy'),x.id)+(p+1<results.length?button('move',t('下一篇','Next')+' →',results[p+1].id):'')+'</div>'
  prefs.recent=[x.id,...prefs.recent.filter(k=>k!==x.id)].slice(0,150);persist()
  preview.querySelector('[data-act=guide]').classList.add('chosen')
  preview.querySelector('.close-reader').focus({preventScroll:true})
 }catch{
  if(seq===requestNo)preview.innerHTML=close+link(path(x),t('数据不可用，打开独立页面','Open article instead'))
 }
}
function intensive(x){
 const full=['E2','E3','E4'].includes(x.evidence)&&x.quality?.depth>=3
 const evidence=full?reviews(x):''
 const note=evidence?t('依据全文文字和证据锚点。模型判断与作者结论分开，未披露的细节不作推断。','Full-text evidence and model judgments. Missing details are not inferred.'):
   x.quality?.readable?t('已核验全文可读，结构化精读尚未完成。','Readable text is verified. Review pending.'):t('暂无经核验的全文精读。请查看原文或已有导读。','No verified full-text review. See the source or guide.')
 return '<h2>'+esc(en()?x.title:x.title_zh||x.title)+'</h2><p class="guide">'+note+'</p>'+link(x.pdf||x.url,t('核对原文','Check source')+' ↗')+
 (evidence?evidence+assessment(x)+transfer(x):'')
}
function pdfPane(x,on,deep=false){
 const holder=preview.querySelector('.pdfbox')
 const box=preview.querySelector('.deepbox')
 if(deep&&!box.innerHTML)box.innerHTML=intensive(x)
 box.hidden=!deep
 preview.querySelector('[data-act=intensive]').classList.toggle('chosen',deep)
 preview.querySelector('.guidebox').hidden=on||deep
 holder.hidden=!on
 preview.querySelector('[data-act=guide]').classList.toggle('chosen',!on&&!deep)
 preview.querySelector('[data-act=pdf]').classList.toggle('chosen',on)
 if(!on){holder.replaceChildren();return}
 const safe=/^https:\/\/arxiv\.org\/pdf\/(?:\d{4}\.\d{4,5}|[a-z-]+\/\d{7})(?:v\d+)?(?:\.pdf)?$/.test(x.pdf)
 holder.innerHTML='<p>'+link(safe?x.pdf:x.url,t('打开官方原文','Open at source')+' ↗')+' · '+(safe?t('预览受限或超时时请打开原文。','Use the official link if the preview is blocked.'):t('没有可安全内嵌的 PDF。','No embeddable PDF.'))+'</p>'
 if(!safe||!navigator.pdfViewerEnabled||innerWidth<600){
  if(safe)holder.querySelector('p').append(t(' 此设备请使用上方链接。',' Use the link above on this device.'))
  return
 }
 const frame=document.createElement('iframe')
 frame.title='arXiv PDF'
 frame.referrerPolicy='no-referrer'
 frame.src=x.pdf
 holder.append(frame)
}
function readerKeys(e){
 if(!preview||e.target.matches('input,textarea,select,[contenteditable]'))return
 const n=results.findIndex(x=>x.id===history.state?.reading)
 if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
  e.preventDefault()
  openPaper(results[n+(e.key==='ArrowLeft'?-1:1)],'replace')
 }
}

function list(){
 const explorations={matrix:t('研究矩阵','Matrix'),trends:t('研究趋势','Trends'),graph:t('论文关联','Connections'),topics:t('专题追踪','Topics')}
 const deepView=route==='papers'&&deepReading()
 const byOutlet=route==='papers'&&['preprints','conferences','journals'].includes(q.mode)
 const stream=route==='papers'&&q.mode==='latest'
 const resultURL=p=>route==='papers'?paperURL(p):url(route,p)
 const tabs=route==='papers'?(Object.hasOwn(explorations,q.mode)?explorations:{}):
 route==='news'?{archive:t('事件归档','Archive'),hot:t('热门','Trending'),progress:t('事件进展','Progress')}:
 route==='saved'?{'':t('我的收藏','Saved'),recent:t('最近阅读','Recent'),queue:t('待读','Read later'),follow:t('专题关注','Following'),watch:t('关注事件','Tracked events')}:{}
 let rows=route==='news'?news:route==='papers'?papers:route==='venues'?papers.filter(x=>x.venue_code&&x.status==='published'):route==='code'?code:route==='saved'?(q.mode==='follow'?papers.filter(x=>x.topics.some(k=>prefs.saved.includes(k))):(q.mode==='recent'?prefs.recent:q.mode==='queue'?prefs.queue:prefs.saved).map(k=>map[k]).filter(Boolean)):all
 const controls=route==='saved'?'<div class="actions">'+button('export',t('导出','Export'))+button('import',t('导入','Import'))+'<input type="file" hidden id="file" accept=".json">'+button('batch',t('当前页标为已读','Mark page read'))+'</div>':''
 let html=head(route==='venues'?t('顶会顶刊','Conferences & Journals'):nav()[route]||t('全站搜索','Search'),({venues:t('仅统计本站正式收录的已发表论文。未知轨道单列，数量不代表整届规模。','Published records in this collection only. Unconfirmed tracks are separate.'),code:t('GitHub 仓库及引用原文的资源卡。官方身份与复现条件待核。','Linked repositories. Affiliation and reproducibility unverified.'),saved:t('仅保存在本机浏览器。导入将合并已有记录。','Stored only in this browser.'),news:t('按事件和来源链整理，窗口截至最近一次采集。','Source reports as of the latest collection.'),papers:t('仅展示正式收录的研究。阅读推荐与全文学术评价分开计算。','Indexed studies. Reading priority and full-text evaluation are independent.')})[route],controls)
 if(['papers','code','news'].includes(route)&&q.metric&&q.issue){
  const ids=db.issues.find(i=>i.day===q.issue)?.stats?.[q.metric]
  if(!Array.isArray(ids))return html+'<p class="guide">'+t('该日期无可核验的统计。','No verified breakdown for this date.')+'</p>'
  rows=ids.map(k=>map[k]).filter(x=>x?.kind===(route==='code'?'resource':route==='news'?'news':'paper'))
  if(!rows.length&&metric(db.issues.find(i=>i.day===q.issue)?.stats,q.metric)==='—')return html+'<p class="guide">'+t('统计仍在补充。','Counts pending.')+'</p>'
 }
 if(route==='papers')html='<h1 class="sr-only">'+nav().papers+'</h1>'
 if(stream){
  html+=latestPanel(rows.filter(x=>!q.format||q.format===x.publication))
  html+='<div class="pills edition-kinds">'+[['','全部','All'],['preprint','预印','Preprints'],['conference','会议','Conferences'],['journal','期刊','Journals']].map(([k,z,e])=>link(paperURL({...q,format:k,page:1}),t(z,e),(q.format||'')===k?'chosen':'')).join('')+'</div>'
 }
 else if(byOutlet){
  rows=rows.filter(x=>x.publication===q.mode.slice(0,-1))
  html+=outlets(rows)
 }
 else if(route==='code'){
  html+='<div class="pills">'+[['','全部','All'],['project','项目','Projects'],['models','模型','Models'],['datasets','数据集','Datasets'],['tools','工具','Tools'],['paper','论文代码','Paper code']].map(([k,z,en])=>link(url('code',k?{group:k}:{}),t(z,en),(q.group||'')===k?'chosen':'')).join('')+'</div>'
 }
 else if(route==='papers'&&!q.metric&&!Object.keys(tabs).length){
  html+='<div class="aggregate">'+t('累计收录 ','Indexed papers ')+papers.length+'</div>'
  const options=deepView?
   [[{qualification:'abstract'},t('摘要解读及以上','Abstract or deeper')],[{qualification:'full'},t('全文精读','Full-text reviews')],[{qualification:'seven'},t('独立学术评价','Independent appraisal')],[{qualification:'readable'},t('全文可读','Readable text')],[{mode:'focus'},t('重点推荐','Recommended')]]:
   [[{},t('全部论文','All papers')],[{start:offsetDay(db.meta.day,-6),end:db.meta.day,basis:'first'},t('近七天','7 days')],[{qualification:'readable'},t('可读全文','Readable')],[{mode:'focus'},t('重点推荐','Picks')],[{sort:'added'},t('最新收录','Recently added')],[{mode:'published'},t('正式发表','Published')],[{status:'preprint'},t('预印本','Preprints')],[{open:'yes'},t('已关联代码','Linked code')],[{mode:'archive'},t('历史补录','Backfills')]]
  html+='<div class="pills library-modes">'+options.map(([params,name])=>link(url('papers',params),name,address()===url('papers',params)?'chosen':'')).join('')+'</div>'
 }
 if(Object.keys(tabs).length)html+='<div class="tabs">'+Object.entries(tabs).map(([k,v])=>link(url(route,k?{mode:k}:{}),v,k===(q.mode||'')?'selected':'')).join('')+'</div>'
 if(route==='saved'&&q.mode==='watch')return html+watchList()
 if(route==='papers'&&q.mode==='trends')return html+explore()
 if(route==='papers'&&q.mode==='graph')return html+constellation()
 if(q.mode==='matrix')return html+cross()+trend()+insights()
 if(q.mode==='topics')return html+library()+'<section>'+Object.entries(db.topics).map(([k,v])=>'<article>'+save({id:k})+link(url('papers',{T:k}),esc(k+' · '+v))+'</article>').join('')+'</section>'
 if(route==='venues'){
  html+='<details class="shelf"><summary>'+t('浏览会刊专题','Venue collections')+'</summary>'+library(true)+'</details>'
  const fields=['A01','A02','A03','B02','B03','A08']
  html+='<div class="pills">'+fields.map(k=>link(url(route,{field:k[0],value:k,year:q.year||''}),esc(label(k)),q.value===k?'chosen':'')).join('')+'</div>'
  const directories=Object.entries(db.meta.health).filter(([k,v])=>v.venue&&v.year)
  if(directories.length)html+='<details class="shelf"><summary>'+t('目录同步 · 仅展示已解析范围','Directory sync · observed records only')+'</summary>'+directories.map(([k,v])=>{
   const count=rows.filter(x=>x.sources.includes(k)).length
   return '<p>'+link(url(route,{year:v.year,venue:v.venue}),esc(v.venue+' '+v.year))+' · '+esc(v.state)+' · '+stamp(v.checked_at)+' · '+t('目录解析 ','Parsed ')+(v.directory_entries??'—')+t(' · 本站已收录 ',' · Indexed ')+count+'</p>'
  }).join('')+'</details>'
  const counts=new Map()
  for(const x of rows)counts.set(x.venue_code,(counts.get(x.venue_code)||0)+1)
  html+='<div class="pills">'+[...counts].sort((a,b)=>b[1]-a[1]).slice(0,10).map(([k,n])=>link(url('venues',{venue:k}),esc(k)+' · '+n)).join('')+'</div>'
  const pct=rows.length?Math.round(100*rows.filter(x=>x.repository).length/rows.length):0
  html+='<p class="guide">'+t('当前覆盖 ','Indexed ')+rows.length+t(' 篇 · 代码线索占比 ',' · Code links ')+pct+'% · '+['A01','A02','A03','B02','B03'].map(k=>label(k)+' '+rows.filter(x=>[...x.directions,...x.domains].includes(k)).length).join(' / ')+'</p>'
  let across=opts(rows.map(x=>x.venue_year||x.date.slice(0,4)))
  html+='<section class="shelf">'+section(t('已覆盖出版记录','Publication coverage'))+'<div class="pills">'+across.slice(-7).reverse().map(y=>link(url(route,{year:y}),y+' · '+rows.filter(x=>(x.venue_year||x.date).startsWith(y)).length)).join('')+'<span>'+opts(rows.map(x=>x.venue_code)).length+t(' 种会刊',' venues')+' · '+rows.filter(x=>x.repository).length+t(' 篇有代码',' with code')+'</span></div></section>'
 }
 if(route==='papers'&&!byOutlet&&!stream)html+='<div class="library-options"><details class="interests" '+(q.prefs?'open':'')+'><summary>＋ '+t('我的关注方向','My research interests')+' · '+prefs.interests.length+'</summary><div class="pills">'+Object.keys(axes).map(k=>'<span>'+save({id:k})+esc(label(k))+'</span>').join('')+'</div><p>'+t('仅保存在本机，用于优先阅读排序。','Local only · used for priority sorting.')+'</p><div class="pills">'+[...Object.keys(db.axes.A),...Object.keys(db.axes.B),...Object.keys(db.topics)].map(k=>button('interest',esc(db.topics[k]||label(k)),k,prefs.interests.includes(k)?'chosen':'')).join('')+'</div>'+link(url('papers',new URLSearchParams('sort=priority')),t('查看推荐 →','See picks →'))+'</details>'
 if(route==='papers'&&!q.metric&&!stream&&!byOutlet)html+='<details class="shelf shortcuts"><summary>'+t('时间与专题','Dates & collections')+'</summary><div class="pills">'+[1,3,7,30,90].map(n=>link(url('papers',{...q,page:1,recent:n}),n===1?t('24 小时 · 精确时间','24h · precise only'):n+t(' 天',' days'),+q.recent===n?'chosen':'')).join('')+link(url('papers/latest'),t('今日收录','Indexed today'))+'</div>'+collections()+'</details>'
 if(route==='papers'&&!byOutlet&&!stream)html+='</div>'
 html+='<section>'+filters(rows)
 rows=rows.filter(match)
 if(stream&&!q.sort||q.sort==='added')rows.sort((a,b)=>(b.first_indexed_at||'').localeCompare(a.first_indexed_at||'')||a.id.localeCompare(b.id))
 if(q.sort==='newest')rows.sort((a,b)=>publication(b).localeCompare(publication(a)))
 if(q.sort==='quality')rows.sort((a,b)=>(b.quality?.Q?.score??-1)-(a.quality?.Q?.score??-1))
 if(q.sort==='relevant')rows.sort((a,b)=>(b.quality?.R||0)-(a.quality?.R||0))
 if(q.sort==='popularity'){
  const scores=new Map()
  for(const event of db.pulse.events){
   if(!event.current||!Number.isFinite(event.score))continue
   for(const key of [...event.papers,event.url].filter(Boolean))scores.set(key,Math.max(scores.get(key)??-1,event.score))
  }
  const activity=x=>Math.max(...[x.id,x.repository,x.url,...(x.cards||[]).map(r=>r.url)].map(k=>scores.get(k)??-1))
  const total=rows.filter(x=>activity(x)>=0).length
  html+='<p class="guide">'+(total?t('已关联实时快讯的论文数 ','Papers linked to live observations ')+total+t(' · 按最高关联关注度排序，未观测项置后。',' · Highest linked attention first, unobserved items last.'):t('未取得可比的关联动态，保留原顺序。','No linked activity samples. Original order retained.'))+'</p>'
  if(total)rows.sort((a,b)=>activity(b)-activity(a))
 }
 if(q.sort==='open')rows.sort((a,b)=>Number(!!b.repository)-Number(!!a.repository))
 if(route==='papers'&&!q.sort&&!q.mode&&!q.metric)rows=discoveryOrder(rows)
 if(q.sort==='priority')rows.sort((a,b)=>priority(b)-priority(a)||Number(!!b.focus)-Number(!!a.focus)||(b.quality?.P||0)-(a.quality?.P||0))
 if(q.sort==='old')rows.reverse()

 if(q.sort==='title')rows.sort((a,b)=>a.title.localeCompare(b.title))
 if(route==='news'&&q.mode==='hot') rows=rows.filter(x=>eligible(x)&&heat(x)!=null).sort((a,b)=>heat(b)-heat(a))
 const pages=Math.ceil(rows.length/12),p=Math.max(1,Math.min(pages,parseInt(q.page)||1))
 const jump=k=>link(resultURL({...q,page:k}),k,'btn')
 const unknown=stream&&!rows.length&&(streamStatus(streamDate())!=='success'||q.change&&['reading','open','version','promotion'].includes(q.change))
 html+='<div class="results"><b>'+(unknown?'—':rows.length)+t(' 条结果',' results')+'</b>'+Object.entries(q).filter(([k])=>!['page','mode'].includes(k)).map(([k,v])=>'<small>'+esc(label(v))+'</small>').join('')+(route==='papers'?button('display',prefs.list?t('卡片视图','Cards'):t('列表视图','List')):'')+(route==='papers'||route==='venues'?button('density',prefs.compact?t('标准视图','Standard'):t('紧凑视图','Compact')):'')+link(resultURL(byOutlet?{mode:q.mode}:stream?{mode:'latest',on:streamDate()}:{}),t('清空','Reset'))+button('share',icon('link')+t('分享','Share'))+'</div>'
 last=rows.slice((p-1)*12,p*12)
 results=rows
 const tiles=route==='papers'&&!prefs.list
 return html+(rows.length?tiles?'<div class="gallery">'+last.map(tile).join('')+'</div>':last.map(x=>x.kind==='daily'?'<article>'+save(x)+link(path(x),esc(x.title))+'</article>':card(x)).join(''):'<p class="empty">'+(unknown?t('暂无可核实记录，不能确认新增为零。','Coverage not confirmed.'):stream&&Object.keys(q).every(k=>['mode','on','page'].includes(k))?t('当天检索完成，暂无新增收录。','Search complete. No new admissions.'):t('当前条件下暂无记录。可放宽日期或筛选条件。','No results. Try a broader date or topic.'))+'</p>')+'</section>'+(pages>1?'<div class="pager">'+(p>1?jump(p-1):'')+'<b>'+p+' / '+pages+'</b>'+(p<pages?jump(p+1):'')+'</div>':'')
}

function repoInfo(x){
 if(x.hub)return esc([x.hub.license||t('许可待核','License pending'),x.hub.gated?t('申请访问','Gated'):t('访问条件见原站','Check access at source'),t('资源卡引用此文，归属待核','Cites this paper · ownership unverified')].join(' · '))
 const info=x.repo_info
 return info?esc([info.license||t('许可待核','License unknown'),t('最近推送 ','Last push ')+info.pushed?.slice(0,10),t('核验 ','Checked ')+info.checked.slice(0,10),info.archived?t('归档','Archived'):null].filter(Boolean).join(' · ')):t('仓库信息待核','Repository metadata pending')
}
function aiReading(x){
 if(x.kind==='news')return overviewNote(x)
 if(x.editorial){
  const e=x.editorial
  const fields=[['question','研究问题','Question'],['approach','方法','Approach'],['findings','作者报告','Author findings'],['gap','材料缺口','Caveats'],['reason','阅读理由','Why read']]
  return '<div class="evidence"><b>'+t('PaperFathom 校订 · 依据摘要','Edited abstract · Chinese')+'</b><p>'+esc(e.one_line)+'</p><small>'+esc(e.method)+' · '+esc(e.edited)+'</small></div>'+
   '<details open><summary>'+t('中文摘要校订稿','Edited Chinese translation')+'</summary>'+e.abstract_zh.split('\n\n').map(s=>'<p>'+esc(s)+'</p>').join('')+'<small>'+t('原作者见上，译文有改动。','Adapted from the authors above. ')+link(e.source,t('原文','Source'))+' · '+link(e.license,'CC BY 4.0')+'</small></details><dl>'+fields.map(([k,z,en])=>'<dt>'+t(z,en)+'</dt><dd>'+esc(e[k])+'</dd>').join('')+'</dl>'
 }
 if(x.event_notice)return quick(x)
 const a=x.ai
 const body=x.body_check
 const bodyLink=()=>{
  if(!body)return ''
  const p=x.url.match(/^https:\/\/proceedings\.mlr\.press\/v(\d+)\/([a-z0-9]+)\.html$/)
  let url=x.url
  if(body.source==='arxiv'||body.source==='arxiv_pdf')url='https://arxiv.org/'+(body.source==='arxiv'?'html/':'pdf/')+x.arxiv_id+x.version
  if(body.source==='pmc'&&body.doi===x.doi&&/^PMC[1-9][0-9]{0,11}$/.test(body.ref))url='https://pmc.ncbi.nlm.nih.gov/articles/'+body.ref+'/'
  if(body.source==='acl')url=(x.url.includes('aclanthology.org/')?x.url.replace(/\/$/,''):'https://aclanthology.org/'+x.doi.split('/')[1])+'.pdf'
  if(body.source==='pmlr'&&p)url='https://raw.githubusercontent.com/mlresearch/v'+p[1]+'/main/assets/'+p[2]+'/'+p[2]+'.pdf'
  return '<p>'+link(url,t('查看已核验的全文','Open verified text'))+' · '+esc(body.extent)+(['arxiv','pmc'].includes(body.source)?t(' 节',' sections'):t(' 页',' pages'))+
   ' · '+t('仅核验正文可读性，未据此评分','Text availability check only, no grade assigned')+'</p>'
 }
 const sig=x.signals
 if(sig){
  const kind=sig.source==='openalex'?t('摘要索引词','Abstract index terms'):sig.source==='preprint'?t('关联预印本摘要术语','Related preprint terms'):t('摘要术语','Abstract terms')
  const source=({datacite:'DataCite',crossref:'Crossref',epmc:'Europe PMC',catalog:'PaperFathom',arxiv:'arXiv',openalex:'OpenAlex',acl:'ACL Anthology',pmlr:'PMLR',miccai:'MICCAI',journal:'JTE'})[sig.source]||sig.source
  const by=sig.related?link('https://arxiv.org/abs/'+sig.related,'arXiv'):esc(source)
  const n=sig.note
  const headline=a&&!a.abstract_zh?'<p class="basis-note">'+t('仅依据题名','Title only')+' · '+esc(a.one_line)+'</p>':''
  return '<div class="evidence ai">'+headline+'<b>'+(n?t('AI 阅读提示','AI reading prompts')+' · '+esc(n.model)+' · ':'')+kind+'</b>'+
   (n?'<p>'+esc(n.guide)+'</p><p>'+esc(n.question)+'</p>':'')+'<p>'+sig.terms.map(esc).join(' · ')+'</p><small>'+by+' · '+esc(sig.checked)+' · '+
   t('术语仅供定位，方法与结论请核对原文。','Term matches only. Check methods and results in the paper.')+'</small></div>'+bodyLink()
 }
 const note=()=>{
  if(x.kind!=='paper'||a?.abstract_zh)return ''
  const states={deferred:t('等待下一轮处理','Deferred to a future run'),needs_review:t('解读待复核','Review required'),
   blocked:t('调用待核查','Request under review'),notice:t('出版方通知','Publisher notice'),
   retryable:t('服务暂不可用，稍后重试','Service unavailable, retry pending')}
  const state=states[x.ai_state]||(!x.material?.found?t('等待摘要补查','Awaiting abstract lookup'):
   x.material.license?t('等待摘要解读','Abstract analysis pending'):t('摘要翻译许可待核实','Abstract translation rights unconfirmed'))
  return '<p><small class="basis-note">'+state+'</small></p>'
 }
 if(!a)return note()
 const mlr=x.url?.match(/^https:\/\/proceedings\.mlr\.press\/v(\d+)\/[a-z0-9-]+\.html$/)
 const original=mlr&&x.venue?esc('PMLR '+mlr[1]+' · '+x.venue):t('原文','Source')
 const fields=[['background','研究背景','Context'],['question','研究问题','Question'],['method','核心方法','Method'],['contribution','主要贡献','Contribution'],['experiments','实验设置','Experiments'],['findings','作者报告的发现','Reported findings'],['scope','适用范围','Scope'],['limitations','作者指出的局限','Limitations'],['gap','证据缺口','Evidence gaps'],['reason','阅读理由','Why read'],['future','后续问题','Open questions'],['transfer','迁移设想 · 尚未验证','Transfer hypothesis · untested']]
 return '<div class="evidence ai"><b>'+t('AI 导读','AI brief')+' · '+(a.abstract_zh?t('依据摘要','Abstract'):t('仅依据题名','Title only'))+'</b><p>'+esc(a.one_line)+'</p><small>'+esc(a.model)+' / '+esc(a.prompt)+' · '+stamp(a.at)+'</small><p class="tags">'+[...a.technical,...a.application].map(k=>'<small>'+esc(label(k))+'</small>').join(' · ')+'</p></div>'+
 bodyLink()+note()+(a.abstract_zh?'<details open><summary>'+t('AI 中文摘要翻译','AI translation · Chinese')+'</summary><p>'+esc(a.abstract_zh.replaceAll('\\%','%'))+'</p><small>'+t('原作者见上，译文有改动。','Adapted from the authors above. ')+link(x.url,original)+' · '+link('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')+'</small></details><h2>'+t('AI 结构化解读','AI analysis · Chinese')+'</h2><dl>'+fields.filter(([k])=>a[k]).map(([k,z,e])=>'<dt>'+t(z,e)+'</dt><dd>'+esc(a[k])+'</dd>').join('')+'</dl>':'')
}
function transfer(x){
 if(x.transfer?.kind!=='rule')return ''
 const protocol=x.directions.includes('A03')?t('用按时间留出的遥感序列，比较相同算力下的多步误差。先校正云层、传感器和季节变化。','Test multi-step prediction on temporally held-out earth imagery. Control for clouds and sensor shifts.'):x.topics.includes('T06')?t('在三维体数据上比较等显存配置的词元压缩与稠密编码。按患者分组，分层报告小病灶误差。','Compare token compression with dense coding under equal memory, with patient-level splits and small-lesion checks.'):t('在相同训练预算下，对比冻结、微调与从头训练。医学体数据按患者、遥感波段数据按区域隔离，先核对通道与标注差异。','Compare frozen, tuned and scratch baselines under equal compute. Match channels and labels and split by patient or region.')
 return '<div class="evidence"><b>'+t('跨领域设想 · 平台规则，尚未验证','Cross-domain hypothesis · rule based, untested')+'</b><p>'+esc(x.transfer.question)+'</p><p>'+esc(protocol)+'</p>'+link(x.url,t('核对原始方法','Check source method'))+'</div>'
}
function researchLinks(x){
 const names={cites:t('引用','References'),cited_by:t('被引','Cited by'),authors:t('作者同名','Name match'),institutions:t('机构名称相同','Affiliation match')}
 const links=Object.entries(x.connections||{})
 if(!links.length)return ''
 return '<section><h2>'+t('研究线索','Study connections')+'</h2><small>'+t('引用依据 Crossref 登记的 DOI。姓名或机构相同仅供查找。','Citations use Crossref DOI deposits. Names and affiliations are search clues.')+'</small>'+
 links.map(([id,types])=>'<p>'+esc(types.map(k=>names[k]).join(' · '))+'　'+link(url('papers/'+id),esc(map[id]?.title||id))+'</p>').join('')+'</section>'
}
function citations(x){
 const items=(x.links||[]).filter(z=>z.by!=='mention'&&map[z.id])
 const issues=x.kind==='paper'?db.issues.filter(i=>i.digest?Object.values(i.digest.columns).flat().some(v=>v.id===x.id):Object.values(i.groups||{}).some(g=>g.includes(x.id))):[]
 if(!items.length&&!issues.length)return ''
 return '<section>'+section(t('相关报道与日报','Related coverage'))+items.map(z=>{
  const y=map[z.id]
  return '<div class="brief">'+link(y.kind==='news'&&y.event?eventUrl(y):path(y),titleOf(y))+'<small>'+esc(z.by)+'</small></div>'
 }).join('')+issues.map(i=>'<p>'+link(url('daily/'+i.day),issueTitle(i))+'</p>').join('')+'</section>'
}
function detail(x){
 if(!x||!x.kind)return head(t('记录不存在','Missing record'))+link(url('home'),t('返回首页','Home'))
 const p=x.kind==='paper'
 const index=p?papers.findIndex(r=>r.id===x.id):-1
 const next=Object.hasOwn(db,'next')?map[db.next]:papers[index+1]
 const outline=p?'<div class="toc">'+link(url('papers',{mode:'graph',center:x.id}),t('论文关联','Connections'),'btn')+(x.deep?button('anchor',t('七维精读','Review'),'reading'):'')+button('anchor',t('出版与版次','Publication'),'record')+button('anchor',t('证据与评价','Evidence'),'evidence')+(next?link(path(next),t('下一篇 →','Next →'),'btn'):'')+'</div>':''
 const fields=[['JCR 2026 · JIF 2025',x.quartiles?.join(' / ')],[t('展示形式','Presentation'),x.presentation],[t('阅读深度','Reading depth'),depthName(x)],[t('下游验证','Validation only'),x.quality?.validation?.join(', ')],[t('来源','Source'),source(x)],[t('首次发现','Discovered'),x.added],[t('首次正式收录','First indexed'),x.first_indexed_at],[t('首次公开','Public'),x.first_public_at],[t('在线发表','Online first'),x.online_at],[t('卷期日期','Print date'),x.issue_at],[t('卷','Volume'),x.volume],[t('期','Issue'),x.issue],['PMCID',x.pmcid],[t('出版 / 发布','Published'),x.published_at],[t('会刊','Venue'),x.venue],[t('版次','Version'),x.version],[t('版本时间','Version date'),x.version_at],[t('轨道','Track'),x.track],['ISSN',x.issn?.join(', ')],['DOI',x.doi],['arXiv',x.arxiv_id],['PMID',x.pmid],[t('机构','Affiliations'),x.institutions?.join(', ')],[t('模型提及','Models mentioned'),x.models?.join(', ')],[t('数据集提及','Datasets mentioned'),x.datasets?.join(', ')],[t('状态','Status'),status(x.status)],[t('新闻类别','Category'),term(x.category)],[t('关注度','Attention'),heat(x)],[t('版本历史','Versions'),Object.entries(x.versions||{}).map(([v,d])=>v+' · '+d.slice(0,10)).join(' / ')],[t('学术评级','Grade'),x.grade],[t('资源','Resources'),(x.repository||x.hub)&&repoInfo(x)]]
 return button('back',icon('back')+t('返回','Back'))+'<section class="detail">'+save(x)+feedbackFor(x)+'<h1>'+(p||x.kind==='news'?titleOf(x):esc(x.title))+'</h1>'+(!en()&&(p||x.kind==='news')&&x.title_zh?'<h2>'+esc(x.title)+'</h2><small>'+(x.translation==='ai'?'AI 中文译名':'PaperFathom 参考译名')+' · 原始题名如上</small>':'')+(!en()&&p&&!x.ai&&!x.editorial&&x.guide?'<p>'+esc(x.guide)+'</p>':'') + (warned(x)?'<p class="alert">'+t('更正或撤回提示，请先核查原始来源。','Notice or correction. Check the original source.')+'</p>':'')+outline+(x.alerts||[]).map(a=>'<p>'+link(url('paper/'+a.id),esc(t('出版方警示 · ','Publisher notice · ')+a.reason))+'</p>').join('')+'<p>'+esc(x.authors?.join(', '))+'</p>'+tags(x)+(p?lineage(x):"")+(p&&x.level!=null?'<p class="why">'+esc(levels()[x.level])+' · '+esc(t(x.reason,x.level>=3?'Abstract evidence · full review pending':x.level<2?'Outside the default collection':'Topic and method match'))+'</p>':'')+(!warned(x)&&(p||x.kind==='news')?aiReading(x):'')+(p?transfer(x)+guide(x)+analysisPanel(x)+(x.goal_terms?.length?'<p>'+t('摘要中目标句提到　','Objective cues · ')+esc(x.goal_terms.map(term).join(' / '))+'</p>':''):'')+'<div class="actions">'+link(x.url,icon('up')+t('查看原文','Original'),'primary')+(x.pdf?link(x.pdf,'PDF'):'')+(x.proceedings?link(x.proceedings,x.verification?.camera?'MICCAI · LNCS '+esc(x.verification.lncs)+t(' · 终稿与评审',' · Camera-ready & reviews'):t('会议来源','Conference')):'')+(x.verification?.camera?'<p>'+t('作者终稿 · 摘要与译文使用许可待确认','Camera-ready · abstract and translation rights pending')+'</p>':'')+(x.verification?.related?link('https://doi.org/'+x.verification.related,t('相关预印本','Related preprint')):'')+materials(x)+(x.doi?button('doi',t('复制 DOI','Copy DOI'),x.id):'')+(p?button('copy',t('复制引用','Copy citation'),x.id)+button('bib','BibTeX',x.id)+button('ris','RIS',x.id):'')+button('read',prefs.read.includes(x.id)?t('标为未读','Mark unread'):t('标为已读','Mark read'),x.id)+button('share',icon('link')+t('分享','Share'))+'</div><dl id="record">'+fields.filter(([,v])=>v!=null&&v!=='').map(([k,v])=>'<dt>'+k+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl>'+(p?assessment(x)+reviews(x)+code.filter(z=>z.url===x.repository||x.cards?.some(c=>c.url===z.url)).map(z=>'<p>'+link(path(z),esc(z.title))+' · '+repoInfo(z)+'</p>').join(''):'')+(p&&x.resource_changes?.length?'<h2>'+t('资源观测记录','Resource history')+'</h2>'+x.resource_changes.map(c=>'<p>'+stamp(c.at)+' · '+link(c.url,esc(c.action))+'</p>').join(''):'')+'<p>'+t('提及某项技术不代表作者提出了该技术。资源链接不表示已复现。','Mentions do not imply authorship. Links do not establish reproducibility.')+'</p></section>'+
 (x.kind==='news'?'<section class="detail"><h2>'+t('事件时间线','Event timeline')+'</h2>'+newsInfo(x)+indicatorCredit(x)+chronology(x,reportsOf(x),{})+'</section>':'')+
 researchLinks(x)+(x.kind==='resource'?resourceCoverage(x):citations(x))+(x.paper?'<section>'+section(t('关联论文','Linked paper'))+card(x.paper,true)+'</section>':'')+
 (p?'<section>'+section(t('相同专题','Related topics'))+papers.filter(a=>a.id!==x.id&&a.topics.some(k=>x.topics.includes(k))).slice(0,3).map(a=>card(a,true)).join('')+'</section>':'')
}
const sections=()=>({tracking:t('待跟踪论文 · 仅题录提示','Title watch'),revisit:t('历史优质论文回顾','From the archive'),featured:t('今日必读','Daily picks'),preprints:t('值得跟踪的预印本','Preprint watch'),notice:t('更正与撤回通知','Notices'),news:t('前沿热点','News'),changes:t('版本与资源变化','Version and resource changes'),archive:t('历史补录','Backfills'),code:t('开源线索','Repositories'),venues:t('会刊动态','Venues'),other:t('其他发现','More research')})
const issueTitle=i=>(i.digest?'PaperFathom '+nav().daily:t('PaperFathom 科研日报','PaperFathom Research Daily'))+' № '+i.number+' · '+i.day
function datedNotice(i){
 return i.stats?.status==='partial'||Object.values(i.digest?.health||{}).some(s=>s!=='success')?'<small>'+t('本期部分来源未完成，横线表示未确认。','Partial issue. Dashes indicate unconfirmed counts.')+'</small>':''
}
function digestBody(i,visible){
 const d=i.digest
 const names={lead:t('今日头条','Lead story'),hot:t('热点新闻','Top Stories'),live:t('今日科技快讯','Live Feed highlights'),front:t('前沿科研','At the frontier'),selected:t('学术论文精选','Paper picks'),open:t('开源模型与资源','Open models & resources'),watch:t('值得继续关注','On watch')}
 const entries=Object.values(d.columns).flat()
 const byId=Object.fromEntries(entries.map(x=>[x.id,x]))
 const href=x=>url(x.event?(map[x.id]?.event&&map[x.id].event!==x.event?'news/'+x.id:'events/'+x.event):(x.id.startsWith('paper-')?'papers/':x.id.startsWith('r-')?'code/':'trending/')+x.id)
 const origin=x=>new URL(href(x),location.href).href
 const safe=v=>String(v||'').replace(/([\\*_\x60[\]<>!#])/g,'\\$1').replace(/[\r\n]+/g,' ')
 const caption={announcement:t('官方公告','Announcement'),report:t('媒体报道','Reporting'),community:t('社区观测','Community'),resource:t('本站首次发现','First observed'),abstract:t('摘要导读','Abstract')}
 let body='',toc='',md='',n=0
 const linked=d.summary||[]
 const line=t('当日报道按事件去重，前沿新作覆盖近七日。开源按本站首次发现统计。','Reports grouped by event. Frontier covers seven days. Resources count first observations.')
 const brief=t('今日速览','Briefing')
 let firstLook='<div class="synopsis"><h2>'+brief+'</h2><small>'+t('关联来源 ','Outlets ')+d.outlets.length+' · '+line+'</small>'
 md+='\n## '+brief+'\n\n'+line+'\n\n'
 if(linked.length&&!q.direction){
  firstLook+='<p><b>'+t('AI 归纳','AI synthesis')+'</b> '
  linked.forEach(({id,text},j)=>{
   const x=byId[id]
   if(map[id]&&warned(map[id]))return
   firstLook+=esc(text)+link(href(x),'['+(j+1)+']')+' '
   md+=safe(text)+' ['+(j+1)+']('+origin(x)+')\n\n'
  })
  firstLook+='</p>'
 }else{
  const blurb=t('依据公开记录选编','From public records')
  firstLook+='<p>'+blurb+' · '+Object.keys(names).filter(k=>d.columns[k]?.some(x=>visible(x.id))).map(k=>names[k]).join(' / ')+'</p>'
 }
 firstLook+='</div>'
 for(const [k,name] of Object.entries(names)){
  const group=(d.columns[k]||[]).filter(x=>visible(x.id))
  if(!group.length)continue
  toc+=button('jump',name,k)
  body+='<h2 id="part-'+k+'"><em>'+String(++n).padStart(2,'0')+'</em>'+name+'</h2>'
  md+='\n## '+name+'\n\n'
  for(const x of group){
   const flagged=map[x.id]&&warned(map[x.id])
   const title=(flagged?t('更正或撤回提示 · ','Notice · '):'')+(en()&&(x.title_en||x.original)||x.title)
   const meta=[caption[x.basis],x.source,x.date.includes('T')?stamp(x.date)+' UTC+8':x.date,x.heat!=null?t('关注度 ','Attention ')+x.heat:null,x.license,
    x.status?status(x.status):null,x.code?'GitHub':null,x.full?t('全文材料','Full text'):null].filter(Boolean).join(' · ')
   body+='<article class="storyline '+k+'"><small>'+esc(meta)+'</small><h3>'+link(href(x),esc(title))+'</h3>'
   if(x.original&&x.original!==title)body+='<small>'+esc(x.original)+'</small>'
   md+='- ['+safe(title)+']('+origin(x)+') · '+safe(meta)+'\n'
   if(!flagged)for(const v of [en()?x.note_en||x.note:x.note,en()?x.reason_en||x.reason:x.reason].filter(Boolean)){
    body+='<p>'+esc(v)+'</p>'
    md+='  '+safe(v)+'\n'
   }
   body+='</article>'
  }
 }
 if(!n)body='<p>'+t('本期该方向暂无精选。','No selections in this area.')+'</p>'
 return {firstLook,body,toc,md}
}
function daily(){
 let items=db.issues,i=id?items.find(x=>x.day===id):items[0]
 let navs=(id?'':updateNote())+'<div class="actions edition-nav"><input type="date" aria-label="'+t('选择期次','Date')+'" id="issue-date" value="'+esc(i?.day)+'">'+(id?link(url('daily'),t('最新一期','Latest')):'')+link(url('daily/archive'),t('历史合订本','Archive'))+link(root+'rss.xml',icon('rss')+'RSS')+'</div>'
 if(!i&&id==='archive'){
  const dates=[...new Set(items.map(x=>x.day.slice(0,7)))]
  const period=dates.includes(q.month)?q.month:''
  const selected=items.filter(x=>!period||x.day.startsWith(period))
  const pages=Math.ceil(selected.length/31),page=Math.max(1,Math.min(pages,parseInt(q.page)||1))
  const jump=n=>link(url('daily/archive',{page:n,...(period?{month:period}:{})}),n,'btn')
  return head(t('历史日报','Daily archive'))+navs+'<div class="pills">'+dates.map(m=>link(url('daily/archive',{month:m}),m,m===period?'chosen':'')).join('')+'</div><section>'+
    selected.slice(31*(page-1),31*page).map(a=>'<article>'+link(url('daily/'+a.day),issueTitle(a)+' · r'+a.revision)+'</article>').join('')+'</section>'+
    (pages>1?'<div class="pager">'+(page>1?jump(page-1):'')+'<b>'+page+' / '+pages+'</b>'+(page<pages?jump(page+1):'')+'</div>':'')
 }
 if(!i)return head(nav().daily)+navs+'<section>'+('<p>'+t('当日暂无合格期次。','No issue available for this day.')+'</p>')+'</section>'
 let j=items.indexOf(i),seen=new Set(),body='',toc='',markdown='# '+issueTitle(i)+' · r'+i.revision+'\n\n'
 const here='daily/'+i.day
 const fields=x=>[...(x?.directions||[]),...(x?.domains||[])]
 const visible=key=>!q.direction||fields(map[key]).includes(q.direction)
 const labels=opts((i.digest?Object.values(i.digest.columns).flat().map(x=>x.id):Object.values(i.groups).flat()).flatMap(k=>fields(map[k])))
 if(labels.length){
  body+='<div class="pills scope">'+link(url(here),t('全部方向','All areas'),q.direction?'':'chosen')+labels.map(k=>link(url(here,{direction:k}),esc(label(k)),q.direction===k?'chosen':'')).join('')+'</div>'
 }
 if(i.zero){
  const line=t('今日检索完成，暂无符合收录标准的新论文。','Retrieval complete. No newly indexed papers today.')
  body+='<p class="guide">'+line+'</p>'
  markdown+=line+'\n'
 }
 const scopeLinks=body
 body=''
 let firstLook
 if(i.digest){
  const current=digestBody(i,visible)
  firstLook=current.firstLook;body=current.body;toc=current.toc;markdown+=current.md
 }else{
 const overview=i.overview?.items.filter(p=>map[p.id]&&!warned(map[p.id])&&visible(p.id))||[]
 if(overview.length){
  const title=t('今日科研速览','Research briefing')
  const sourceNote=i.overview.method==='selection'?t('AI 选编 · 逐句关联','AI selection · cited excerpts'):t('规则选编 · 已核验导读','Rule-selected reading notes')
  body+='<div class="edition-lead"><small>'+sourceNote+'</small><h2>'+title+'</h2><p>'
  markdown+='\n## '+title+' · '+sourceNote+'\n'
  overview.forEach(({id:key,text},n)=>{
   const target=path(map[key])
   body+=esc(text)+link(target,'['+(n+1)+']')+' '
   markdown+=text+' ['+(n+1)+']('+new URL(target,location.href).href+')\n'
  })
  body+='</p></div>'
 }else if(!q.direction&&i.stats){
  let line=t('规则汇总 · 本期新增收录 ','Rule summary · New admissions ')+metric(i.stats,'indexed')+t('，其中历史补录 ',' · Backfills ')+metric(i.stats,'backfill')
  body+='<p class="guide">'+line+'</p>'
  markdown+=line+'\n'
 }
 firstLook=body
 body=''
 if(i.projects?.length&&!q.direction){
  const title=t('开源模型与数据集','Repositories, models & datasets')
  body+='<h2 id="part-projects">'+title+'</h2><div class="pills">'
  toc+=button('jump',title,'projects')
  markdown+='\n## '+title+'\n'
  for(const p of i.projects){
   const target=url('code/'+p.id)
   body+=link(target,esc(p.title))
   markdown+='- ['+p.title.replace(/[[\]<>]/g,'')+']('+new URL(target,location.href).href+')\n'
  }
  body+='</div>'
 }
 if(!i.stats&&!i.groups.featured&&i.policy)body+='<p class="guide">'+t('今日暂无达到精选标准的新论文。','No new paper met the daily selection threshold.')+'</p>'
 if(i.highlights?.length&&!q.direction){
  const title=t('优先阅读','Reading picks')
  body+='<h2 id="part-high">'+title+'</h2>'
  toc+=button('jump',title,'high')
  markdown+='\n## '+title+'\n'
  for(const h of i.highlights){
   const r=map[h.id]
   if(!r||r.status==='notice')continue
   const name=en()?r.title:i.headlines[h.id]
   const notes=[h.question,h.method,h.reason,h.gap&&t('待核对 · ','Check · ')+h.gap].filter(Boolean)
   body+='<div class="brief">'+link(path(r),esc(name))+'<p>'+notes.map(esc).join('</p><p>')+'</p>'+(h.idea?'<small>'+t('迁移设想 · 尚未验证','Hypothesis · unverified')+'</small><p>'+esc(h.idea)+'</p>':'')+'</div>'
   markdown+='- ['+name.replace(/[[\]<>]/g,'')+'](<' +new URL(path(r),location.href).href+'>) · '+notes.join('\n  - ')+(h.idea?'\n  - 迁移设想（未验证） '+h.idea:'')+'\n'
  }
 }
 for(let k of ['notice','featured','preprints','news','changes','A01','A02','A03','A04','A05','A06','A07','A08','A09','A10','B02','B03','venues','other','code','tracking','archive','revisit']){
  const members=(i.groups[k]||[]).filter(visible)
  if(!members.length)continue
  const title=sections()[k]||label(k)
  markdown+='\n## '+title+'\n'
  toc+=button('jump',title+' · '+members.length,k)
  body+=k==='archive'?'<details id="part-archive"><summary>'+title+' · '+members.length+'</summary>':'<h2 id="part-'+k+'">'+title+'</h2>'
  for(let key of members){
   let x=map[key];if(!x)continue
   let name=k==='code'&&x.repository?x.repository.split('/').slice(-2).join('/'):en()?x.title:i.headlines?.[key]||x.title
   if(warned(x))name=t('【更正或撤回提示】','[Publisher notice] ')+name
   let target=k==='code'&&db.resources[x.repository]?url('code/'+db.resources[x.repository]):path(x)
   markdown+='- ['+name.replace(/[[\]<>]/g,'')+'](<' +new URL(target,location.href).href+'>)\n'
   const a = k!=='code'&&!warned(x)&&!i.highlights?.some(h=>h.id===key)&&i.briefs?.[key]
   const note=a?'AI · '+(a.basis==='abstract'?t('摘要','Abstract'):t('仅题名','Title only'))+'　'+a.text:''
   if(a)markdown+='  - '+note+'\n'
   body+='<div class="brief">'+link(target,esc(name))+(a?'<p>'+esc(note)+'</p>':k!=='code'&&x.kind==='paper'&&x.question?'<p>'+esc(t(x.question,'Check the evidence and limitations in the original paper.'))+'</p>':'')+'<small>'+esc(source(x)+' · '+x.date)+(x.evidence?' · '+x.evidence:'')+'　'+link(x.url,t('原始来源','Source'))+'</small></div>'
   if(k==='revisit'){
    const v=i.retrospective[key],note=t('历史回顾 · 发表 ','Earlier work · Published ')+v.date+t(' · 首次正式收录 ',' · First indexed ')+(v.admitted||t('未记录','unknown'))+' · '+v.reason
    body+='<p class="guide">'+esc(note)+'</p>'
    markdown+='  - '+note+'\n'
   }
   seen.add(key)
  }
  if(k==='archive')body+='</details>'
 }
 body+='<div class="actions">'+link(url('papers'),t('进入完整论文库','Browse all papers'))+link(url('papers',{state:'no',level:4}),t('未读精选','Unread picks'))+'</div>'
 }
 window.md=markdown
 const notice=datedNotice(i)
 const issueMeta=esc(i.day)+' · '+t('第 '+String(i.number).padStart(3,'0')+' 期','Issue '+i.number)+' · r'+i.revision
 const pager=(items[j+1]?link(url('daily/'+items[j+1].day),t('上一期','Previous')):'')+(items[j-1]?link(url('daily/'+items[j-1].day),t('下一期','Next')):'')
 const tools='<div class="actions">'+pager+button('md',t('下载 Markdown','Markdown'),i.day)+link(url(here),t('本期链接','Permalink'))+button('share',t('分享','Share'))+'</div>'
 const info=t('发布 ','Published ')+stamp(i.published)+t(' · 更新 ',' · Revised ')+stamp(i.updated)+' UTC+8 · '+Math.max(1,Math.ceil(markdown.length/850))+' min'
 return '<section class="daily detail edition">'+save({id:i.day})+'<small>'+issueMeta+'</small><h1>'+(i.digest?nav().daily:t('PaperFathom 科研日报','PaperFathom Research Daily'))+'</h1><small>'+info+'</small>'+navs+(id||i.digest?notice:'')+dailyStats(i)+firstLook+tools+scopeLinks+'<div class="toc">'+toc+'</div><progress value="0" max="100"></progress>'+body+'</section>'
}
const publishedNotes={
 "V2.6.0":{"date":"2026-12-30","zh":"改进　分开核验论文检索、预印本分页、会议目录和新闻采样。|新增　财经公告与历史材料复核。历史补录不计入实时关注度。","en":"Track literature searches, preprint pages, proceedings and feed polling separately. Recover financial releases and missing briefs without counting archival evidence as live attention."},
 "V2.5.1":{"date":"2026-12-30","zh":"改进　快讯改用独立时间线卡片，窄屏可展开资讯栏。|新增　按事件归并话题，查看小时节奏、当前热点与最新日报，在本机继续阅读。","en":"Live Feed pairs a narrower timeline with hourly activity, topics, top stories and the latest digest. Resume reading on this browser."},
 "V2.5.0":{"date":"2026-12-29","zh":"改进　主要栏目预生成完整卡片，保留侧栏和导航状态。|优化　按需载入检索数据，重复访问复用分片。","en":"Primary sections ship complete cards and retain navigation state. Search indexes load on demand and subsequent visits reuse cached shards."},
 "V2.4.2":{"date":"2026-12-29","zh":"改进　学术论文默认打开最新，可按日期查看每日收录。发现保留完整论文库和原有链接。|修复　桌面与移动端复用首屏论文导航，切换时保持布局稳定。","en":"Papers opens Latest for daily admissions. Discover keeps the full index at its original address. The static tabs stay in place while the results load."},
 "V2.4.1":{"date":"2026-12-29","zh":"改进　热点按近 24 小时有效进展排名，转载与存档补录不刷新事件。|新增　实时快讯支持七个分类、财经市场及历史组合搜索。|修复　侧栏首屏提前应用主题并固定图标与菜单位置。","en":"Top Stories tracks a rolling 24-hour window. Live Feed searches the full archive across seven sections, including Markets. Navigation uses the same layout before and after loading."},
 "V2.4.0":{"date":"2026-12-29","zh":"新增　实时快讯支持按小时、类别和来源筛选，关注事件后可在收藏页查看未读进展。|优化　十条热点均显示摘要，速读窗口按需载入报道、来源与关注度走势。|数据　扩充科技新闻来源，区分消息性质与证据等级。","en":"Track developing events in My Library and filter Live Feed by hour, topic and source.|Read every ranked story with its summary. Previews load sources, updates and attention history on demand.|Expanded technology coverage distinguishes source claims and evidence levels."},
 "V2.3.1":{"date":"2026-12-28","zh":"新增　管理端审核、官方回复及加密备份工具。|优化　加强验证超时后的重试，保留未提交的输入。|数据　使用隔离云端数据库验证编号与恢复，本版首次发布时留言服务仍在等待部署。","en":"Added operator tools for moderation, replies and encrypted backups. |Improved retries after verification failures while retaining unsent input. |Verified numbering and recovery on a separate D1 database. At the initial release, hosted posting was pending deployment."},
 "V2.3.0":{"date":"2026-12-28","zh":"新增　预印平台、出版版本关系及独立站内留言和 Issues 接口。|优化　六个论文栏目和按宽度折叠的来源筛选。|数据　补查历史 DOI，核对会议论文集与期刊分区。|修复　发现栏目按唯一研究身份核对三类数量。","en":"Added a preprint collection, version links and an independent board API. |Improved responsive filters across six papers tabs. |Checked historical DOIs, proceedings and JIF quartiles. |Fixed overlapping or unresolved publication categories."},
 "V2.2.0":{"date":"2026-12-28","zh":"新增　发现、最新、会议、期刊、探索五栏。每日流以北京时间首次正式收录为准。|优化　论文弹窗可切换导读、精读和 PDF。留言可选择在本机自动保存。|修复　排除 MDPI 出版记录，修正 IJAEOG 编号。|数据　按 JIF 学科分区复核期刊，保留证据年份和来源。","en":"New　Discover, Latest, Conferences, Journals and Explore. Daily admissions follow Beijing time.|Improved　Switch between the guide, deep reading and PDF. Drafts are opt-in.|Fixed　MDPI exclusions and IJAEOG identifiers.|Data　Category-specific JIF quartiles with year and source."},
 "V2.1.0":{"date":"2026-12-28","zh":"新增　今日日报综合选编科技报道、社区动态、学术论文与开源资源。|优化　七项导航与内容共同居中。学术论文集中提供五个入口。反馈支持长文、预览和经审核的站方回复。|修复　顶会顶刊、论文详情和历史日报的导航归属。","en":"New　Daily Digest brings together reporting, community signals, papers and open resources.|Improved　A centered navigation rail, five paper views and a feedback editor with reviewed owner replies.|Fixed　Navigation highlighting on venue, paper and historical digest pages."},
 "V2.0.0":{"date":"2026-12-28","zh":"统一事件索引与时间窗口，拆分详情与列表数据，修正研究图标签排序及弹窗资源解析，加入最小化留言快照。","en":"PaperFathom 2 brings together a research map, event timelines, a ranked news desk, a paper gallery with keyboard navigation and a privacy-conscious feedback board."},
 "V1.16.0":{"date":"2026-12-28","zh":"新增站内反馈分类、隐私提示、预览、公开留言读取与双语版本记录，最终提交由用户在 GitHub 确认。","en":"Draft and preview feedback locally, browse public issues on demand and review bilingual release notes. Only a final action on GitHub posts a message."},
 "V1.15.0":{"date":"2026-12-28","zh":"推出三列论文展厅与独立滚动阅读弹窗，保留原文、永久链接及前进后退。","en":"Read papers in a responsive gallery or switch to a compact list. The dialog supports keyboard navigation, citations, local reading state and on-demand arXiv previews with an official link."},
 "V1.14.0": {
  "date": "2026-12-28",
  "zh": "上线分时新闻榜、北京时间动态流、独立事件档案及带出处的题名级 AI 归纳。",
  "en": "A time-bounded news ranking, a Beijing-time feed and permanent event pages show sources, discussions and sampled attention. Event briefs use only attributed headlines within the existing cost caps."
 },
 "V1.13.0": {
  "date": "2026-12-28",
  "zh": "逐条复核新闻历史，增加跨语言事件、报道归属、来源链、真实变化节点与分窗关注度。",
  "en": "Reports retain their original addresses and attribution. Reviewed links, dated developments and seven observation windows distinguish publisher coverage from independent evidence."
 },
 "V1.12.0": {
  "date": "2026-12-28",
  "zh": "扩展 29 个订阅入口，增加中英文技术筛选、小时轻采集及双小时复核。",
  "en": "Adds 29 feed endpoints, Chinese and English relevance checks, hourly lightweight updates and a two-hour reconciliation pass. Listings credit the original source and link directly to its publication."
 },
 "V1.11.0": {
  "date": "2026-12-28",
  "zh": "按首次公开日生成研究共现图、重点速览与领域趋势。",
  "en": "Explore seven or thirty days of co-occurrence across eight fields, distinct first-release counts and links to the underlying studies."
 },
 "V1.10.0": {
  "date": "2026-12-28",
  "zh": "隔离部署回执测试的环境变量，保留真实运行中较新成功时间优先的保护。",
  "en": "A separate overview link, a narrower layout and a motion preference keep the workspace readable. The existing six sections, personal storage and article links remain available."
 },
 "V1.9.1": {
  "date": "2026-12-28",
  "zh": "来源健康计数仅对登记来源逐项核对，引用补查作为独立作业展示，缺失或限流不计入成功。",
  "en": "PaperFathom distinguishes reading priorities, evidence depth and academic judgments. The library now has separate filters for readable text, full-text reviews and independent appraisals. Score weights remain unchanged. The release adds a held-out title sample and a verified copy check for eligible NLM open data. Bounded Crossref requests link deposited reference DOIs and label name matches separately. Long section identifiers can now be abbreviated without dropping source text or changing the spending caps. Source health now counts registered feeds separately from citation jobs."
 },
 "V1.9.0": {
  "date": "2026-12-28",
  "zh": "增加独立阅读深度、按论文类型选用评阅标准，扩展有明确许可的 Europe PMC 正文解析，核查题名、作者、版本和独立表格。精读批次按精选、推荐、正文与会刊排序，复用已结算结果。",
  "en": "Separates reading depth from ranking, expands licensed full-text checks to versioned Europe PMC articles with detached tables, and prioritizes eligible studies for independent reviews. Prior verified readings remain available. No score is inferred from text availability."
 },
 "V1.8.1": {
  "date": "2026-12-28",
  "zh": "增加类别检索余量控制、方向词组与模型跟踪，区分验证场景。扩展规范标识匹配，同题记录保留原身份并提示复核。",
  "en": "Adds a capacity-aware vision category sweep, guarded topic and model recall, and new identifier checks. Title collisions stay separate for review. A recall match never confers recommendation."
 },
 "V1.8.0": {
  "date": "2026-12-28",
  "zh": "增补 ICML、MIDL、CoRL、ACL、EMNLP、NAACL 与 NeurIPS 指定年度目录，记录实际解析量和续查位置，校对电子刊号。目录统计与站内收录分别展示。",
  "en": "Official proceedings now include additional PMLR and ACL Anthology volumes and track-specific NeurIPS entries. Directory activity is separate from the number of indexed papers."
 },
 "V1.7.2": {
  "date": "2026-12-28",
  "zh": "科研日报分离近七日新作、首次收录、历史补录与修订。只用摘要级导读选编速览，题录线索独立跟踪。按整年或整月的结束边界保守判断补录。",
  "en": "Research Daily now separates recent publications, admissions, historical additions and versions. Briefings select abstract-based evidence only. Shortcuts and date filters keep older links working."
 },
 "V1.7.1": {
  "date": "2026-12-28",
  "zh": "统一 arXiv 串行节流、请求合并和退避。分开记录源端发布时间、入选时间与观察结果，补齐新闻轮转中的 MIT，新增 PyTorch 官方 RSS。",
  "en": "Source diagnostics distinguish feed publication, selected stories and collection activity. The arXiv client serializes requests, reuses identical queries and defers throttled windows."
 },
 "V1.7.0": {
  "date": "2026-12-28",
  "zh": "科研日报按北京时间编发，公开分项证据、方向筛选、可追溯的 AI 选句和历史回顾。仅在核心来源完整时确认零新增。模型缺席或账本有未结预留时保留基础采集，禁止新增付费调用。按资源首次公开出现时间回放新增链接，跨来源按稳定 ID 核对重复观察。发布前使用实际公开分片运行首页、日报、四项明细与跨日状态检查。Crossref 的 IGARSS 2026 专项按已查证的论文集全名过滤，各页沿用同一条件，不改变一般领域查询和本地收录门槛。",
  "en": "Research Daily combines cited excerpts, research filters, permanent issues and per-issue count snapshots. A confirmed empty day can include clearly dated reading suggestions. Missing evidence stays unconfirmed. Deployment includes verified proceedings filters and a render check against the generated public shards. Two arXiv windows were still pending at release after rate limiting. Automatic recovery remains scheduled."
 }
}
function feedbackFor(x,key){
 if(!key)key=path(x).slice(root.length).replace(/\/$/,'')
 return link(url('feedback',{item:key,label:(x.title_zh||x.title||'').slice(0,140)}),t('反馈与纠错','Report an issue'),'correction')
}
function board(){
 const updates=q.tab==='updates'
 const tabs='<div class="tabs">'+link(url('feedback'),t('留言板','Board'),updates?'':'selected')+link(url('feedback',{tab:'updates'}),t('更新日志','Changelog'),updates?'selected':'')+'</div>'
 const title=head(t('反馈与交流','Feedback'),'PaperFathom · '+db.version)+tabs
 if(updates){
  const list=Object.entries(publishedNotes).map(([v,o])=>'<details'+(v===db.version?' open':'')+'><summary>'+esc(v)+' <small>'+esc(o.date)+'</small>'+(v===db.version?'<b>'+t('最新版本','Latest')+'</b>':'')+'</summary>'+
   t(o.zh,o.en).split('|').map(line=>'<p>'+esc(line)+'</p>').join('')+link(repo+'/releases/tag/'+v,'GitHub Release ↗')+'</details>').join('')
  return title+'<section class="logbook">'+link(repo+'/blob/main/CHANGELOG.md',t('完整开发记录','Full changelog')+' ↗')+list+'</section>'
 }
 const issues=q.type==='issue'||!!q.item
 const seed=/^(?:papers\/paper-|news\/news-|(?:events|trending)\/event-|code\/r-)[a-f0-9]{12,64}$/.test(q.item)?(q.label||'').slice(0,140)+'\n'+new URL(url(q.item),location.href).href+'\n':''
 const active=q.filter??(!q.post&&issues?'issue':'')
 const lists=[['',t('全部','All')],['message',t('留言','Messages')],['issue','Issues']]
 const opts=(list,current)=>list.map(([k,v])=>'<option value="'+k+'" '+(current===k?'selected':'')+'>'+v+'</option>').join('')
 return title+'<section class="writeup"><form id="compose" data-kind="'+(issues?'issue':'message')+'"><div class="tabs">'+
  lists.slice(1).map(([k,v])=>link(url('feedback',{type:k,filter:k==='issue'?'issue':''}),v,issues===(k==='issue')?'selected':'')).join('')+
  '</div><input id="nickname" maxlength="28" autocomplete="off" placeholder="'+t('昵称（选填）','Nickname (optional)')+'" aria-label="'+t('昵称（选填）','Nickname (optional)')+'">'+
  '<textarea id="letter" rows="4" required aria-label="'+t('正文','Body')+'" placeholder="'+(issues?t('描述遇到的问题或提出改进建议……','Describe the issue or propose an improvement…'):t('想说点什么……','Share your thoughts…'))+'">'+esc(seed)+'</textarea>'+
  '<div class="board-actions"><button id="board-info" type="button" aria-expanded="false" aria-controls="board-help" aria-label="'+t('留言须知','Posting guidelines')+'">'+icon('info')+'</button>'+
  '<small id="letters"></small><button type="button" id="erase" hidden>'+t('清空','Clear')+'</button><button class="primary" type="submit" disabled>'+(issues?t('提交Issue','Submit issue'):t('发表留言','Post message'))+'</button></div></form>'+
  '<div id="board-help" role="note" popover="manual" hidden><strong>'+t('留言须知','Posting guidelines')+'</strong><ul>'+
  '<li>'+t('留言会公开展示。请勿填写联系方式、密码、密钥、私人日志等敏感信息。','Posts are public. Leave out contact details, passwords, keys and private logs.')+'</li>'+
  '<li>'+t('无需注册或登录，昵称可选填。','No account is needed. A nickname is optional.')+'</li>'+
  '<li>'+t('身份凭证保存在当前浏览器。清除网站数据或更换设备后，将无法管理原来的内容。','Your browser holds your credential. Clearing site data or changing devices removes access to earlier posts.')+'</li>'+
  '<li>'+t('每条内容仅可成功编辑一次。你可以删除自己的内容，已有回复将保留。','Each post can be edited once. You can delete your own posts. Existing replies stay in the discussion.')+'</li></ul></div>'+
  '<div id="challenge"></div><p id="board-state" role="status"></p></section>'+
  '<section class="board-feed"><div class="tabs">'+lists.map(([k,v])=>link(url('feedback',{type:issues?'issue':'message',filter:k,...(q.sort?{sort:q.sort}:{})}),v+' <span data-total="'+(k||'all')+'"></span>',active===k?'selected':'')).join('')+
  '<a data-mine class="'+(active==='mine'?'selected':'')+'" href="'+esc(url('feedback',{filter:'mine',...(q.sort?{sort:q.sort}:{})}))+'">'+t('我的','Mine')+' <span></span></a>'+
  '<button type="button" data-inbox aria-controls="alerts" aria-expanded="false">'+icon('bell')+t('消息','Inbox')+'<span data-unread hidden></span></button>'+
  '<select id="post-sort" aria-label="'+t('排序','Sort')+'">'+opts([['',t('最新发布','Latest')],['replies',t('最近回复','Latest reply')],['popular',t('最多互动','Popular')]],q.sort)+'</select></div>'+
  '<div id="alerts" hidden></div><div id="past-threads"></div><div id="posts"></div>'+
  '<div id="owner-menu" role="menu" aria-label="'+t('内容操作','Post actions')+'" hidden></div>'+
  '<dialog id="own-delete" aria-labelledby="own-question"><form method="dialog"><h2 id="own-question"></h2><p></p>'+
  '<div><button value="cancel" autofocus>'+t('取消','Cancel')+'</button><button value="delete">'+t('确认删除','Delete permanently')+'</button></div></form></dialog></section>'
}
const boardStatus=()=>({pending:t('待处理','Pending'),progress:t('处理中','In progress'),resolved:t('已解决','Resolved'),closed:t('已关闭','Closed')})
const scratch=new Map()
const boardConfig=()=>document.querySelector('meta[name="board-api"]')
const sensitiveLetter=value=>/[\w.+-]+@[\w.-]+\.[a-z]{2,}|gh[pousr]_|sk-[\w-]{8}|github_pat_|\b[A-Z]:[\\/]|(?:^|\s)\/(?:home|Users|private|mnt)\/|(?:^|\D)\d{10,}(?!\d)|[<>]|\b(?:password|token|api[_-]?key)\s*[=:]/i.test(value)
let challengeScript
async function verifyGuest(config){
 if(!window.turnstile){
  if(!challengeScript)challengeScript=new Promise((ok,fail)=>{
   const tag=document.createElement('script')
   tag.src='https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
   const timeout=setTimeout(()=>tag.onerror(),16000)
   tag.onload=()=>{clearTimeout(timeout);if(window.turnstile)ok();else tag.onerror()}
   tag.onerror=()=>{clearTimeout(timeout);tag.remove();challengeScript=null;fail()}
   document.head.append(tag)
  })
  await challengeScript
 }
 const node=$('#challenge')
 return new Promise((ok,fail)=>{
  let widget,settled=false
  const done=token=>{
   if(settled)return
   settled=true;clearTimeout(timer)
   try{if(widget!=null)window.turnstile.remove(widget)}finally{token?ok(token):fail()}
  }
  const timer=setTimeout(()=>done(),90000)
  try{
   widget=window.turnstile.render(node,{sitekey:config.dataset.sitekey,action:'feedback',callback:done,
    'error-callback':()=>{done();return true},'expired-callback':()=>done(),'timeout-callback':()=>done(),
    'before-interactive-callback':()=>node.scrollIntoView({block:'center'}),appearance:'interaction-only',
    size:node.clientWidth<300?'compact':'flexible'})
  }catch{done()}
 })
}
// Only the dedicated board endpoint receives the random proof. It never enters preferences or URLs.
const visitorKey='pf-visitor-v1',seenKey='pf-alerts-v1',unreadKey='pf-board-unread-v1'
let boardEvents
// Other routes reuse just the last confirmed count. Only the board contacts the Worker.
function cachedUnread(){
 try{
  const n=Number(localStorage.getItem(unreadKey))
  if(localStorage.getItem(visitorKey)&&Number.isSafeInteger(n)&&n>0)return n
 }catch{}
 return 0
}
function showUnread(n){
 for(const badge of document.querySelectorAll('[data-nav-unread],[data-unread]')){
  badge.hidden=!n
  badge.textContent=n>99?'99+':n?String(n):''
  const target=badge.parentElement
  const label=badge.hasAttribute('data-nav-unread')?t('反馈','Feedback'):t('消息','Inbox')
  target.setAttribute('aria-label',label+(n?t('，未读 '+n,', '+n+' unread'):''))
 }
}
window.addEventListener('storage',e=>{
 if(e.key===unreadKey||e.key===visitorKey||!e.key)showUnread(cachedUnread())
})
window.addEventListener('pageshow',e=>{if(e.persisted)showUnread(cachedUnread())})
function boardHelp(signal){
 const info=$('#board-info'),help=$('#board-help')
 let pinned=false,delay
 function place(){
  if(help.hidden)return
  const r=info.getBoundingClientRect()
  const limit=innerHeight-12
  if(r.bottom<0||r.top>=innerHeight){close();return}
  const above=r.top-18,below=limit-r.bottom-6
  help.style.maxHeight=Math.max(80,above,below)+'px'
  const y=below>=help.offsetHeight?r.bottom+6:r.top-help.offsetHeight-6
  const edge=document.documentElement.getBoundingClientRect().left
  help.style.left=Math.max(12,Math.min(r.left-edge,document.documentElement.clientWidth-help.offsetWidth-12))+'px'
  help.style.top=Math.max(12,Math.min(y,limit-help.offsetHeight))+'px'
 }
 function open(){
  clearTimeout(delay)
  if(!help.hidden)return
  help.hidden=false
  help.showPopover?.()
  place()
  info.setAttribute('aria-expanded','true')
  info.setAttribute('aria-describedby',help.id)
 }
 function close(){
  clearTimeout(delay)
  pinned=false
  if(help.hidden)return
  help.hidePopover?.()
  help.hidden=true
  info.setAttribute('aria-expanded','false')
  info.removeAttribute('aria-describedby')
 }
 info.onfocus=open
 info.onblur=e=>{if(!help.contains(e.relatedTarget))close()}
 info.onpointerenter=e=>{if(e.pointerType==='mouse')open()}
 help.onpointerenter=()=>clearTimeout(delay)
 info.onpointerleave=help.onpointerleave=()=>{
  if(!pinned&&document.activeElement!==info)delay=setTimeout(close,140)
 }
 info.onclick=()=>{if(pinned)close();else{open();pinned=true}}
 document.addEventListener('pointerdown',e=>{
  if(!info.contains(e.target)&&!help.contains(e.target))close()
 },{signal})
 document.addEventListener('keydown',e=>{if(e.key==='Escape')close()},{signal})
 window.addEventListener('resize',place,{signal})
 window.addEventListener('scroll',place,{signal,passive:true})
 signal.addEventListener('abort',close)
}
function visitorProof(){
 try{
  let value=localStorage.getItem(visitorKey)
  if(value===null){
   localStorage.removeItem(unreadKey)
   localStorage.removeItem(seenKey)
   const bytes=crypto.getRandomValues(new Uint8Array(32))
   localStorage.setItem(visitorKey,Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join(''))
   value=localStorage.getItem(visitorKey)
  }
  if(/^[a-f0-9]{64}$/.test(value))return value
 }catch{}
 return ''
}
function boardAvatar(tag,official=false){
 if(official)return '<img class="anon-avatar" src="'+root+'mark.svg" alt="">'
 const valid=/^[A-F0-9]{8}$/i.test(tag||'')
 const seed=valid?parseInt(tag,16):0
 const x=7+seed%18,y=7+(seed>>5&3),crest=12+(seed>>8&7)
 return '<svg class="anon-avatar tone-'+(valid?seed%6:'plain')+'" viewBox="0 0 32 32" aria-hidden="true">'+
  '<circle cx="16" cy="16" r="16"/><circle cx="'+x+'" cy="'+y+'" r="3" fill="white"/>'+
  '<path fill="white" d="M4 20Q10 '+(crest-6)+' 16 19T28 17V20Q22 26 16 22T4 23Z"/></svg>'
}
function boardAlerts(signal,records){
 const button=$('[data-inbox]'),panel=$('#alerts')
 let alerts=null,seen=new Set()
 showUnread(cachedUnread())
 button.disabled=true
 function readFlags(){
  try{
   const values=JSON.parse(localStorage.getItem(seenKey))
   seen=new Set(Array.isArray(values)?values:[])
  }catch{seen.clear()}
 }
 function render(publish=false){
  if(!alerts)return
  const count=alerts.filter(a=>!seen.has(a.key)).length
  if(publish){
   showUnread(count)
   try{localStorage.setItem(unreadKey,String(count))}catch{}
  }
  if(panel.hidden)return
  panel.innerHTML='<div class="alert-head"><strong>'+t('回复与处理进展','Replies and updates')+'</strong>'+
   '<button type="button" data-read-all '+(count?'':'disabled')+'>'+t('全部已读','Mark all read')+'</button></div>'+
   (alerts.map((a,i)=>{
    const read=seen.has(a.key)
    const type=a.issue_number?'Issue #'+a.issue_number:t('讨论','Discussion')
    const detail=a.value==='official'?t('收到官方回复','Official reply'):a.value==='reply'?t('有新回复','New reply'):t('状态变为','Changed to ')+boardStatus()[a.value]
    const dest=url('feedback',{post:a.post,...(a.reply?{replies:a.page||1,focus:a.reply}:{})})
    const art=boardAvatar(records.get(a.reply)?.tag,a.value!=='reply')
    return '<div class="notice '+(read?'':'fresh')+'">'+art+'<a data-alert="'+i+'" href="'+esc(dest)+'">'+esc(type+' · '+detail)+'<small>'+stamp(a.created_at)+'</small></a>'+
     '<button type="button" data-mark="'+i+'">'+(read?t('标为未读','Mark unread'):t('标为已读','Mark read'))+'</button></div>'
   }).join('')||'<p>'+t('暂无消息','No notifications')+'</p>')
 }
 button.onclick=()=>{
  panel.hidden=!panel.hidden
  button.setAttribute('aria-expanded',String(!panel.hidden))
  render()
 }
 panel.onclick=e=>{
  const flag=e.target.closest('[data-mark]'),entry=e.target.closest('[data-alert]')
  if(!flag&&!entry&&!e.target.closest('[data-read-all]'))return
  readFlags()
  if(flag||entry){
   const key=alerts[flag?.dataset.mark??entry.dataset.alert].key
   if(flag&&seen.has(key))seen.delete(key)
   else seen.add(key)
  }else for(const a of alerts)seen.add(a.key)
  try{localStorage.setItem(seenKey,JSON.stringify([...seen]))}catch{
   readFlags()
   toast(t('无法保存已读状态','Could not save read status'),6000)
   return
  }
  render(true)
  if(flag)panel.querySelector('[data-mark="'+flag.dataset.mark+'"]')?.focus({preventScroll:true})
 }
 window.addEventListener('storage',e=>{
  if(e.key===seenKey){readFlags();render()}
 },{signal})
 return items=>{
  if(!Array.isArray(items))return
  alerts=items
  button.disabled=false
  readFlags()
  const live=new Set(items.map(a=>a.key)),before=seen.size
  for(const key of seen)if(!live.has(key))seen.delete(key)
  if(seen.size!==before)try{localStorage.setItem(seenKey,JSON.stringify([...seen]))}catch{}
  render(true)
 }
}
async function bindBoard(){
 boardEvents=new AbortController()
 const signal=boardEvents.signal
 boardHelp(signal)
 const area=$('#letter'),form=$('#compose'),nick=$('#nickname'),kind=form.dataset.kind,issue=kind==='issue',output=$('#posts'),state=$('#board-state')
 const key=kind+':'+(q.item||''),max=issue?2000:1000,submit=form.querySelector('[type=submit]'),config=boardConfig()
 const last=scratch.get(key)
 if(last){area.value=last.content;nick.value=last.nickname}
 const draft=()=>({nickname:nick.value,content:area.value})
 const origin=config?.content||''
 const trusted=/^https:\/\/paperfathom-board\.[a-z0-9-]+\.workers\.dev$/.test(origin)||
  (location.hostname==='127.0.0.1'&&/^http:\/\/127\.0\.0\.1:\d+$/.test(origin))
 const proof=trusted?visitorProof():''
 let busy=false
 function changed(){
  const length=Array.from(area.value).length,invalid=length>max||!area.value.trim()
  const unsafe=sensitiveLetter(Object.values(draft()).join('\n'))
  $('#letters').textContent=length+' / '+max+(unsafe?t(' · 请移除敏感信息或标记',' · Remove sensitive text or markup'):'')
  area.style.height='auto';area.style.height=Math.min(360,Math.max(104,area.scrollHeight+2))+'px'
  submit.disabled=!!(busy||!proof||invalid||unsafe)
  $('#erase').hidden=!length&&!nick.value
  if(unsafe||$('#erase').hidden)scratch.delete(key);else scratch.set(key,draft())
 }
 form.oninput=changed;changed()
 $('#erase').onclick=()=>{area.value=nick.value='';changed();area.focus()}
 $('#post-sort').onchange=e=>navigate(url('feedback',{...q,sort:e.target.value,page:1}))
 form.onsubmit=e=>e.preventDefault()
 if(!trusted){
  state.textContent=t('留言服务尚未连接，暂时无法发表或回复。','The board is offline. Posting and replies are unavailable.')
  output.innerHTML='<p class="guide">'+t('公开留言与 Issues 将在服务接通后显示。','Public messages and issues will appear when the service connects.')+'</p>'
  $('[data-inbox]').disabled=true
  return
 }
 const api=origin+'/posts',filter=q.filter??(!q.post&&issue?'issue':''),page=Math.max(1,Number(q.page)||1)
 const thread=id=>url('feedback',{post:id}),likes=id=>'pf-like-'+id
 const headers=proof?{'X-PF-Visitor':proof}:{}
 const options={headers,redirect:'error',credentials:'omit',cache:'no-store',referrerPolicy:'no-referrer'}
 const records=new Map(),menu=$('#owner-menu'),dialog=$('#own-delete')
 const alerts=boardAlerts(signal,records)
 let opener,listRequest=0,loaded=false,unconfirmed=null
 if(!proof)state.textContent=t('浏览器存储不可用，只能浏览公开内容。','Storage unavailable. You can browse public messages only.')
 function feedback(msg){
  state.textContent=msg
  if(state.getBoundingClientRect().bottom<0||state.getBoundingClientRect().top>innerHeight)toast(msg,6500)
 }
 const action=(kind,id,text,attrs='')=>'<button type="button" data-board="'+kind+'" data-post="'+id+'" '+attrs+'>'+text+'</button>'
 function byline(x){
  const mine=x.mine&&!x.official
  const name=boardAvatar(x.tag,x.official)+(x.official?'<strong class="team">PaperFathom</strong><small class="team">'+t('官方','Official')+'</small>':'<strong>'+esc(x.nickname||t('访客','Guest'))+'</strong>')
  const when=x.edited_at&&new Date(x.edited_at).toLocaleString(t('zh-CN','en-GB'),{timeZone:'Asia/Shanghai',hour12:false})+' UTC+8'
  return '<div class="post-by">'+name+(mine?'<small data-me>'+t('我','Me')+'</small>':'')+
   (x.status?'<b class="tag '+esc(x.status)+'">'+link(thread(x.id),'#'+x.issue_number+' · '+esc(boardStatus()[x.status]))+'</b>':'')+
   '<small>'+stamp(x.created_at)+'</small>'+
   (x.edited_at?'<button type="button" data-edited title="'+esc(when)+'">'+t('已编辑','Edited')+'</button>':'')+
   (mine&&x.pending_edit?'<small data-pending-edit>'+t('修改待审核','Edit in review')+'</small>':'')+
   (mine&&x.visibility!=='public'?'<small class="pending">'+(x.visibility==='review'?t('待审核','In review'):t('已隐藏','Hidden'))+'</small>':'')+
   (mine?action('menu',x.id,icon('options'),'aria-haspopup="menu" aria-expanded="false" aria-label="'+t('更多操作','More actions')+'"'):'')+'</div>'
 }
 const authorBody=x=>byline(x)+'<p class="post-text">'+esc(x.content)+'</p>'
 function postHTML(x){
  const name=x.type==='issue'?t('该 Issue 已由作者删除','This issue was deleted by its author'):t('该留言已由作者删除','This message was deleted by its author')
  const blocked=x.deleted||x.visibility!=='public'||!proof
  const linkTo=thread(x.id)
  const liked=proof&&localStorage.getItem(likes(x.id))
  return '<article class="post" data-id="'+x.id+'">'+
   (x.unavailable?'<p data-deleted>'+t('主帖暂不可见，仅展示你的回复。','Thread unavailable. Only your replies are shown.')+'</p>':
    x.deleted?'<p data-deleted>'+name+(x.issue_number?' · #'+x.issue_number:'')+'</p>':
    byline(x)+(x.status&&q.post&&x.title&&x.title!==x.content?'<h3>'+esc(x.title)+'</h3>':'')+'<p class="post-text">'+esc(x.content)+'</p>')+
   '<div class="actions">'+(blocked?'':action('like',x.id,(liked?'♥ ':'♡ ')+x.like_count,'aria-pressed="'+!!liked+'"')+action('reply',x.id,t('回复 ','Reply ')+x.reply_count))+
   (x.visibility==='public'?action('share',x.id,t('复制链接','Copy link')):'')+
   (!q.post||x.visibility==='public'?link(linkTo,t('查看详情','Details')):'')+'</div>'+
   (q.post?x.history.map(h=>'<p>'+stamp(h.created_at)+' · '+esc(boardStatus()[h.value])+'</p>').join(''):'')+
   x.replies.map(r=>'<blockquote data-id="'+r.id+'">'+authorBody(r)+'</blockquote>').join('')+
   (q.post&&x.reply_count>100?Array.from({length:Math.ceil(x.reply_count/100)},(_,i)=>link(url('feedback',{post:x.id,replies:i+1}),t('回复页 ','Replies ')+(i+1))).join(' '):'')+'</article>'
 }
 async function retrieve(mine=0){
  const params=new URLSearchParams({page,type:filter,sort:q.sort||''})
  if(q.post){params.set('id',q.post);params.set('replies',q.replies||'1')}
  if(mine)params.set('mine_id',mine)
  const res=await fetch(api+'?'+params,{...options,signal:AbortSignal.timeout(12000)})
  if(!res.ok)throw Error()
  return res.json()
 }
 function display({counts,rows,more,notifications},anchor){
  const top=anchor?.getBoundingClientRect().top,ref=anchor?.dataset.id
  closeMenu()
  records.clear()
  for(const x of rows){
   records.set(x.id,x)
   for(const r of x.replies)records.set(r.id,{...r,type:'reply'})
  }
  for(const k of ['message','issue','all'])$('[data-total="'+k+'"]').textContent=k==='all'?(counts.message||0)+(counts.issue||0):counts[k]||0
  $('[data-mine] span').textContent=counts.mine||0
  alerts(notifications)
  $('#past-threads').innerHTML=filter==='deleted'?t('这里保留了主帖移除后的讨论，不计入公开总数。','These threads preserve replies after deletion and are excluded from public totals.'):
   counts.deleted?link(url('feedback',{filter:'deleted'}),t('查看保留回复的讨论','Threads with preserved replies')+' ('+counts.deleted+')'):''
  output.innerHTML=(rows.map(postHTML).join('')||'<p>'+t('暂无可显示的内容。','No entries in this view.')+'</p>')+
   (page>1?link(url('feedback',{...q,page:page-1}),t('上一页','Previous')):'')+(more?link(url('feedback',{...q,page:page+1}),t('下一页','Next')):'')
  if(ref){
   const target=output.querySelector('[data-id="'+ref+'"]')
   if(target)window.scrollBy(0,target.getBoundingClientRect().top-top)
  }else if(!loaded&&q.post&&/^\d+$/.test(q.focus||'')){
   output.querySelector('[data-id="'+q.focus+'"]')?.scrollIntoView({block:'center'})
  }
  loaded=true
 }
 async function refresh(anchor,background=false){
  const run=++listRequest
  try{
   const pending=unconfirmed
   const data=await retrieve(pending?.id)
   if(run!==listRequest||signal.aborted)return
   if(state.querySelector('button'))state.textContent=''
   if(pending){
    unconfirmed=null
    if(!data.owned||pending.op==='edit'&&(data.owned.edited_at||data.owned.pending_edit)){
     display(data,pending.anchor)
     reconcile(data.owned)
     return
    }
    feedback(t('已重新联网，修改尚未生效。','Back online. No change has taken effect.'))
   }
   if(background&&(busy||output.querySelector('form')||opener||dialog.open))alerts(data.notifications)
   else display(data,anchor)
  }catch{
   if(!signal.aborted&&!background){
    feedback(t('暂时无法载入留言。','Board unavailable.'))
    const retry=document.createElement('button')
    retry.type='button'
    retry.textContent=t('重新加载','Retry')
    retry.onclick=()=>{state.textContent='';refresh(anchor)}
    state.append(retry)
   }
  }
 }
 function closeMenu(restore=false){
  if(!opener)return
  menu.hidden=true
  opener.setAttribute('aria-expanded','false')
  if(restore)opener.focus({preventScroll:true})
  opener=null
 }
 function placeMenu(){
  if(!opener)return
  const pos=opener.getBoundingClientRect(),h=menu.offsetHeight
  const above=pos.bottom+h+12>innerHeight&&pos.top>innerHeight-pos.bottom
  menu.style.left=Math.max(8,Math.min(pos.right-menu.offsetWidth,innerWidth-menu.offsetWidth-8))+'px'
  menu.style.top=Math.max(8,Math.min(above?pos.top-h-4:pos.bottom+4,innerHeight-h-8))+'px'
 }
 function showMenu(button,x){
  const same=button===opener
  closeMenu()
  if(same)return
  opener=button
  const item=(op,symbol,label)=>action(op,x.id,icon(symbol)+label,'role="menuitem"')
  menu.innerHTML=(x.can_edit&&!x.pending_edit&&!x.edited_at?item('edit','edit',t('编辑','Edit')):'')+
   item('copy','copy',t('复制','Copy'))+item('delete','remove',t('删除','Delete'))
  button.setAttribute('aria-expanded','true')
  menu.hidden=false
  placeMenu()
  menu.firstElementChild.focus({preventScroll:true})
 }
 menu.onkeydown=e=>{
  const opts=[...menu.children],current=opts.indexOf(document.activeElement)
  if(['ArrowUp','ArrowDown','Home','End'].includes(e.key)){
   e.preventDefault()
   const n=e.key==='Home'?0:e.key==='End'?opts.length-1:(current+(e.key==='ArrowUp'?-1:1)+opts.length)%opts.length
   opts[n].focus({preventScroll:true})
  }else if(e.key==='Escape'||e.key==='Tab')closeMenu(true)
 }
 window.addEventListener('resize',placeMenu,{signal})
 window.addEventListener('scroll',placeMenu,{signal,passive:true})
 function outside(e){if(opener&&!menu.contains(e.target)&&!opener.contains(e.target))closeMenu()}
 document.addEventListener('click',outside,{capture:true,signal})
 document.addEventListener('focusin',outside,{signal})
 const removed=x=>x.type==='reply'?t('删除这条回复？','Delete this reply?'):x.type==='issue'?t('删除这个 Issue？','Delete this issue?'):t('删除这条留言？','Delete this message?')
 function confirmDelete(x,button){
  $('#own-question').textContent=removed(x)
  dialog.querySelector('p').textContent=(x.reply_count?t('该讨论有 '+x.reply_count+' 条回复。移除你的正文后，其他人的回复将继续保留。','There are '+x.reply_count+' replies. Others’ replies will be preserved. '):'')+
   t('删除后将无法自行恢复。','You cannot restore deleted content.')
  dialog.returnValue='cancel'
  dialog.onclose=()=>{
   if(signal.aborted)return
   if(dialog.returnValue==='delete')send({action:'delete_own',id:x.id},button)
   else button.focus({preventScroll:true})
  }
  dialog.showModal()
  dialog.querySelector('[value=cancel]').focus()
 }
 const normal=s=>s.trim().normalize('NFKC')
 function editor(x,button,edit){
  const box=button.closest('[data-id]'),body=box.querySelector(':scope > .post-text')
  if(output.querySelector('form')){
   output.querySelector('textarea').focus()
   feedback(t('请先完成或取消当前输入。','Finish the current draft first.'))
   return
  }
  const limit=edit&&x.type==='issue'?2000:1000
  const pane=document.createElement('form')
  pane.dataset[edit?'edit':'reply']=x.id
  pane.innerHTML='<textarea required rows="'+(edit?4:2)+'" aria-label="'+(edit?t('编辑正文','Edit content'):t('回复','Reply'))+'"></textarea>'+
   (edit?'<small class="once">'+t('每条内容仅可编辑一次，修改生效后将无法再次编辑。','One edit per post. Once published, your changes are final.')+'</small>':'')+
   '<div class="board-actions"><small></small>'+action('cancel-edit',x.id,t('取消','Cancel'))+
   '<button class="primary" type="submit">'+(edit?t('保存修改','Save changes'):t('发表回复','Send reply'))+'</button></div>'+
   '<div class="write-result" role="status"></div>'
  const entry=pane.querySelector('textarea'),save=pane.querySelector('[type=submit]')
  if(edit){
   body.hidden=true
   body.after(pane)
   entry.value=x.content
  }else box.querySelector('.actions').after(pane)
  pane.oninput=()=>{
   const raw=entry.value,n=Array.from(raw).length,unsafe=sensitiveLetter(raw)
   pane.querySelector('.board-actions small').textContent=n+' / '+limit+(unsafe?t(' · 请移除敏感信息',' · Sensitive text'):'')
   save.disabled=busy||n>limit||!normal(raw)||unsafe||edit&&normal(raw)===normal(x.content)
  }
  pane.oninput()
  pane.onsubmit=e=>{
   e.preventDefault()
   if(!save.disabled)send({action:edit?'edit':'reply',id:x.id,content:entry.value,...(edit?{}:{nickname:nick.value})},save)
  }
  function cancel(){
   if(busy)return
   body.hidden=false
   pane.remove()
   button.focus({preventScroll:true})
  }
  pane.querySelector('[data-board=cancel-edit]').onclick=cancel
  pane.onkeydown=e=>{if(e.key==='Escape')cancel()}
  entry.focus()
 }
 menu.onclick=async e=>{
  const button=e.target.closest('[data-board]'),anchor=opener
  if(!button||busy||!anchor)return
  const x=records.get(Number(button.dataset.post))
  closeMenu(true)
  if(button.dataset.board==='copy'){
   try{await navigator.clipboard.writeText(x.content);toast(t('正文已复制','Text copied'))}catch{toast(t('请手动复制正文','Please copy the text manually'))}
  }else if(output.querySelector('form'))feedback(t('请先完成或取消当前输入。','Finish the current draft first.'))
  else if(button.dataset.board==='edit')editor(x,anchor,true)
  else confirmDelete(x,anchor)
 }
 function reconcile(x){
  state.textContent=''
  if(!x)feedback(t('此内容已删除或不可用。','Content deleted or unavailable.'))
  else toast(x.pending_edit?t('修改待审核。','Edit in review.'):t('已有修改生效，请核对正文。','An edit has been saved. Check the current text.'),4200)
 }
 function failure(code){
  if(code===403)return t('验证失效或无权操作，请刷新核实。','Verification expired or permission denied. Please refresh.')
  if(code===409)return t('内容重复、已更改或已不可用。','Duplicate, changed or unavailable.')
  if(code===429)return t('操作频繁，请稍后再试。','Rate limited. Try again later.')
  if(code===400)return t('请检查输入内容和长度。','Check content and length.')
  return t('未能确认提交。请先联网核对，避免重复操作。','Result unknown. Reconnect to check before retrying.')
 }
 async function send(payload,control){
  if(busy||!proof)return
  const {action:op,id}=payload,anchor=control.closest('[data-id]'),pane=control.closest('form')
  const inline=pane?.querySelector('.write-result')
  const report=msg=>{
   toast('')
   feedback(msg)
   if(inline)inline.textContent=msg
  }
  if(output.querySelector('form')&&!inline){feedback(t('请先完成或取消当前输入。','Finish the current draft first.'));return}
  if(sensitiveLetter([payload.content,payload.nickname].join('\n'))){report(t('请移除敏感信息','Remove sensitive data'));return}
  busy=true;control.disabled=true;submit.disabled=true
  const entry=pane?.querySelector('textarea')
  if(entry)entry.readOnly=true
  listRequest++
  unconfirmed=null
  state.textContent=''
  if(inline)inline.textContent=''
  toast(t('正在验证…','Verifying…'))
  try{
   let challenge
   try{challenge=await verifyGuest(config)}
   catch{
    if(!signal.aborted)report(t('未完成人机验证，内容未发送。请重试验证。','Verification incomplete. Nothing was sent. Please try again.'))
    return
   }
   if(signal.aborted||!form.isConnected)return
   if(localStorage.getItem(visitorKey)!==proof){report(t('匿名身份已更改，请重新载入。','Visitor identity changed. Reload this page.'));return}
   toast(t('正在提交…','Submitting…'))
   const res=await fetch(api,{...options,method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({...payload,challenge}),signal:AbortSignal.timeout(15000)})
   if(!res.ok)throw res.status
   const saved=await res.json()
   if(signal.aborted)return
   if(op==='like'||op==='unlike'){
    if(op==='like')localStorage.setItem(likes(id),payload.proof)
    else localStorage.removeItem(likes(id))
   }else if(op==='delete_own')localStorage.removeItem(likes(id))
   else if(!id&&payload.content===area.value){area.value='';scratch.delete(key)}
   const review=saved.pending_edit||saved.visibility==='review'
   const success={
    message:t('留言已发表','Message posted'),issue:t('Issue 已提交','Issue submitted'),
    reply:t('回复已发表','Reply posted'),edit:t('修改已保存','Changes saved'),
    delete_own:t('已删除','Deleted'),like:t('已点赞','Liked'),unlike:t('已取消点赞','Like removed')
   }
   toast(review?t('已提交，等待审核','Submitted for review'):success[op],review?3600:2000)
   try{localStorage.setItem('pf-board-sync',String(Date.now()))}catch{}
   await refresh(anchor)
  }catch(code){
   if(signal.aborted)return
   if((op==='edit'||op==='delete_own')&&(code===409||!(Number(code)<500))){
    try{
     const current=await retrieve(id),x=current.owned
     if(signal.aborted)return
     if(!x||op==='edit'&&(x.edited_at||x.pending_edit)){
      display(current,anchor)
      reconcile(x)
      return
     }
    }catch{unconfirmed={op,id,anchor}}
   }
   if(!signal.aborted)report(failure(code))
  }finally{
   busy=false;control.disabled=false
   if(entry)entry.readOnly=false
   if(!signal.aborted){changed();if(inline&&pane.isConnected)pane.oninput()}
  }
 }
 form.onsubmit=e=>{e.preventDefault();if(!submit.disabled)send({...draft(),action:kind},submit)}
 output.onclick=async e=>{
  const b=e.target.closest('[data-board]'),time=e.target.closest('[data-edited]')
  if(time)toast(time.title)
  if(!b||busy)return
  const id=Number(b.dataset.post),kind=b.dataset.board
  if(kind==='share'){
   try{await navigator.clipboard.writeText(new URL(thread(id),location.href).href);b.textContent=t('已复制','Copied')}catch{b.textContent=t('请复制详情地址','Copy the detail URL')}
  }else if(kind==='like'){
   const vote=localStorage.getItem(likes(id))
   await send({action:vote?'unlike':'like',id,proof:vote||crypto.randomUUID()},b)
  }else if(kind==='reply')editor(records.get(id),b,false)
  else if(kind==='menu')showMenu(b,records.get(id))
 }
 let lastCheck=Date.now()
 function update(){
  if(busy||document.visibilityState!=='visible')return
  lastCheck=Date.now()
  refresh(null,true)
 }
 window.addEventListener('focus',()=>{if(Date.now()-lastCheck>5000)update()},{signal})
 window.addEventListener('online',update,{signal})
 window.addEventListener('storage',e=>{
  if(e.key===visitorKey||!e.key)render()
  else if(e.key==='pf-board-sync')update()
 },{signal})
 document.addEventListener('visibilitychange',update,{signal})
 await refresh()
}
function aux(){
 if(route==='mail')return head(t('邮件订阅','Subscribe'))+'<section class="detail"><p>'+t('邮件服务尚未启用，本站不收集邮箱。用 RSS 阅读器订阅 PaperFathom 今日日报即可获得更新。','Email is unavailable. Subscribe to the daily bulletin with an RSS reader.')+'</p>'+link(root+'rss.xml',icon('rss')+' '+new URL(root+'rss.xml',location.href).href)+'</section>'
 if(route==='feedback')return board()
 const quality=db.meta.quality
 const scope=quality?'<section><h2>'+t('论文质量监测','Screening coverage')+'</h2><p>'+esc(quality.version)+' · '+t('累计候选 ','Candidates ')+quality.total+t(' · 正式收录 ',' · Indexed ')+quality.indexed+t(' · 语义复评 ',' · Screened ')+quality.reviewed+t(' · 独立复核 ',' · Second opinion ')+(quality.secondary||0)+'</p><p>'+t('按来源列出正式收录与候选数量。跨来源论文可重复出现。','Indexed / candidates. Source counts overlap.')+'</p><div class="pills">'+Object.entries(quality.sources).map(([k,[n,a]])=>link(url('papers',{src:k}),esc(db.sources[k]||k)+' · '+a+' / '+n)).join('')+'</div></section>':''
 const c=db.meta.coverage
 const details=c?'<p>'+[
  [t('预印本待补查','Preprint windows'),c.preprint_windows],[t('会议目录未完成','Pending directories'),c.directories_pending],
  [t('核心检索中的期刊窗口','Journal windows within core'),c.journal_windows],[t('异常新闻来源','Feed issues'),c.failed_news],
  [t('其中财经渠道','Of which financial'),c.failed_markets],[t('缺少合格导读','Missing briefs'),c.missing_briefs],
  [t('有材料待复核','Evidence awaiting review'),c.review_pending],[t('24 小时采样缺口','Missing hourly samples'),c.missing_hours]
 ].map(([label,n])=>label+' '+esc(n??'—')).join(' · ')+'</p>':''
 const ref=db.meta.health.crossref_links
 const expansion=ref?'<p><b>'+t('Crossref 引用补查','Crossref reference checks')+'</b> · '+stamp(ref.checked_at)+
  t(' · 匹配种子 ',' · Matched seeds ')+esc(ref.matched_seeds??'—')+' / '+esc(ref.seeds??'—')+
  t(' · 参考线索 ',' · Reference DOIs ')+esc(ref.references??'—')+t(' · 新候选 ',' · New candidates ')+esc(ref.added??'—')+
  t(' · 待补查 ',' · Pending ')+esc(ref.gaps??'—')+'</p>':''
 return head(t('致谢与数据说明','Credits & coverage'),db.version)+taskHealth()+scope+'<section class="detail"><h2>'+t('来源运行状态','Source health')+'</h2><p>'+t('题录日期范围 ','Record dates ')+esc(papers.filter(x=>x.date).at(-1)?.date)+' — '+esc(papers[0]?.date)+'</p><p>'+stamp(db.meta.stamp)+' UTC+8 · '+db.meta.gaps+t(' 个核心检索待补查窗口',' pending core windows')+'</p>'+details+Object.keys(db.sources).map(k=>[k,db.meta.health[k]||{kept:0,returned:0,statuses:{pending:1}}]).map(([k,v])=>{
 const states={normal:'正常',unchanged:'正常 · 无新增',empty:'零结果',partial:'部分完成',delayed:'延迟补查',unavailable:'暂不可用',throttled:'限流',parse:'解析异常',configuration:'配置异常',prolonged:'持续失败',review:'待复核'}
 const f=db.meta.freshness?.[k],status=f?.state||v.state
 const state=v.hold==='metadata_permission'?t('授权待核 · 采集已暂停','Paused pending metadata permission'):t(({...states,stale:'内容较旧',incomplete:'覆盖不完整',check_query:'持续空结果',unknown:'状态待核实'})[status]||status||'—',status||'—')
 return '<p><b>'+esc(db.sources[k])+'</b>　'+esc(state)+' · '+stamp(v.checked_at)+' · '+v.kept+' / '+v.returned+
 (v.directory_revision?'<br>'+t('已核对 / 候选 / 目录 ','Matched / candidates / directory ')+v.matched_entries+' / '+v.candidate_entries+' / '+v.directory_entries+t(' · 正式收录 ',' · Indexed ')+esc(v.indexed_entries??0)+t(' · 待处理 ',' · Remaining ')+v.remaining_entries:'')+
 (f?'<br>'+t('源端最新 ','Feed ')+esc(f.content||'—')+t(' · 入选最新 ',' · Selected ')+esc(f.selected||'—')+t(' · 24 小时 / 7 日新增 ',' · Added 24h / 7d ')+f.day+' / '+f.week:'')+
 (v.state?'<br>'+t('上次成功 ','Last success ')+(v.last_success?stamp(v.last_success):'—')+t(' · 新增 / 更新 ',' · Added / updated ')+v.added+' / '+v.changed+t(' · 请求 ',' · Requests ')+v.requests+t(' · 连续失败 ',' · Failure streak ')+v.failures+t(' · 待补查 ',' · Pending ')+v.gaps+' '+esc(Object.keys(v.errors).join(', '))+(v.next_retry?t(' · 建议重试 ',' · Retry after ')+stamp(v.next_retry):''):'')+(v.quarantined?t(' · 隔离 ',' · Quarantined ')+v.quarantined:'')+'</p>'
 }).join('')+expansion+'<p>'+t('按来源列出最近检查时间（UTC+8）、去重前保留数 / 返回数。检索有分页预算，未覆盖全部研究。','Last check (UTC+8) and kept / returned before deduplication. Coverage is sampled.')+'</p><h2>'+t('证据边界','Evidence')+'</h2><p>'+t('题录 E0、摘要 E1 均不打学术分，U 表示未评价。规则提示与 AI 内容分开标注。模型只处理公开题名、逐篇核准的摘要和获准评阅的正文。浏览和收藏不会调用模型。新闻关注度独立计算。','E0 metadata and E1 abstract records are ungraded (U). AI briefs name their evidence. Browsing never triggers inference. News attention is independent.')+'</p><h2>'+t('致谢','Credits')+'</h2><p>'+['KKKKhazix/AIHOT','ChunXiaostudy/AI4Health-Hub','wuyoscar/AISafetyHot'].map(k=>link('https://github.com/'+k,k)).join(' · ')+'</p><p>'+t('PaperFathom 独立设计与实现。原创代码采用 MIT 许可，论文、报道及资源权利归原权利人。','Independent MIT-licensed code. Sources retain their respective rights.')+'</p></section>'
}
function mainMarkup(){
 return route==='home'?home():route==='events'?id?eventView(news.find(x=>hasEvent(x,id))):headlines():route==='news'&&!id&&!q.q&&!q.category&&!q.metric&&(!q.mode||q.mode==='hot')?headlines():route==='daily'?dailyLinks()+daily():id&&map[id]?.items?pulseDetail(map[id]):route==='trending'?trending():id?(route==='news'&&map[id]?.event?link(eventUrl(map[id]),t('事件详情与时间线','Event timeline'),'primary'):'')+detail(map[id]):Object.hasOwn(sub(),route)?aux():list()
}
function configureRoute(){
 let [page,entry,num]=doc.split('/')
 route=page||'home';id=entry==='page'?undefined:entry;q=Object.fromEntries(new URLSearchParams(location.search));if(num&&!q.page)q.page=num
 if(route==='papers'&&entry&&['latest','preprints','conferences','journals','explore'].includes(entry)){
  q.mode=entry==='explore'?'matrix':entry
  id=undefined
 }
}
let hydrating=false
function render(){
 boardEvents?.abort()
 feedSession?.abort();feedSession=null
 configureRoute()
 document.body.classList.remove('open')
 document.body.classList.toggle('compact',!!prefs.compact)
 chrome()
 if(paperNav)selectPaperTab()
 if(db.collections?.[doc]){
  id=undefined
  const g=db.collections[doc]
  $('main h1').textContent=t(g.zh,g.en)
  $('main h1').insertAdjacentHTML('beforeend',save({id:'shelf-'+doc.replaceAll('/','~')}))
  document.body.classList.remove('prebuilt');document.body.dataset.ready='true'
  return
 }
 if(!hydrating){
 $('main').dataset.language=en()?'en':'zh'
 const content=mainMarkup()
 if(paperNav){
  $('#failure')?.remove()
  while(paperNav.nextSibling)paperNav.nextSibling.remove()
  paperNav.insertAdjacentHTML('afterend',content)
 }else $('main').innerHTML=content
 }
 document.body.classList.remove('prebuilt');document.body.dataset.ready='true'
 let key=route==='daily'?id||db.issues[0]?.day:id
 if(key&&Object.hasOwn(map,key)){
  key=map[key].id
  prefs.recent=[key,...prefs.recent.filter(k=>k!==key)].slice(0,150);persist()
 }
 fitOutlets()
 if($('#letter'))bindBoard()
 if(route==='events'&&id){
  const currentEvent=news.find(x=>hasEvent(x,id))
  if(currentEvent&&watchKey(currentEvent))recordWatch(currentEvent)
 }
 if(route==='home')homeFollowing()
 const flash=$('#flash-filters')
 if(flash){
  bindFeed()
  const input=flash.elements.q,clear=flash.querySelector('.clear-query')
  input.oninput=()=>{clear.hidden=!input.value}
  clear.onclick=()=>{input.value='';input.oninput();if(q.q)navigate(feedURL({q:''}));$('#flash-filters input')?.focus()}
  flash.onsubmit=e=>{e.preventDefault();navigate(feedURL({q:input.value.trim()}))}
 }
 if($('#issue-date'))$('#issue-date').onchange=e=>{if(e.target.value)navigate(url('daily/'+e.target.value))}
 if($('#stream-date'))$('#stream-date').onchange=e=>{
  if(isoDate(e.target.value)&&e.target.value<=day())navigate(paperURL({...q,on:e.target.value,page:1}))
 }
 if($('#period'))$('#period').onsubmit=e=>{
  e.preventDefault()
  const p={...q,...Object.fromEntries(new FormData(e.target))}
  delete p.recent;delete p.page
  navigate(url('papers',p))
 }
 if($('#filters')){
  const details=$('#filters details')
  if(details){
   details.ontoggle=()=>restoreChoices(details)
   if(details.open)restoreChoices(details)
  }
  $('#filters').onsubmit=e=>{
   e.preventDefault()
   let params=Object.fromEntries([...new FormData(e.target)].filter(([,v])=>v))
   if(q.mode)params.mode=q.mode
   if(route==='trending'&&q.hours)params.hours=q.hours
   for(const k of ['on','change','group','edition','recent','after','before','issue','metric','since','keyword','series','collection','shelf','pair','left','right','field','value','basis','start','end','bucket','stat'])if(q[k])params[k]=q[k]
   navigate(route==='papers'?paperURL(params):url(route,params))
  }
  $('#filters').onchange=e=>{if(e.target.tagName==='SELECT'||e.target.type==='date')$('#filters').requestSubmit()}
 }
}
function download(name,text){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));a.download=name;a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
document.addEventListener('click',async e=>{
 let b=e.target.closest('[data-act]');if(!b)return
 let {act,key}=b.dataset,x=map?.[key]
 if(act==='anchor'){document.getElementById(key)?.scrollIntoView();return}
 if(act==='retry'){loadRoute(true);return}
 if(!db)return
 if(activePage&&db===activePage.packet.lite&&['display','interest','import','batch'].includes(act)){
  await loadRoute(true)
  if($('#failure')||!db||db===activePage?.packet.lite)return
  b=document.querySelector('[data-act="'+act+'"]')||b
 }
 if(act==='interest'){prefs.interests=prefs.interests.includes(key)?prefs.interests.filter(k=>k!==key):[...prefs.interests,key];persist();render();$('.interests').open=true;return}
 if(act==='density'){
  prefs.compact=!prefs.compact;persist()
  document.body.classList.toggle('compact',!!prefs.compact)
  if(db===activePage?.packet.lite)await loadRoute(true)
  else render()
  return
 }
 if(act==='copy'){
  try{await navigator.clipboard.writeText([x.authors?.join(', '),x.title,x.venue,x.date,x.doi?'https://doi.org/'+x.doi:x.url].filter(Boolean).join('. '));toast(t('引用已复制','Citation copied'))}catch{toast(t('请使用引用导出','Use citation export'))}
  return
 }
 if(act==='jump'){document.getElementById('part-'+key)?.scrollIntoView();return}
 if(act==='menu'){
  if(history.state?.drawer)history.back()
  else{history.pushState({drawer:true},'',location.href);document.body.classList.add('open');$('aside nav a').focus()}
  return
 }
 if(act==='display'){prefs.list=!prefs.list;persist();render();return}
 if(act==='dismiss'){history.back();return}
 if(['guide','pdf','intensive'].includes(act)){pdfPane(map[history.state.reading],act==='pdf',act==='intensive');return}
 if(act==='move'){openPaper(x,'replace');return}
 if(act==='quick'||act==='analysis'){previewNews(x,act==='analysis');return}
 if(act==='watch'){
  recordWatch(x,!watchKey(x))
  if(q.mode==='watch'&&!activeEvent){render();return}
  const owner=b.parentElement;b.outerHTML=watchButton(x)
  owner.querySelector('[data-act=watch]')?.focus({preventScroll:true});return
 }
 if(act==='resume-feed'){resumeFeed();return}
 if(act==='expand-brief'){
  const open=b.previousElementSibling.classList.toggle('expanded')
  b.setAttribute('aria-expanded',String(open))
  b.innerHTML=(open?t('收起摘要','Show less'):t('展开摘要','Show more'))+icon('expand')
  return
 }
 if(act==='load-flashes'){await refreshFlashes(b);return}
 if(act==='back'){if(history.state?.from)history.back();else navigate(url(route));return}
 if(act==='share'||act==='doi'){
  try{await navigator.clipboard.writeText(act==='doi'?x.doi:x?new URL(x.event&&x.kind==='news'?eventUrl(x):path(x),location.href).href:route==='daily'&&(!id||id==='archive')&&db.issues.length&&!id?new URL(url('daily/'+db.issues[0].day),location.href).href:id?new URL(location.pathname,location.href).href:location.href);toast(t('已复制','Copied'))}catch{toast(t('无法访问剪贴板','Clipboard unavailable'))}
  return
 }
 if(act==='bib'||act==='ris'){
  let year=x.date.slice(0,4)
  if(act==='bib')download(key+'.bib','@misc{'+key+',\n'+Object.entries({title:x.title,author:x.authors.join(' and '),year,doi:x.doi,url:x.url}).filter(([,v])=>v).map(([k,v])=>'  '+k+' = {'+v.replace(/[{}]/g,'')+'}').join(',\n')+'\n}')
  else download(key+'.ris',['TY  - GEN','TI  - '+x.title,...x.authors.map(a=>'AU  - '+a),year&&'PY  - '+year,x.doi&&'DO  - '+x.doi,'UR  - '+x.url,'ER  - '].filter(Boolean).join('\r\n'))
  return
 }
 if(act==='md')return download(key+'.md',window.md)
 if(act==='export')return download('paperfathom.json',JSON.stringify(prefs))
 if(act==='import'){
  $('#file').onchange=async e=>{
   try{
    const file=e.target.files[0];if(file.size>2000000)throw Error()
    let data=JSON.parse(await file.text())
    if(!data||typeof data!=='object'||Array.isArray(data)||!['saved','recent','read','queue'].every(k=>data[k]===undefined||Array.isArray(data[k])))throw Error()
    if(!confirm(t('合并到此浏览器？','Merge into this browser?')))return
    for(const k of ['saved','recent','read','queue'])prefs[k]=[...new Set([...prefs[k],...(data[k]||[]).map(v=>primary(v)).filter(v=>typeof v==='string'&&/^[\w.~-]{2,200}$/.test(v)).map(v=>map[v]?.reports?.[0]||map[v]?.id||v)])]
    prefs.watch={...validWatch(data.watch),...prefs.watch}
    if(Array.isArray(data.interests))prefs.interests=[...new Set([...prefs.interests,...data.interests.filter(v=>Object.hasOwn(axes,v)||Object.hasOwn(db.topics,v))])]
    for(const [day,pos] of Object.entries(data.progress||{}))if(/^\d{4}-\d{2}-\d{2}$/.test(day)&&Number.isFinite(pos))prefs.progress[day]=Math.max(0,Math.min(1,pos))
    persist()
    if(doc==='saved')await loadRoute(true)
    else render()
   }catch{toast(t('导入失败','Import failed'))}
  }
  $('#file').click();return
 }
 if(act==='queue')prefs.queue=prefs.queue.includes(key)?prefs.queue.filter(k=>k!==key):[key,...prefs.queue]
 if(act==='batch')prefs.read=[...new Set([...prefs.read,...last.map(x=>x.id)])]
 if(act==='pause')prefs.pause=!prefs.pause
 if(act==='theme')prefs.theme={system:'sun',sun:'moon',moon:'system'}[prefs.theme]
 if(act==='lang')prefs.lang=t('en','zh')
 if(act==='read'||act==='save'){
  if(act==='read'&&!prefs.read.includes(key))prefs.queue=prefs.queue.filter(k=>k!==key)
  let k=act==='read'?'read':'saved'
  prefs[k]=prefs[k].includes(key)?prefs[k].filter(x=>x!==key):[key,...prefs[k]]
 }
 persist()
 if(act==='pause'||act==='theme'){chrome();return}
 if(act==='lang'&&db===activePage?.packet.lite){
  if(acceptsSnapshot()){mount(activePage);await loadRoute()}
  else await loadRoute(true)
  return
 }
 if(preview||b.closest('.event-reader')||activePage&&db===activePage.packet.lite&&['save','read','queue'].includes(act)){
  if(act==='queue'||act==='read'||act==='save'){
   for(const btn of document.querySelectorAll('[data-act="'+act+'"][data-key="'+CSS.escape(key)+'"]')){
    if(act==='save')btn.outerHTML=save(x)
    if(act==='queue')btn.textContent=prefs.queue.includes(key)?t('移出待读','Unqueue'):t('待读','Later')
    if(act==='read')btn.textContent=prefs.read.includes(key)?t('已读','Read'):t('标为已读','Mark read')
   }
  }
  return
 }
 render()
})
document.addEventListener('keydown',e=>{
 if(preview){readerKeys(e);return}
 if(e.target.matches('input,select,textarea,[contenteditable],option')||e.ctrlKey||e.metaKey||e.altKey||$('dialog[open]'))return
 if((route==='news'||route==='trending')&&!id){
  const rows=[...document.querySelectorAll('.story,.signal')],n=rows.findIndex(y=>y.contains(document.activeElement))
  if(rows.length&&['j','k'].includes(e.key.toLowerCase())){
   const r=rows[Math.min(rows.length-1,Math.max(0,n+(e.key.toLowerCase()==='j'?1:-1)))];r.tabIndex=0;r.focus();r.scrollIntoView({block:'center'})
  }
  if(n>=0&&e.target===rows[n]&&e.key==='Enter')rows[n].querySelector('h3 a')?.click()
  if(n>=0&&e.key.toLowerCase()==='x')rows[n].querySelector('[data-act=quick],summary')?.click()
 }
 if(e.key==='Escape'&&history.state?.drawer)history.back()
 if(e.key==='/'&&!e.target.matches('input,select,textarea')){e.preventDefault();$('#find input')?.focus()}
})
history.scrollRestoration='manual'
let current=address()
window.addEventListener('scroll',()=>{
 if(current!==address()||!db)return
 const progress=$('progress')
 if(progress){
  const ratio=scrollY/Math.max(1,document.documentElement.scrollHeight-innerHeight)
  progress.value=100*ratio
  const key=id||db.issues[0]?.day
  if(key&&Math.abs((prefs.progress[key]||0)-ratio)>.005){prefs.progress[key]=ratio;persist()}
 }
 try{sessionStorage.setItem('scroll'+current,String(scrollY))}catch{}
},{passive:true})
function show(){
 if(doc==='feedback'){
  const target=new URL(location.href)
  if(target.searchParams.has('status')){
   target.searchParams.delete('status')
   history.replaceState(history.state,'',target)
  }
 }
 const target=new URL(location.href),p=target.searchParams
 let anchor
 if(doc==='trending'&&!p.has('platform')&&!p.has('type')&&['','live','timeline','priority','attention'].includes(p.get('mode')||'')){
  for(const key of ['hours','channel','outlet','on','order','source','date','category'])p.delete(key)
  if(p.has('bucket')){
   const age=Date.parse(db.meta.stamp)-Number(p.get('bucket'))
   if(!(age>=HOUR&&age<=24*HOUR&&age%HOUR===0))p.delete('bucket')
  }
  if(p.has('resume'))anchor=resolvePosition(p)
  if(p.has('topic')){if(!p.has('q'))p.set('q',p.get('topic'));p.delete('topic')}
  if(p.has('desk')){const d=sectionOf(p.get('desk'));if(d)p.set('desk',d);else p.delete('desk')}
 }
 if(doc==='news'&&(!p.has('mode')||p.get('mode')==='hot')&&!p.has('metric'))p.delete('hours')
 if(target.href!==location.href)history.replaceState(history.state,'',target)
 current=address()
 render()
 bindGraph()
 if(anchor){
  const target=[...document.querySelectorAll('.newsfeed .story')].find(card=>card.dataset.event===anchor.event)
  if(target){
   target.focus({preventScroll:true})
   target.scrollIntoView({block:'center'})
   if(anchor.hint)toast(anchor.hint)
   return
  }
 }
 try{
   const pos=sessionStorage.getItem('scroll'+current),ratio=prefs.progress[id||db.issues[0]?.day]
   if(location.hash&&document.getElementById(location.hash.slice(1))){document.getElementById(location.hash.slice(1)).scrollIntoView();return}
   scrollTo(0,Number(pos)||(route==='daily'&&ratio?ratio*Math.max(0,document.documentElement.scrollHeight-innerHeight):0))
 }catch{scrollTo(0,0)}
}
// The document is the navigation payload. It remains a standalone page on any failure.
const fastSections=new Set(['','daily','daily/archive','news','trending','papers','papers/latest','papers/preprints',
 'papers/conferences','papers/journals','papers/explore','code','saved','thanks','mail'])
const pages=new Map(),pending=new Map(),records=new Map(),readingNow=new Map()
const lifetime=180000
let transition=0,flight,hover,hoverTimer,activePage,revision,headerKey
const keyFor=u=>u.pathname.slice(root.length).replace(/\/$/,'')
const canSwap=u=>fastSections.has(doc)&&fastSections.has(keyFor(u))&&u.pathname.endsWith('/')&&!!activePage&&!preview&&!activeEvent
const seo='title,link[rel="canonical"],meta[name="description"],meta[name="robots"],meta[property^="og:"],meta[name^="twitter:"],script[type="application/ld+json"]'
function retain(cache,key,value,limit){
 cache.delete(key)
 cache.set(key,value)
 while(cache.size>limit)cache.delete(cache.keys().next().value)
 return value
}
function readJSON(url){
 const hashed=/^\.\/records\/[\w-]+-[0-9a-f]{16}\.json$/.test(url)
 const mutable=!hashed&&!url.startsWith('./chunks/')
 const key=hashed?url:revision+':'+url
 if(!mutable&&records.has(key))return Promise.resolve(retain(records,key,records.get(key),24))
 if(readingNow.has(key))return readingNow.get(key)
 const result=fetch(new URL(url,location.origin+root),{cache:hashed?'force-cache':'no-cache'}).then(async r=>{
  if(!r.ok)throw Error('catalog')
  const data=await r.json()
  if(!mutable)retain(records,key,data,24)
  return data
 }).finally(()=>readingNow.delete(key))
 readingNow.set(key,result)
 return result
}
function capture(source,key){
 const packet=source===document&&window.initialView?.packet||JSON.parse(source.querySelector('#snapshot').textContent)
 const style=source.querySelector('link[rel=stylesheet]')?.getAttribute('href')?.split('?')[1]
 if(style!==$('link[rel=stylesheet]')?.getAttribute('href')?.split('?')[1]||packet.lite.schema!==1||source.body.dataset.route!==key||!packet.lite?.revision||source.querySelector('script[defer]')?.getAttribute('src')?.split('?')[1]!==appHash)throw Error('document mismatch')
 const main=source.querySelector('main')
 if(source===document&&window.initialView?.original){
  const saved=window.initialView.original
  delete window.initialView
  return {packet,time:Date.now(),key,main:compactFilters(saved),nodes:[...source.head.querySelectorAll(seo)].map(n=>n.cloneNode(true))}
 }
 const nodes=[...source.head.querySelectorAll(seo)]
 return {packet,time:Date.now(),key,main:compactFilters(document.importNode(main,true)),nodes:nodes.map(n=>document.importNode(n,true))}
}
const appHash=document.currentScript.src.split('?')[1]
// Revalidate visible, unfiltered entry pages without interrupting readers or forms.
async function checkEdition(){
 if(!activePage||document.hidden||flight||preview||activeEvent||location.search||
    ['feedback','saved','mail','trending'].includes(doc)||Date.now()-activePage.time<lifetime)return
 const before=activePage
 try{
  const page=await fetchView(doc,'low')
  if(activePage!==before||flight||preview||activeEvent||location.search)return
  if(page.packet.lite.revision!==revision){
   if(Date.parse(page.packet.lite.meta.stamp)<Date.parse(db.meta.stamp))return
   remember()
   await visit(new URL(location.href),true)
  }else activePage.time=page.time
 }catch{/* Stay readable offline. */}
}
if(typeof setInterval==='function'){
 setInterval(checkEdition,lifetime)
 document.addEventListener('visibilitychange',checkEdition)
}
function fetchView(key,priority='auto'){
 const hit=pages.get(key)
 if(hit&&Date.now()-hit.time<lifetime)return Promise.resolve(retain(pages,key,hit,16))
 const current=pending.get(key)
 if(current&&!current.controller.signal.aborted)return current.promise
 const controller=new AbortController()
 const path=root+(key?key+'/':'')
 const promise=fetch(path,{signal:controller.signal,priority,cache:'no-cache'}).then(async response=>{
  if(!response.ok||response.redirected)throw Error('document unavailable')
  const page=capture(new DOMParser().parseFromString(await response.text(),'text/html'),key)
  if(controller.signal.aborted)throw Error('cancelled')
  return retain(pages,key,page,16)
 }).finally(()=>{if(pending.get(key)?.controller===controller)pending.delete(key)})
 pending.set(key,{controller,promise})
 return promise
}
function pinChrome(){
 for(const node of document.querySelectorAll('aside a[href],header a[href],head link[href],[data-paper-tab]'))node.href=node.href
 for(const img of document.querySelectorAll('aside img,header img'))img.src=img.src
}
function mount(page){
 doc=document.body.dataset.route=page.key
 document.head.querySelectorAll(seo).forEach(n=>n.remove())
 for(const node of page.nodes)document.head.append(node.cloneNode(true))
 const main=$('main'),next=page.main.cloneNode(true),tabs=next.querySelector('[data-paper-nav]')
 if(tabs&&paperNav)tabs.replaceWith(paperNav)
 else if(tabs){
  paperNav=tabs
  paperTabs=new Map([...tabs.children].map(a=>[a.dataset.paperTab,a]))
 }else{paperNav=null;paperTabs.clear()}
 // Daily articles are narrower. Mount the destination at its final width in one step.
 main.replaceWith(next)
 if(paperNav)for(const t of paperTabs.values())t.href=t.href
 activePage=page
}
function cancelVisit(){
 transition++;generation++
 if(flight)pending.get(flight.key)?.controller.abort()
 if(flight&&db)document.body.dataset.ready='true'
 flight=null
 document.body.removeAttribute('aria-busy')
}
async function visit(dest,pop=false,replace=false){
 const key=keyFor(dest)
 if(flight?.href===dest.href&&!pop)return
 if(flight&&flight.key!==key)pending.get(flight.key)?.controller.abort()
 const serial=++transition
 generation++
 flight={key,href:dest.href}
 delete document.body.dataset.ready
 document.body.setAttribute('aria-busy','true')
 try{
  const page=await fetchView(key)
  if(serial!==transition)return
  if(page.packet.lite.revision!==revision||page.packet.lite.version!==db.version){
   if(Date.parse(page.packet.lite.meta.stamp)<Date.parse(db.meta.stamp))throw Error('stale route')
   pages.clear()
   retain(pages,key,page,16)
   shell=null;indexRequest=null
  }
  if(preview)dismiss()
  if(activeEvent)closeEvent()
  if(!pop){
   remember()
   history[replace?'replaceState':'pushState']({from:current},'',dest)
  }
  stripObserver?.disconnect()
  mount(page)
  await loadRoute()
  if(serial===transition)$('main').focus({preventScroll:true})
 }catch{
  if(serial===transition){if(pop)location.reload();else location.assign(dest)}
 }finally{
  if(serial===transition){flight=null;document.body.removeAttribute('aria-busy')}
 }
}
function stopHint(){
 clearTimeout(hoverTimer)
 if(hover&&flight?.key!==hover.key)pending.get(hover.key)?.controller.abort()
 hover=null
}
document.addEventListener('pointerover',event=>{
 if(event.pointerType!=='mouse'||!db||document.hidden)return
 const link=event.target.closest('aside a,[data-paper-tab],.story [data-act=quick],.story [data-act=analysis]')
 if(link===hover?.link)return
 stopHint()
 const c=navigator.connection
 if(!link||c?.saveData||c?.downlink<1.5||/2g|3g/.test(c?.effectiveType))return
 if(!link.href){
  const x=map[link.dataset.key]
  if(x?.event){
   hover={link}
   hoverTimer=setTimeout(()=>readJSON('./chunks/'+x.event+'.json').catch(()=>{}),220)
  }
  return
 }
 const u=new URL(link.href),key=keyFor(u)
 if(u.origin!==location.origin||!u.pathname.startsWith(root)||key===doc||!canSwap(u)||flight||pending.size)return
 hover={key,link}
 hoverTimer=setTimeout(()=>fetchView(key,'low').catch(()=>{}),140)
})
document.addEventListener('pointerout',e=>{if(hover&&!hover.link.contains(e.relatedTarget))stopHint()})

let shell,generation=0
const cleanTitle=s=>s.replaceAll('&lt;','<').replaceAll('&gt;','>').replace(/<\/?(?:scp|sub|sup|i|b)>/gi,'')
function install(data){
 db=data
 for(const r of db.rows)r.title=r.display_title||cleanTitle(r.title)
 db.rows.sort((a,b)=>b.date.localeCompare(a.date)||Number(!!b.focus)-Number(!!a.focus))
 papers=db.rows.filter(x=>x.kind==='paper')
 news=db.rows.filter(x=>x.kind==='news'&&(!x.reports||x.id===x.reports[0]))
 code=[...new Map(papers.filter(x=>x.repository).map(x=>[x.repository,{...x,kind:'resource',paper:x,pdf:null,doi:null,pmid:null,arxiv_id:null,grade:null,status:null,venue:null,published_at:x.repo_info?.created,id:'code-'+x.id,title:x.repository.split('/').slice(-2).join('/'),url:x.repository}])).values()]
 const cards=new Map()
 for(const x of papers)for(const r of x.cards||[]){
  const key='hf-'+r.kind+'-'+r.url.split('/').slice(-2).map(encodeURIComponent).join('~')
  if(!cards.has(key))cards.set(key,{...x,kind:'resource',id:key,paper:x,title:r.url.split('/').slice(-2).join('/'),url:r.url,hub:r,repository:null,pdf:null,doi:null,pmid:null,arxiv_id:null,grade:null,status:null,venue:null,repo_info:null,published_at:null})
 }
 code.push(...cards.values())
 for(const x of code)x.added=db.meta.resource_dates?.[db.resources[x.url]]||''
 papers=papers.filter(x=>x.level>=2)
 all=[...papers,...db.rows.filter(x=>x.kind==='news'),...code]
 map=Object.fromEntries([...db.rows,...code].map(x=>[x.id,x]))
 for(const item of code)map[db.resources[item.url]]=item
 for(const x of db.pulse.events){
  Object.assign(x,{sources:x.platforms,topics:[],directions:x.axes.filter(k=>k[0]==='A'),domains:x.axes.filter(k=>k[0]==='B'),added:new Date(Date.parse(x.first)+28800000).toISOString().slice(0,10),brief:[x.items[0].description,...x.tags.map(interestText)].join(' ')})
  map[x.id]=x
  all.push(x)
  if(x.rid&&!Object.hasOwn(map,x.rid)){
   const item={...x,id:x.rid,event:x.id,kind:'resource',hub:{kind:x.items[0].kind==='repo'?'code':x.items[0].kind,license:x.items[0].license}}
   code.push(item);map[item.id]=item
  }
 }
 for(const [key,g] of Object.entries(db.collections||{})){
  const k='shelf-'+key.replaceAll('/','~')
  map[k]={kind:'shelf',id:k,target:root+key+'/',title:t(g.zh,g.en),sources:[],topics:[],directions:[],domains:[],date:''}
 }
 for(const k of [...Object.keys(db.topics),...Object.keys(axes)]){
  map[k]={kind:'shelf',id:k,target:url('papers',{[k[0]]:k}),title:db.topics[k]||label(k),sources:[],topics:[],directions:[],domains:[],date:''}
 }
 for(const [old,slug] of Object.entries(db.resourceAliases))if(map[slug])map[old]=map[slug]
 for(const k of ['saved','queue','read','recent']){
  prefs[k]=[...new Set(prefs[k].filter(v=>typeof v==='string').map(v=>{const key=primary(v);return Object.hasOwn(map,key)?map[key].id:key}))]
 }
 // Preserve importable stale IDs until the public catalog can resolve them.
 for(const i of db.issues)map[i.day]={kind:'daily',id:i.day,title:issueTitle(i),sources:[],topics:[],directions:[],domains:[],date:i.day}
}
let indexRequest
// Resolve only the paper pages needed by the active personal view. Old
// published indexes still support the full lookup for resources and topics.
async function personalIndex(start,mode){
 const reading=()=>readIndex(start)
 const empty={issues:start.issues||[],news:[],pulse:{events:[]},directory:{}}
 if(mode==='watch')return {pages:[],data:Object.keys(prefs.watch).length?reading():empty}
 const follow=mode==='follow'
 const ids=(mode==='recent'?prefs.recent:mode==='queue'?prefs.queue:prefs.saved)
  .filter(k=>typeof k==='string').map(k=>primary(k,start.paperAliases))
 if(!ids.length)return {pages:[],data:empty}
 const needsNews=!follow&&ids.some(k=>!k.startsWith('paper-')&&!isoDate(k)&&!k.startsWith('shelf-')&&!Object.hasOwn(start.topics,k)&&!Object.hasOwn(axes,k))
 const needsPapers=follow||ids.some(k=>k.startsWith('paper-')||/^(?:code-|hf-|r-)/.test(k))
 if(!needsPapers)return {pages:[],data:needsNews?reading():readJSON(start.library)}
 const [library,news]=await Promise.all([readJSON(start.library),needsNews?reading():null])
 const data=news||library
 const pages=new Set()
 for(const id of ids){
  let matches
  if(follow){
   if(!library.topicPages)return {pages:start.search,data}
   matches=Object.hasOwn(library.topicPages,id)?library.topicPages[id]:[]
  }else if(id.startsWith('paper-')){
   matches=Object.hasOwn(library.positions,id)?[library.positions[id]]:[]
  }else if(/^(?:code-|hf-|r-)/.test(id)){
   if(!library.resourcePages)return {pages:start.search,data}
   const key=start.resourceAliases[id]||id
   matches=library.resourcePages[key]||[]
  }else continue
  for(const n of matches){
   if(!Number.isInteger(n)||!start.search[n])throw Error('library version')
   pages.add(n)
  }
 }
 // Keep index order when multiple saved resources refer to the same project.
 return {pages:[...pages].sort((a,b)=>a-b).map(n=>start.search[n]),data}
}
async function loadIndex(start,name,key){
 const onlyPapers=['papers','venues'].includes(name)&&start.library&&!key?.startsWith('paper-')
 const onlyNews=['news','trending','events'].includes(name)&&!key
 const params=new URLSearchParams(location.search)
 const personal=name==='saved'&&start.library?await personalIndex(start,params.get('mode')):null
 const pages=onlyNews?[]:personal?personal.pages:start.search
 const getPapers=async()=>{
  const rows=[]
  for(let i=0;i<pages.length;i+=4){
   for(const part of await Promise.all(pages.slice(i,i+4).map(readJSON)))rows.push(...part)
  }
  return rows
 }
 const [data,rows]=await Promise.all([personal?.data||(onlyPapers&&params.get('sort')!=='popularity'?readJSON(start.library):readIndex(start)),getPapers()])
 return {...start,wireOnly:data.wireOnly,rows:[...(data.news||[]),...rows],issues:data.issues,
  pulse:data.pulse||{events:[]},directory:data.directory}
}
async function numberedPage(lite){
 const p=Number(new URLSearchParams(location.search).get('page'))
 if(!Number.isInteger(p)||p<2||p>Math.ceil(lite.order.length/12))return
 const rows=lite.order.slice((p-1)*12,p*12)
 const pages=new Set(rows.map(x=>lite.search[x[4]]))
 const byId=new Map()
 const parts=[...pages]
 for(let i=0;i<parts.length;i+=4){
  for(const batch of await Promise.all(parts.slice(i,i+4).map(readJSON)))for(const x of batch)byId.set(x.id,x)
 }
 return {p,rows:rows.map(([id])=>byId.get(id))}
}
function useSnapshot(slice){
 $('main').removeAttribute('aria-busy')
 $('#failure')?.remove()
 const {lite,hits,english,md,markdown}=activePage.packet
 revision=lite.revision
 shell=lite
 if(en()&&$('main').dataset.language!=='en'){
  const el=$('main')
  if(paperNav)el.replaceChildren(paperNav)
  else el.replaceChildren()
  el.insertAdjacentHTML('beforeend',english)
  el.dataset.language='en'
 }
 window.md=en()?md:markdown
 install(lite)
 if(slice){
  for(const row of slice.rows)map[row.id]={...row,title:row.display_title||cleanTitle(row.title)}
  configureRoute()
  const jump=k=>link(paperURL({...q,page:k}),k,'btn')
  const n=Math.ceil(lite.order.length/12),p=slice.p
  $('.gallery').innerHTML=slice.rows.map(x=>tile(map[x.id])).join('')
  $('.pager').innerHTML=jump(p-1)+'<b>'+p+' / '+n+'</b>'+(p<n?jump(p+1):'')
 }
 last=slice?slice.rows:hits.map(k=>map[k]).filter(Boolean)
 results=(lite.order||[]).map(([key,n,publication,indexedDay,index])=>
  map[key]??(map[key]={id:key,kind:'paper',part:lite.parts[n],summaryPage:lite.search[index],title:'',topics:[],publication,indexedDay}))
 if(results.length)papers=results.slice()
 hydrating=true
 try{show();syncDates()}finally{hydrating=false}
 for(const b of document.querySelectorAll('main [data-act=save]')){
  if(prefs.saved.includes(b.dataset.key))b.outerHTML=save({id:b.dataset.key})
 }
 for(const b of document.querySelectorAll('main [data-act=watch]')){
  const x=map[b.dataset.key]
  if(x&&watchKey(x))b.outerHTML=watchButton(x)
 }
}
function acceptsSnapshot(){
 if(!activePage||activePage.key!==doc)return false
 if(location.search&&!(doc.startsWith('papers')&&activePage.packet.lite.order?.length&&/^\?page=\d+$/.test(location.search)))return false
 if(doc==='saved'&&prefs.saved.length)return false
 if(doc.startsWith('papers')&&(prefs.list||prefs.interests.length))return false
 if(!doc&&(prefs.interests.length||Object.keys(prefs.watch||{}).length))return false
 if(['','trending','papers/latest'].includes(doc)&&beijingDay(activePage.packet.lite.meta.stamp)!==day())return false
 return true
}
async function loadRoute(expand=false){
 const gen=++generation
 const [name,key]=doc.split('/')
 const page=activePage
 try{
  delete document.body.dataset.ready
  if(!expand&&acceptsSnapshot()){
   const slice=location.search?await numberedPage(page.packet.lite):null
   if(gen!==generation)return
   useSnapshot(slice)
   if(doc==='trending'){if(!feedTopExpired())return}
   else if(doc!=='news'||[...document.querySelectorAll('.ranking .story')].map(n=>n.dataset.event).join()===rankedStories(news).map(x=>x.event).join())return
  }
   $('main').setAttribute('aria-busy','true')
  const initial=page?.packet.lite
  if(initial&&revision&&revision!==initial.revision)indexRequest=null
  let start=initial
  if(!start||['thanks',''].includes(name)||!initial.library){
   if(!indexRequest)indexRequest=readJSON('./start.json').catch(err=>{indexRequest=null;throw err})
   start=await indexRequest
  }
  if(gen!==generation)return
  let data=start
  if($('#reader'))data={...start,...JSON.parse($('#reader').textContent)}
  else if(page&&name==='daily')data=initial
  else if(!start.collections?.[doc]&&!['','home','thanks','feedback','mail'].includes(name)){
   const completeIndex=!start.collections&&['papers','venues','search','saved','code'].includes(name)
   const preparing=completeIndex?loadIndex(start,name,key):null
   if(completeIndex){
    // Compact packets omit the full coverage report and collection directories.
    if(!indexRequest)indexRequest=readJSON('./start.json').catch(err=>{indexRequest=null;throw err})
    const [complete,loaded]=await Promise.all([indexRequest,preparing])
    if(gen!==generation)return
    if(complete.revision&&complete.revision!==start.revision)throw Error('mixed index')
    start=complete
    data={...complete,rows:loaded.rows,issues:loaded.issues,directory:loaded.directory,pulse:loaded.pulse}
   }else data=await loadIndex(start,name,key)
  }
  if(gen!==generation)return
  shell=start
  revision=start.revision
  install(data)
  if(name==='papers'&&map[key]?.part&&!map[key].readerReady&&!await completePaper(map[key],()=>gen===generation))return
  $('main').removeAttribute('aria-busy')
  $('#failure')?.remove()
  show()
 }catch{
  if(gen!==generation)return
  indexRequest=null
  $('main').removeAttribute('aria-busy')
  $('#failure')?.remove();const message=document.createElement('div');message.id='failure';$('main').prepend(message)
  message.innerHTML='<p>目录加载失败</p><p>请检查网络连接，再重试。 Unable to load this view.</p>'+button('retry','重试 / Retry')
 }
}
function oldAddress(){return location.hash.startsWith('#/')}
addEventListener('hashchange',()=>{if(oldAddress())legacy().catch(()=>toast('链接转换失败'))})
addEventListener('popstate',e=>{
 cancelVisit()
 if(activeEvent)closeEvent()
 if(db&&e.state?.eventReader&&map[e.state.eventReader]){previewNews(map[e.state.eventReader],e.state.analysis,true);return}
 document.body.classList.toggle('open',!!e.state?.drawer)
 if(db&&e.state?.reading&&['papers','venues','','home','daily'].includes(doc.split('/')[0])&&map[e.state.reading]){openPaper(map[e.state.reading],'pop');return}
 if(preview)dismiss()
 // After a hard refresh inside a dialog, the loaded document is a standalone paper.
 if(doc.startsWith('papers/paper-')&&location.pathname!==root+doc+'/'){location.reload();return}
 if(db&&current!==address()){
  const dest=new URL(location.href)
  if(canSwap(dest))visit(dest,true)
  else if(keyFor(dest)!==doc)location.reload()
  else loadRoute(true)
 }
})
addEventListener('pageshow',evt=>{
 if(evt.persisted&&db){Object.assign(prefs,read());loadRoute(true)}
})
async function start(){
 const forward=$('#forward')
 if(history.state?.eventReader)history.replaceState(null,'')
 if(doc==='papers'&&history.state?.reading&&location.pathname===root+'papers/')history.replaceState(null,'')
 if(forward){location.replace(forward.href+location.search+location.hash);return}
 if(oldAddress()&&await legacy())return
 if(doc==='404')return
 if(location.pathname.endsWith('/index.html'))history.replaceState(history.state,'',location.pathname.slice(0,-10)+location.search+location.hash)
 try{
  if(sessionStorage.getItem('pf-transition')===address())history.replaceState({from:true},'')
  sessionStorage.removeItem('pf-transition')
 }catch{}
 if($('#snapshot')){
  try{
   activePage=capture(document,doc)
   retain(pages,doc,activePage,16)
   pinChrome()
  }catch{/* Older documents can load the compatibility index. */}
 }
 await loadRoute()
}
if(doc!=='404')start().catch(()=>toast('未能载入交互功能'))
