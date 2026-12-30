// In-memory synthetic microbenchmark only. No catalog, local storage, or published files are modified.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
async function main(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{
  const page=await browser.newPage()
  // An explicit sort loads the complete filter index. A static first view only holds one page.
  await page.goto(new URL('papers/?sort=priority',process.argv[2]||'http://127.0.0.1:8765/').href)
  await page.waitForSelector('body[data-ready] .gallery .tile')
  assert.ok(await page.evaluate(()=>papers.length&&papers.slice(0,150).every(x=>Array.isArray(x.sources))))
  console.log('Chrome',browser.version())
  console.log(await page.evaluate(()=>{
   const samples=papers.slice(0,150)
   return [1000,10000,50000,100000].map(n=>{
    const rows=Array.from({length:n},(_,i)=>({...samples[i%samples.length],id:'load-'+i}))
    q={A:'A01',B:'B02'}
    let start=performance.now(),found=rows.filter(match),filter=performance.now()-start
    start=performance.now()
    q={q:'vision -volumetric'}
    const searched=rows.filter(match),search=performance.now()-start
    q={}
    start=performance.now()
    const index=12*Math.floor(n/24),batch=rows.slice(index,index+12)
    const paging=performance.now()-start
    start=performance.now()
    const list=document.createElement('div')
    list.className='gallery'
    list.innerHTML=batch.map(r=>tile(r)).join('')
    document.body.append(list)
    const height=list.offsetHeight
    list.remove()
    return {n,height,paging,heap:performance.memory?.usedJSHeapSize, matched:found.length,results:searched.length,filter:Math.round(filter),search:Math.round(search),
            render:+(performance.now()-start).toFixed(2),nodes:list.querySelectorAll('*').length}
   })
  }))
  for(let i=0;i<3;i++){
   const started=Date.now()
   await page.locator('.tile .read-paper').nth(i).click()
   await page.waitForSelector('.reader .guidebox #record')
   console.log('reader ms',Date.now()-started)
   await page.keyboard.press('Escape')
   await page.waitForSelector('.reader',{state:'detached'})
  }
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1})
