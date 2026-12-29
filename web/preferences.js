// Apply saved display preferences before CSS and the first paint.
try {
 const pref=JSON.parse(localStorage.getItem('pf1')||'{}')
 const page=document.documentElement
 page.dataset.theme=['sun','moon'].includes(pref.theme)?pref.theme:'system'
 page.lang=pref.lang==='en'?'en':'zh-CN'
} catch {}
