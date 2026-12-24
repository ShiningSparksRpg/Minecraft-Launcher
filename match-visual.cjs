'use strict';
const fs=require('fs'),path=require('path'),assert=require('node:assert/strict');
const pw=require('playwright-core');
async function inspect(browser,dir,phase){
 const results=[];
 for(const width of [1440,390])for(const theme of ['light','dark']){
  const stem=path.join(dir,phase+'-'+width+'-'+theme);
  assert.equal(phase,'live');
  const ctx=await browser.newContext({...(width===390?pw.devices['Pixel 7']:{}),viewport:{width,height:900},deviceScaleFactor:1,serviceWorkers:'block',reducedMotion:'reduce'});
  await ctx.addInitScript(t=>localStorage.setItem('sparky-theme',t),theme);
  const origin='https://sparky-project.online';
  await ctx.route('**/*',r=>{
   const url=new URL(r.request().url());
   if(url.origin!==origin||r.request().method()!=='GET')return r.abort();
   return r.continue();
  });
  const page=await ctx.newPage();page.setDefaultTimeout(15000);
  const visit=()=>page.goto(origin+'/match.html',{timeout:45000,waitUntil:'domcontentloaded'});
  let response;try{response=await visit()}catch(e){if(e.name!=='TimeoutError')throw e;console.log('Retry navigation /match.html',width,theme);response=await visit()}
  assert.equal(response.status(),200);
  const tiles=page.locator('nav[aria-label="Знакомства"] a');
  await tiles.first().waitFor();
  await page.evaluate(()=>document.fonts.ready);
  await page.screenshot({path:stem+'-hub.png',animations:'disabled'});
  const data=await tiles.evaluateAll(nodes=>({theme:document.documentElement.dataset.theme,width:document.documentElement.scrollWidth,items:nodes.map(n=>{const b=n.getBoundingClientRect();return [n.textContent,b.x,b.y,b.width,b.height,n.querySelectorAll('svg').length]})}));
  assert.equal(data.theme,theme);assert(data.width<=width);assert.equal(data.items.length,9);
  for(const [,x,y,w,h,icons] of data.items)assert(x>=0&&w>0&&h>0&&x+w<=width+1&&icons===1);
  results.push(data);
  await tiles.first().click();
  await page.locator('dialog.sp-guest-dialog[open]').waitFor();
  await page.screenshot({path:stem+'-guest.png',animations:'disabled'});
  await ctx.close();
 }
 if(phase!=='before')fs.writeFileSync(path.join(dir,phase+'-geometry.json'),JSON.stringify(results));
}
module.exports=inspect;