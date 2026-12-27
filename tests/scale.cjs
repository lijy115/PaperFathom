// In-memory synthetic microbenchmark only. No catalog, local storage, or published files are modified.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
async function main(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{
  const page=await browser.newPage()
  await page.goto('http://127.0.0.1:8765/#/papers')
  await page.waitForSelector('article h3')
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
    const list=document.createElement('div')
    list.innerHTML=rows.slice(0,12).map(r=>card(r)).join('')
    return {n, matched:found.length,results:searched.length,filter:Math.round(filter),search:Math.round(search),
            render:+(performance.now()-start).toFixed(2),nodes:list.querySelectorAll('*').length}
   })
  }))
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1})
