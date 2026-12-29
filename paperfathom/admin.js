'use strict'
// This private console keeps only a short-lived local session in memory.
;(() => {
const $=selector=>document.querySelector(selector)
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const paths={
 overview:'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z',
 messages:'M6 4h12q3 0 3 3v8q0 3-3 3H9l-5 3v-4q-1-1-1-3V7q0-3 3-3Zm2 5h8m-8 4h5',
 issues:'M21 12A9 9 0 1 1 3 12a9 9 0 1 1 18 0ZM12 8v5m0 3h.01',
 replies:'m10 5-7 6 7 6v-4q8-1 11 6 0-10-11-10Z',
 review:'M9 5H5v16h14V5h-4M9 3h6v4H9zm-1 11 3 3 5-6',
 hidden:'m3 3 18 18M9 5.5q7-2 13 6.5-1 2-3 4m-4 2.3Q8 21 2 12q1-2 4-5m3.3 3a3 3 0 0 0 4.3 4.3',
 log:'M3 5v5h5M3.5 10a8.9 8.9 0 1 1 .7 6M12 7v5l3 2',
 backups:'M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0Zm0 0v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0',
 site:'M13 4h7v7m0-7L10 14m0-9H4v15h15v-6',
 logout:'M10 4H4v16h6m5-13 5 5-5 5m-6-5h11',
 menu:'M3 6h18M3 12h18M3 18h18',
 refresh:'M4 10a8 8 0 0 1 14-4l2 3m0-6v6h-6m6 5a8 8 0 0 1-14 4l-2-3m0 6v-6h6',
 moon:'M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Z',
 day:'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6',
 trash:'M4 6h16m-11 0V3h6v3m-9 0 1 15h10l1-15m-8 4v7m4-7v7',
 arrow:'M5 12h14m-6-6 6 6-6 6',
 like:'M12 20 4 12C-1 5 8 1 12 7c4-6 13-2 8 5Z',
 shield:'M4 5l8-3 8 3v6q0 7-8 11-8-4-8-11Zm4 6 3 3 5-5'
}
const icon=name=>`<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[name]}"/></svg>`
const views={overview:'管理总览',messages:'留言管理',issues:'Issues 管理',replies:'回复管理',review:'待审核',hidden:'已隐藏',log:'操作记录',backups:'数据备份'}
const states={pending:'待处理',progress:'处理中',resolved:'已解决',closed:'已关闭'}
const visibility={public:'公开',hidden:'已隐藏',review:'待审核'}
const events={reply:'官方回复',status:'修改状态',approve:'审核通过',hide:'隐藏',restore:'恢复公开',publish:'设为公开',
 edit:'作者编辑',edit_pending:'修改待审核',approve_edit:'通过修改',reject_edit:'拒绝修改',edit_official:'编辑官方回复',
 author_delete:'作者删除',delete:'记录已删除',backup:'数据备份'}
const kinds={message:'留言',issue:'Issue',reply:'回复'}
const dayTime=v=>new Date(new Date(v).getTime()+28800000).toISOString()
const date=v=>v?dayTime(v).slice(0,10):''
const clock=v=>v?dayTime(v).slice(0,19).replace('T',' '):'—'
const opt=(items,current='')=>Object.entries(items).map(([k,v])=>`<option value="${k}"${current===k?' selected':''}>${v}</option>`).join('')
const pill=(name,label)=>`<span class="pill ${esc(name)}">${esc(label)}</span>`
const titleOf=p=>p.type==='issue'?'Issue #'+p.issue_number:kinds[p.type]
const nameOf=p=>p.deleted_at?'作者已删除':p.official?'PaperFathom':p.nickname||'访客'
const opOf=a=>a.action!=='visibility'?a.action:a.value==='hidden'?'hide':a.before==='review'?'approve':a.before==='hidden'?'restore':'publish'
const searchMatch=(r,s,text)=>{
 if(!s)return true
 if(/^#\d+$/.test(s))return Number(s.slice(1))===r.issue_number
 if(/^id\s*\d+$/.test(s))return Number(s.slice(2))===r.id
 return String(r.id)===s||String(r.issue_number)===s||text.toLowerCase().includes(s)
}
function theme(dark){
 document.documentElement.dataset.theme=dark?'moon':'day'
 $('#theme').innerHTML=icon(dark?'day':'moon')
 $('#theme').setAttribute('aria-pressed',String(dark))
}
theme(matchMedia('(prefers-color-scheme:dark)').matches)
$('#theme').onclick=()=>theme(document.documentElement.dataset.theme!=='moon')
$('#menu').innerHTML=icon('menu')
$('#refresh').innerHTML=icon('refresh')+'<span>刷新数据</span>'
for(const key of ['site','logout'])$('#'+key).insertAdjacentHTML('afterbegin',icon(key))

const pageSize=10, drafts=new Map(), selected=new Set()
const draftKey=(id,op)=>op+':'+id
const canRevise=p=>p.type==='reply'&&p.official===1&&!p.deleted_at&&!p.edit_count&&!p.edited_at&&
 !p.pending_edit&&p.visibility==='public'&&byId.get(p.parent)?.visibility==='public'
const canReply=p=>p?.visibility==='public'&&!p.deleted_at
const checkText=(text,p,editing)=>!text.trim()||Array.from(text).length>1000||
 (editing&&text.trim().normalize('NFKC')===p.content)
let data,byId,children,session='',ttl,expire,pending=false,connected=false
let view='overview',page=1,thread=null,editor=null,toDelete=null,originScroll=0,total=0
let metric='',filter='',sort='newest',keyword='',when=''
const dateSort=(a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at)||b.id-a.id
function note(text='',failed=false){
 $('#notice').hidden=!text
 $('#notice').textContent=text
 $('#notice').classList.toggle('failure',failed)
}
function gate(message,allow){
 clearTimeout(expire)
 keyword=''
 session=''
 connected=false
 data=byId=children=null
 view='overview'
 editor=thread=toDelete=null
 drafts.clear();selected.clear()
 $('#confirm').close()
 $('#app').hidden=true
 for(const id of ['nav','tools','list','summary','sync','batch','pages','effect'])$('#'+id).replaceChildren()
 $('#gate').hidden=false
 $('#gate-info').textContent=message
 $('#code').value=''
 $('#login').hidden=!allow
 if(allow)$('#code').focus()
}
const expired='授权已失效。请在终端停止并重新启动管理服务。'
async function request(payload,key=session){
 let response,result
 try{
  response=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-PF-Session':key},
   credentials:'omit',cache:'no-store',redirect:'error',body:JSON.stringify(payload)})
  result=await response.json()
 }catch{throw Error('本机服务连接中断。请检查终端，无法连接时请重启管理服务。')}
 if(response.status===401)gate(expired,true)
 if(!response.ok){
  if(response.status===422&&payload.op==='verify'){
   const file=data.backups.find(b=>b.name===payload.name)
   if(file){file.verified=false;render()}
  }
  throw Error(result.error||'操作未完成。')
 }
 if(payload.op!=='login'&&key!==session)throw Error(expired)
 clearTimeout(expire)
 if(payload.op==='login'){session=result.session;ttl=result.ttl}
 expire=setTimeout(()=>gate(expired,true),ttl*1000)
 return result
}
function activity(on){
 pending=on
 $('#app').setAttribute('aria-busy',String(on))
 $('#app').inert=on
 $('#connect').disabled=on
}
function connection(online){
 connected=online
 $('#health').textContent=online?'服务正常':'未同步'
 $('#health').classList.toggle('online',online)
}
async function sync(){
 const result=await request({op:'load'})
 data=result
 byId=new Map(data.posts.map(p=>[p.id,p]))
 children=new Map()
 for(const p of data.posts){
  if(p.parent){
   if(!children.has(p.parent))children.set(p.parent,[])
   children.get(p.parent).push(p)
  }
 }
 for(const rows of children.values())rows.sort((a,b)=>-dateSort(a,b))
 data.backups.sort(dateSort)
 connection(true)
 selected.clear()
 if(!byId.has(thread))thread=null
 for(const key of drafts.keys()){
  const [op,target]=key.split(':'),record=byId.get(Number(target))
  if(!record||!(op==='edit_official'?canRevise(record):canReply(byId.get(record.parent||record.id)))){
   drafts.delete(key)
   if(editor===key)editor=null
  }
 }
 render()
}
async function run(payload){
 if(pending||!session)return
 if(payload&&payload.op!=='logout'&&!connected){note('请先刷新数据，确认服务已连接。',true);return}
 activity(true)
 let message='',writing=!!payload
 note(writing?'正在处理，请稍候…':'正在同步云端数据…')
 try{
  if(writing){
   const r=await request({...payload,revision:data.revision})
   if(payload.op==='reply'||payload.op==='edit_official'){drafts.delete(editor);editor=null}
   message=r.message||'操作已完成。'
   if(payload.op==='logout'){gate('已退出管理，本机服务已停止。',false);return}
  }
  await sync()
  note(message)
 }catch(err){
  if(!session)return
  if(!writing||message){
   connection(false)
   $('#sync').textContent='同步失败。当前内容可能已过期，请刷新数据。'
  }
  if(!data)$('#list').textContent='未取得数据，请使用顶部「刷新数据」重试。'
  note(message+' '+err.message,true)
 }finally{activity(false)}
}
async function login(code){
 if(pending)return
 activity(true)
 $('#code').value=''
 $('#login').hidden=true
 $('#gate-info').textContent='正在验证本机会话…'
 try{
  await request({op:'login'},code)
  $('#gate').hidden=true;$('#app').hidden=false
  reset()
  $('#heading').textContent=views.overview
  activity(false)
  await run()
 }catch(err){gate(err.message,true)}
 finally{activity(false)}
}
$('#login').onsubmit=e=>{e.preventDefault();login($('#code').value.trim())}
$('#refresh').onclick=()=>run()
$('#logout').onclick=()=>run({op:'logout'})
function drawer(open){
 $('#sidebar').classList.toggle('open',open)
 $('#shade').hidden=!open
 $('#menu').setAttribute('aria-expanded',String(open))
}
$('#menu').onclick=()=>drawer($('#shade').hidden)
$('#shade').onclick=()=>drawer(false)
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#shade').hidden){drawer(false);$('#menu').focus()}})
matchMedia('(max-width:760px)').addEventListener('change',()=>drawer(false))


function reset(){
 page=1;metric=keyword=filter=when='';sort='newest'
 editor=thread=null
 selected.clear()
 drawer(false)
}
function navigate(next,focus=''){
 reset()
 if(connected)note()
 view=next
 metric=focus
 if(states[focus])filter=focus
 render()
 window.scrollTo(0,0)
}
const focusOf=(p,key)=>{
 if(p.deleted_at&&key!=='hidden')return false
 switch(key){
  case 'public':return p.type==='message'&&p.visibility==='public'
  case 'issues':return p.type==='issue'
  case 'today':return date(p.created_at)===date(Date.now())
  case 'visitors':return p.type==='reply'&&!p.official
  case 'review':return p.visibility==='review'||!!p.pending_edit
  case 'hidden':return p.visibility==='hidden'
  default:return p.status===key
 }
}
const metrics={public:'公开留言',issues:'站内 Issues',review:'待审核',hidden:'已隐藏',today:'今日新增',visitors:'用户回复',...states}
function summary(){
 const latest=data.posts.reduce((v,p)=>Date.parse(p.updated_at)>(Date.parse(v)||0)?p.updated_at:v,null)
 const last=data.backups.find(b=>b.verified===true)
 const count=key=>data.posts.filter(p=>focusOf(p,key)).length
 $('#environment').innerHTML=icon('shield')+(data.environment==='isolated'?'隔离验收':'生产环境')+' · 仅本机'
 $('#environment').classList.toggle('isolated',data.environment==='isolated')
 $('#nav').innerHTML=Object.entries(views).map(([id,label])=>`<button data-view="${id}" ${id===view?'aria-current="page"':''}>
  ${icon(id)}${label}${id==='review'&&count('review')?'<b>'+count('review')+'</b>':''}</button>`).join('')
 $('#heading').textContent=thread?'讨论详情':views[view]
 const backend=data.environment==='isolated'?'隔离测试服务':'Cloudflare Worker'
 $('#sync').textContent=`${backend} ${connected?'已连接':'待同步'} · 管理员已认证 · 最近同步 ${clock(data.synced)}（北京时间）`
 $('#summary').innerHTML=view!=='overview'||thread?'':`
  <div class="metrics">${Object.entries(metrics).map(([k,name],i)=>`
    <button data-metric="${k}" ${i<4?'class="large"':''}>
     <span>${name}</span><strong>${count(k)}</strong>
     ${i<4?'<i>'+icon(k==='public'?'messages':k)+'</i>':''}
    </button>`).join('')}</div>
  <div class="times"><span>${icon('log')}内容更新 ${clock(latest)}</span>
  <button data-view="backups">${icon('backups')}已验备份 ${last?clock(last.created_at):data.backups.length?'请核验':'暂无'} ${icon('arrow')}</button></div>`
}
function tools(){
 if(thread)return `<button id="back">← 返回${views[view]}</button>`
 if(view==='backups')return `<div class="backup-tools"><div><h2>加密备份</h2><small>仅当前 Windows 用户可读取。验证会在独立内存库中试恢复，不会覆盖生产数据。</small></div>
  <button id="backup" class="primary">${icon('backups')}立即备份</button></div>`
 const log=view==='log',placeholder=log?'按记录 ID 或 Issue 编号搜索':'搜索正文、昵称、ID 或 #编号'
 return `<div class="tools">
  ${view==='overview'?'<h2>'+(metric?metrics[metric]:'最近动态')+'</h2>':''}
  <label class="search">${icon('search')}<input id="search" type="search" autocomplete="off" aria-label="${placeholder}" placeholder="${placeholder}" value="${esc(keyword)}"></label>
  ${view==='issues'?'<select aria-label="处理状态" id="status">'+opt({'':'全部状态',...states},filter)+'</select>':''}
  ${log?'<select aria-label="操作类型" id="operation">'+opt({'':'全部操作',...events},filter)+'</select><input type="date" id="date" aria-label="操作日期" value="'+esc(when)+'">':''}
  <select id="sort" aria-label="时间排序">${opt({newest:'最新在前',oldest:'最早在前'},sort)}</select>
  ${metric&&!states[metric]?'<button id="clear">'+metrics[metric]+' ×</button>':''}</div>`
}
function matches(p){
 if(filter&&(p.deleted_at||p.status!==filter))return false
 if(metric&&!states[metric]&&!focusOf(p,metric))return false
 switch(view){
  case 'messages':return p.type==='message'
  case 'issues':return p.type==='issue'
  case 'replies':return p.type==='reply'
  case 'review':case 'hidden':return focusOf(p,view)
  default:return true
 }
}
function filtered(){
 const s=keyword.trim().toLowerCase()
 if(thread)return [byId.get(thread),...(children.get(thread)||[])]
 if(view==='backups')return data.backups
 const rows=view==='log'?
  data.actions.filter(a=>(!filter||opOf(a)===filter)&&(!when||date(a.created_at)===when)&&
   searchMatch({id:a.post,issue_number:a.issue_number},s,'')):
  data.posts.filter(p=>matches(p)&&searchMatch(p,s,[nameOf(p),p.content,p.title,p.pending_edit].join(' ')))
 return rows.sort((a,b)=>sort==='newest'?dateSort(a,b):dateSort(b,a))
}
function statusHistory(p){
 const changes=data.actions.filter(a=>a.post===p.id&&a.action==='status').sort((a,b)=>-dateSort(a,b))
 if(!changes.length)return ''
 return `<details><summary>状态历史 · ${changes.length}</summary>${changes.map(a=>`<div>${clock(a.created_at)}　${change(a)}</div>`).join('')}</details>`
}
const act=(name,label,css='',disabled=false)=>`<button data-action="${name}" class="${css}" ${disabled?'disabled':''}>${label}</button>`
const restorable=p=>p.visibility!=='public'&&(!p.parent||byId.get(p.parent)?.visibility==='public')
function proposal(p,blocked){
 if(!p.pending_edit)return ''
 const disabled=blocked||p.visibility!=='public'||!!p.edit_count
 return `<section class="proposal" aria-label="待审核修改">
  <div class="byline"><strong>作者提交的修改</strong><time>${clock(p.pending_at)}</time></div>
  <p class="text">${esc(p.pending_edit)}</p>
  <div class="actions"><small>${esc(p.reason)}。${disabled?'仅已公开的内容和讨论可以通过修改。':'通过后替换原文，拒绝后保留编辑机会。'}</small>
   ${act('reject_edit','拒绝修改','danger')}${act('approve_edit','通过修改','primary',disabled)}
  </div></section>`
}
function card(p){
 const parent=p.parent&&byId.get(p.parent)
 const blocked=!!p.parent&&parent?.visibility!=='public'
 const root=parent||p
 const editing=editor===draftKey(p.id,'edit_official')&&canRevise(p)
 const showEditor=editing||(editor===draftKey(p.id,'reply')&&canReply(root))
 const text=showEditor?drafts.get(editor)||'':''
 const count=Array.from(text).length
 const replies=children.get(p.id)||[]
 const state=p.type==='issue'?pill(p.status,states[p.status]):''
 return `<article data-id="${p.id}" data-type="${esc(p.type)}">
  <div class="byline">
   <input type="checkbox" aria-label="选择记录 ${p.id}" data-select ${selected.has(p.id)?'checked':''}>
   ${p.deleted_at?'':`<span class="avatar" aria-hidden="true">${esc(Array.from(nameOf(p))[0])}</span>`}
   <strong>${esc(nameOf(p))}</strong>
   ${p.official?pill('official','官方'):''}
   <b>${esc(titleOf(p))}</b>
   <small>ID ${p.id}</small>
   ${state}${pill(p.visibility,visibility[p.visibility])}
   ${p.pending_edit?pill('review','修改待审核'):''}
   ${p.edit_count?pill('edited','已编辑 '+p.edit_count+' 次'):''}
   <time>${clock(p.created_at)}</time>
  </div>
  <div class="record">
   ${parent&&!thread?`<button class="parent" data-action="details">${icon('replies')}<span>${esc(titleOf(parent))} · ID ${parent.id}　${parent.deleted_at?'主帖已由作者删除':esc(parent.content.slice(0,110))}</span></button>`:''}
   ${p.title&&thread?'<h3>'+esc(p.title)+'</h3>':''}
   ${p.edited_at?`<small>编辑时间 · ${clock(p.edited_at)}</small>`:''}
   ${p.pending_edit?'<small>原文</small>':''}
   ${p.deleted_at?`<p class="removed">${clock(p.deleted_at)} · 原文已由作者删除，仅保留讨论占位。恢复可见性不会找回原文。</p>`:
    `<p class="text${thread||p.pending_edit?'':' clip'}">${esc(p.content)}</p>${proposal(p,blocked)}`}
   ${p.visibility==='review'?'<div class="reason">'+esc(p.reason||'未记录具体审核原因，请人工复核。')+'</div>':''}
   ${blocked?'<div class="reason">主帖未公开，回复随主帖不可见。请先核查主帖。</div>':''}
   ${thread&&p.type==='issue'?statusHistory(p):''}
   <div class="actions">
    ${!p.parent?`<small>${icon('like')}${p.like_count} 赞　${icon('messages')}${replies.length} 条回复</small>`:''}
    ${canReply(root)&&!showEditor?act('reply',p.parent?'回复主帖':'官方回复','accent'):''}
    ${canRevise(p)&&!showEditor?act('edit_official','编辑官方回复','accent'):''}
    ${!thread?act('details',p.parent?'查看讨论':'查看详情'):''}
    ${p.type==='issue'&&!p.deleted_at?`<select data-status aria-label="修改 Issue #${p.issue_number} 状态">${opt(states,p.status)}</select>`:''}
    ${p.visibility!=='public'?act('restore',p.deleted_at?'恢复讨论占位':p.visibility==='review'?'审核通过':'恢复','accent',!restorable(p)):''}
    ${p.visibility!=='hidden'?act('hide',p.deleted_at?'隐藏讨论':'隐藏'):''}
    ${act('delete',icon('trash')+'删除','danger')}
   </div>
   ${showEditor?`<div class="editor"><label>${editing?'编辑官方回复 · 仅可修改一次 · ID '+p.id:'官方回复 · '+esc(titleOf(root))+' · ID '+root.id}
    <textarea rows="3" placeholder="输入回复内容……" autocomplete="off">${esc(text)}</textarea></label>
    <div class="actions"><small>${count} / 1000</small>${act('cancel','取消')}${act('send',editing?'保存修改':'发布回复','primary',checkText(text,p,editing))}</div></div>`:''}
  </div>
 </article>`
}
function change(a){
 const labels=a.action==='status'?states:visibility
 const before=a.before?esc(labels[a.before]||a.before)+' → ':'未知 → '
 return before+esc(labels[a.value]||a.value)
}
function checked(b){
 if(b?.verified==null)return pill('hidden','待验证')
 return b.verified?pill('public','已验证'):pill('invalid','验证失败')
}
function entry(a){
 const op=opOf(a)
 const caption=a.action==='status'||a.action==='visibility'?change(a):a.action==='backup'?esc(a.value):''
 return `<div class="entry"><span class="symbol">${icon(({reply:'replies',backup:'backups',delete:'trash',hide:'hidden',status:'issues'})[op]||'review')}</span>
  <div><strong>${esc(events[op]||op)}</strong>${a.post?' · ID '+a.post:''}${a.issue_number?' · Issue #'+a.issue_number:''}
  <div class="sub">${caption}</div></div>
  <time>${clock(a.created_at)}</time>${op==='backup'?checked(data.backups.find(b=>b.name===a.value)):pill('public','成功')}</div>`
}
function archive(b){
 return `<div class="entry"><span class="symbol">${icon('backups')}</span>
  <div><strong>${esc(b.name)}</strong><div class="sub">${clock(b.created_at)} · ${b.size.toLocaleString('zh-CN')} 字节</div></div>
  ${checked(b)}
  <button data-action="verify" data-name="${esc(b.name)}" class="accent">验证备份</button></div>`
}
function batch(){
 if(['log','backups'].includes(view)){$('#batch').replaceChildren();return}
 const rows=Array.from(selected,id=>byId.get(id))
 const all=Array.from(document.querySelectorAll('[data-select]'))
 const allOn=all.length&&all.every(c=>c.checked)
 $('#batch').innerHTML=all.length?`<label><input type="checkbox" id="check-all" ${allOn?'checked':''}>本页全选</label>
  <span>${selected.size?'已选 '+selected.size+' 条':'共 '+total+' 条'}</span>
  ${selected.size?`<button id="batch-restore" class="accent" ${rows.every(p=>restorable(p)&&!(view==='review'&&p.pending_edit))?'':'disabled'}>${view==='review'?'批量审核通过':'批量公开'}</button>
  ${view==='review'&&rows.some(p=>p.pending_edit)?'<small>请逐条审核修改。</small>':''}
  <button id="batch-hide" ${rows.every(p=>p.visibility!=='hidden')?'':'disabled'}>批量隐藏</button><button id="uncheck">取消选择</button>`:''}`:''
}
function results(){
 const rows=filtered(),pages=Math.max(1,Math.ceil(rows.length/pageSize))
 total=rows.length
 page=Math.max(1,Math.min(pages,page))
 const write=view==='log'?entry:view==='backups'?archive:card
 const reason=keyword||filter||when||metric?'没有符合条件的记录':({backups:'暂无备份',review:'暂无待审核内容',hidden:'暂无隐藏内容',log:'暂无操作记录'})[view]||'暂无内容'
 $('#list').innerHTML=rows.slice(pageSize*(page-1),pageSize*page).map(write).join('')||
  `<div class="empty">${icon(view)}<strong>${reason}</strong>${keyword||filter||when||metric?'<button id="clear-all">清除筛选</button>':''}</div>`
 $('#pages').innerHTML=pages<2?'':`<button id="prev" ${page===1?'disabled':''}>上一页</button><small>第 ${page} / ${pages} 页 · 共 ${rows.length} 条</small><button id="next" ${page===pages?'disabled':''}>下一页</button>`
 batch()
}
function render(){
 summary()
 $('#tools').innerHTML=tools()
 results()
}

function refilter(){
 page=1
 selected.clear()
 results()
}
function switchPage(n){
 page=n
 results()
 $('#tools').scrollIntoView({block:'start'})
}
function toggle(ids,on){
 for(const id of ids){
  if(on&&selected.size>=50){note('一次最多选择 50 条记录。',true);break}
  if(on)selected.add(id);else selected.delete(id)
 }
 for(const checkbox of document.querySelectorAll('[data-select]'))checkbox.checked=selected.has(Number(checkbox.closest('article').dataset.id))
 batch()
}
let priorPage
function details(id){
 originScroll=scrollY
 priorPage=page
 thread=id;editor=null;page=1
 selected.clear()
 render();window.scrollTo(0,0)
}
function back(){
 thread=editor=null;page=priorPage
 selected.clear()
 render();window.scrollTo(0,originScroll)
}
function confirmDelete(p){
 toDelete=p.id
 $('#warning').textContent='永久删除这条'+titleOf(p)+'？'
 const count=(children.get(p.id)||[]).length
 $('#effect').textContent='记录 ID '+p.id+'　·　'+count+' 条关联回复　·　'+p.like_count+' 个赞\n\n'+
  (p.parent?'仅删除本条回复，保留主帖与其他回复。':'此操作也会删除全部关联回复和点赞。')+
  '删除前会自动创建加密备份。删除后无法通过普通恢复找回。'
 $('#confirm').showModal()
 $('#cancel').focus()
}
$('#cancel').onclick=()=>$('#confirm').close()
$('#destroy').onclick=()=>{
 const id=toDelete
 if(!id||!$('#confirm').open)return
 $('#confirm').close()
 run({op:'delete',id,confirm:id})
}
$('#confirm').onclose=()=>{toDelete=null}

const app=$('#app')
app.oninput=e=>{
 const el=e.target
 if(el.id==='search'){keyword=el.value;refilter()}
 if(el.tagName==='TEXTAREA'){
  const body=el.value,n=Array.from(body).length,pane=el.closest('.editor')
  const id=Number(el.closest('article').dataset.id)
  drafts.set(editor,body)
  pane.querySelector('small').textContent=n+' / 1000'
  pane.querySelector('button[data-action=send]').disabled=checkText(body,byId.get(id),editor===draftKey(id,'edit_official'))
 }
}
app.onchange=async e=>{
 const el=e.target,id=Number(el.closest('article')?.dataset.id)
 if(el.hasAttribute('data-status')){
  const value=el.value
  el.value=byId.get(id).status
  await run({op:'status',id,value})
 }else if(el.hasAttribute('data-select'))toggle([id],el.checked)
 else if(el.id==='check-all')toggle(Array.from(document.querySelectorAll('article'),a=>Number(a.dataset.id)),el.checked)
 else if(el.id==='sort'){sort=el.value;refilter()}
 else if(el.id==='date'){when=el.value;refilter()}
 else if(el.id==='operation'||el.id==='status'){filter=el.value;metric='';refilter()}
}
app.addEventListener('click',e=>{
 const b=e.target.closest('button')
 if(!b||pending||!data)return
 const {view:next,metric:key,action}=b.dataset
 const id=Number(b.closest('article')?.dataset.id),p=byId.get(id)
 if(next)return navigate(next)
 if(key)return navigate(({public:'messages',visitors:'replies',today:'overview',hidden:'hidden',review:'review'})[key]||'issues',key)
 switch(b.id){
  case 'next':return switchPage(page+1)
  case 'prev':return switchPage(page-1)
  case 'clear':case 'clear-all':return navigate(view)
  case 'batch-hide':return run({op:'hide',ids:[...selected]})
  case 'batch-restore':return run({op:'restore',ids:[...selected]})
  case 'uncheck':return toggle([...selected],false)
  case 'backup':return run({op:'backup'})
  case 'back':return back()
 }
 switch(action){
  case 'verify':return run({op:'verify',name:b.dataset.name})
  case 'details':return details(p.parent||id)
  case 'delete':return confirmDelete(p)
  case 'hide':case 'restore':return run({op:action,ids:[id]})
  case 'approve_edit':case 'reject_edit':return run({op:action,id})
  case 'reply':case 'edit_official':
   editor=draftKey(id,action)
   if(!drafts.has(editor))drafts.set(editor,action==='edit_official'?p.content:'')
   results()
   $('#list textarea').focus()
   return
  case 'cancel':drafts.delete(editor);editor=null;results();return
  case 'send':
   if(editor===draftKey(id,'edit_official'))return run({op:'edit_official',id,content:drafts.get(editor)})
   return run({op:'reply',id:p.parent||id,content:drafts.get(editor)})
 }
})

function start(){
 const once=location.hash.slice(1)
 window.history.replaceState(null,'','/')
 if(once)login(once)
 else gate('请使用终端的临时授权码。自动启动后如已重新加载页面，请重新启动服务。',true)
}
start()
})()
