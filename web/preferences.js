// Apply saved display preferences before CSS and the first paint.
try {
 const pref=JSON.parse(localStorage.getItem('pf1')||'{}')
 const page=document.documentElement
 page.dataset.theme=['sun','moon'].includes(pref.theme)?pref.theme:'system'
 page.lang=pref.lang==='en'?'en':'zh-CN'
} catch {}
// The English view is static too. Adopt it as soon as the parser reaches the packet.
if(document.documentElement.lang==='en'){
 const initial=new MutationObserver(()=>{
  const json=document.querySelector('#snapshot')
  // The parser may append JSON text in many network chunks. Its next element
  // only exists after the closing script tag has been consumed.
  if(!json?.nextElementSibling)return
  initial.disconnect()
  const packet=JSON.parse(json.textContent)
  const main=document.querySelector('main'),tabs=main.querySelector('[data-paper-nav]')
  window.initialView={packet,original:main.cloneNode(true)}
  if(tabs)main.replaceChildren(tabs)
  else main.replaceChildren()
  main.insertAdjacentHTML('beforeend',packet.english)
  main.dataset.language='en'
  document.querySelector('header').innerHTML=packet.top
 })
 initial.observe(document.documentElement,{childList:true,subtree:true})
 document.addEventListener('DOMContentLoaded',()=>initial.disconnect(),{once:true})
}
