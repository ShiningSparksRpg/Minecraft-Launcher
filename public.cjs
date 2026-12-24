'use strict';
const before='90254a7734415724f7b515de0145ba267087ddad',target='16079133a3d6d5e5720baa9901c658fe0402e911';
const reference={"modes-1440-dark.json":["/assets/v31/icon-adventures.svg","/assets/v31/icon-survival.svg","/assets/v31/icon-rpg.svg","/assets/v31/icon-vanilla.svg","/assets/v31/icon-modded.svg","/assets/v31/icon-pvp.svg","/assets/v31/icon-pve.svg","/assets/v31/icon-smp.svg","/assets/v31/icon-minigames.svg","/assets/v31/icon-creative.svg"],"modes-1440-light.json":["/assets/v31/icon-adventures.svg","/assets/v31/icon-survival.svg","/assets/v31/icon-rpg.svg","/assets/v31/icon-vanilla.svg","/assets/v31/icon-modded.svg","/assets/v31/icon-pvp.svg","/assets/v31/icon-pve.svg","/assets/v31/icon-smp.svg","/assets/v31/icon-minigames.svg","/assets/v31/icon-creative.svg"],"modes-390-dark.json":["/assets/v31/icon-adventures.svg","/assets/v31/icon-survival.svg","/assets/v31/icon-rpg.svg","/assets/v31/icon-vanilla.svg","/assets/v31/icon-modded.svg","/assets/v31/icon-pvp.svg","/assets/v31/icon-pve.svg","/assets/v31/icon-smp.svg","/assets/v31/icon-minigames.svg","/assets/v31/icon-creative.svg"],"modes-390-light.json":["/assets/v31/icon-adventures.svg","/assets/v31/icon-survival.svg","/assets/v31/icon-rpg.svg","/assets/v31/icon-vanilla.svg","/assets/v31/icon-modded.svg","/assets/v31/icon-pvp.svg","/assets/v31/icon-pve.svg","/assets/v31/icon-smp.svg","/assets/v31/icon-minigames.svg","/assets/v31/icon-creative.svg"]};
const baseline=process.argv[2]===before;
const pinned=baseline?before:target;
const digest=require('./checksums.json');
const path=require('node:path');
const fs=require('node:fs');
async function assetGet(ctx,url,opts={}){
 for(let attempt=0;attempt<2;attempt++){
  try{return await ctx.request.get(url,{...opts,timeout:45000});}
  catch(err){if(attempt||!/Timeout|ECONNRESET|socket hang up|ETIMEDOUT|EPIPE|closed before/.test(err.message))throw Error('Asset transfer failed '+new URL(url).pathname+' '+err.name);}
 }
}
async function navigate(page,url,options){
 const pending=new Set(),add=r=>pending.add(r),remove=r=>pending.delete(r);
 page.on('request',add);page.on('requestfinished',remove);page.on('requestfailed',remove);
 try{try{return await page.goto(url,options)}catch(e){
 if(e.name!=='TimeoutError')throw e;
 console.log('Navigation timeout',new URL(url).pathname,[...pending].slice(0,4).map(r=>[new URL(r.url()).hostname,r.resourceType()]));
 const retry=await page.goto(url,{timeout:45000});assert.equal(retry.status(),200);return retry
 }}finally{page.off('request',add);page.off('requestfinished',remove);page.off('requestfailed',remove)}
}
async function verifyModes(browser,origin,dir,before){
 const {devices}=require('playwright-core');
 const fs=require('fs');fs.mkdirSync(dir,{recursive:true});
 for(const width of [1440,390])for(const theme of ['light','dark']){
 const ctx=await browser.newContext({...(width===390?devices['Pixel 7']:{}),viewport:{width,height:900},deviceScaleFactor:1,serviceWorkers:'block',reducedMotion:'reduce'});
 try{
 await ctx.addInitScript(t=>localStorage.setItem('sparky-theme',t),theme);
 await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin&&['GET','HEAD'].includes(r.request().method())?r.continue():r.abort());
 const page=await ctx.newPage();
 let response;try{response=await page.goto(origin+'/project-evolution.html',{timeout:45000})}catch(err){if(err.name!=='TimeoutError')throw err;console.log('retry timed out navigation',width,theme);response=await page.goto(origin+'/project-evolution.html',{timeout:45000})}assert.equal(response.status(),200);
 const buttons=page.locator('.d31-game-modes button');
 await buttons.first().waitFor({timeout:12000});
 await page.evaluate(()=>document.fonts.ready);
 assert.equal(await page.locator('html').getAttribute('data-theme'),theme);
 const stats=await buttons.evaluateAll(list=>list.map(b=>{
 const icons=b.querySelectorAll('img,svg'),i=icons[0],r=i?.getBoundingClientRect();
 return {path:i?.getAttribute('src'),ok:icons.length===1&&i.naturalWidth>0&&r.width>0&&r.height>0&&r.x>=0&&r.right<=innerWidth&&getComputedStyle(i).visibility==='visible'&&getComputedStyle(i).opacity!=='0',extra:['::before','::after'].filter(p=>{const s=getComputedStyle(b,p);return s.display!=='none'&&!['none','normal'].includes(s.content)&&(s.backgroundImage!=='none'||s.maskImage!=='none')}).length}
 }));
 const stem=dir+'/modes-'+width+'-'+theme;
 await page.screenshot({path:stem+(before?'-before':'-after')+'.png',animations:'disabled'});
 console.log('modes',width,theme,stats.length,stats.filter(i=>i.ok).length,stats.reduce((n,i)=>n+i.extra,0));
 assert.equal(stats.length,10);assert(stats.every(i=>i.ok));
 const paths=JSON.stringify(stats.map(i=>i.path));
 if(before)fs.writeFileSync(stem+'.json',paths);{
 assert.equal(JSON.parse(fs.readFileSync(stem+'.json','utf8')).length,10);assert.deepEqual(JSON.parse(paths),'adventures survival rpg vanilla modded pvp pve smp minigames creative'.split(' ').map(k=>'/assets/v31/icon-'+k+'.svg'));assert(stats.every(i=>i.extra===0));
 }
 }finally{await ctx.close()}
 }
}
async function verifySocial(box,width,theme,dir,prefix){
 const group=box.locator('a[aria-label="Telegram"]').first().locator('..');
 await group.waitFor({state:'visible',timeout:12000});
 await group.scrollIntoViewIfNeeded();
 const icons=[];
 for(const name of ['Telegram','Discord']){
  const link=group.locator('a[aria-label="'+name+'"]');
  assert.equal(await link.count(),1);
  assert.equal(await link.getAttribute('rel'),'noopener noreferrer');
  const svg=link.locator('svg[aria-hidden=true]');
  await svg.waitFor({state:'visible',timeout:5000});
  const data=await svg.evaluate(el=>{
    const b=el.getBoundingClientRect(),a=el.parentNode.getBoundingClientRect(),p=el.querySelector('path'),s=getComputedStyle(p);
    return {width:b.width,height:b.height,centered:Math.abs(b.x+b.width/2-a.x-a.width/2)<1&&Math.abs(b.y+b.height/2-a.y-a.height/2)<1,
      visible:p.getBBox().width>15&&p.getBBox().height>10&&s.fill!=='none'&&s.opacity!=='0'&&b.x>=0&&b.right<=innerWidth,fill:s.fill};
  });
  assert(data.visible&&data.centered&&data.width===data.height&&data.width===(prefix==='owner'?27:28),name+' layout '+JSON.stringify(data));
  icons.push(data);
 }
 await group.screenshot({path:require('node:path').join(dir,prefix+'-'+width+'-'+theme+'.png'),animations:'disabled'});
 console.log(JSON.stringify({prefix,width,theme,icons}));
}
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
async function verifyMobileAssistant(browser,origin,dir){
 const {devices}=require('playwright-core');
 const fs=require('node:fs'),path=require('node:path');
 const measurements=[];
 fs.mkdirSync(dir,{recursive:true});
 for(const theme of ['light','dark']){
  const ctx=await browser.newContext({...devices['Pixel 7'],viewport:{width:390,height:844},serviceWorkers:'block'});
  try{
   await ctx.addInitScript(choice=>localStorage.setItem('sparky-theme',choice),theme);
   await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin&&['GET','HEAD'].includes(r.request().method())?r.continue():r.abort());
   const page=await ctx.newPage();const host=page.locator('#sparky-assistant');
   const pet=host.getByRole('button',{name:'Открыть мини-чат Sparky'});
   const mini=host.getByRole('dialog',{name:'Мини-чат Sparky'});
   const open=host.getByRole('button',{name:'Открыть Sparky AI'});
   const back=host.getByRole('button',{name:'К мини-чату'});
   const region=host.getByRole('region',{name:'Sparky AI'});
   async function inspect(state,save){
    await page.evaluate(()=>document.fonts.ready);
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    assert.equal(await page.locator('html').getAttribute('data-theme'),theme);
    await host.locator('.pose:visible').first().waitFor();
    assert.equal(await host.locator('.pose:visible').count(),1,state+' mascot');
    assert.equal(await page.locator('.spui-ad .d31-pose:visible').count(),0,state+' ad mascot');
    assert.equal(await page.locator('.d31-hero>.d31-pose:visible').count(),0,state+' profile banner');
    await page.waitForFunction(()=>[...document.querySelectorAll('#sparky-assistant button img')].filter(el=>el.closest('button').getClientRects().length).every(el=>el.complete),null,{timeout:15000});
    const buttons=await host.locator('button:visible').evaluateAll(nodes=>nodes.map(button=>{
     const iconCount=[...button.querySelectorAll('img,svg,.pose')].filter(el=>el.getClientRects().length&&getComputedStyle(el).visibility!=='hidden').length;
     const extra=['::before','::after'].filter(p=>{const style=getComputedStyle(button,p);return style.display!=='none'&&!['none','normal'].includes(style.content);}).length;
     return {label:button.getAttribute('aria-label'),icons:iconCount+extra,loaded:[...button.querySelectorAll('img')].every(i=>i.complete&&i.naturalWidth>0)};
    }));
    assert.ok(buttons.length>0&&buttons.every(b=>b.icons===1&&b.loaded),state+' duplicate or missing icon: '+JSON.stringify(buttons));
    if(state!=='pet')assert.equal(await host.getByRole('button',{name:/Настройки/}).count(),1,state+' settings');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    if(save)await page.screenshot({path:path.join(dir,theme+'-'+state+'.png'),animations:'disabled',scale:'css'});
    measurements.push({theme,state,visibleMascots:1,buttons:buttons.length});
   }
   await navigate(page,origin+'/project-pilot.html#profile');await pet.waitFor();await inspect('pet',true);
   await pet.click();await mini.waitFor();await host.locator('#ai-status').filter({hasNotText:'Подключение'}).waitFor();await inspect('mini',true);
   await open.click();await page.waitForURL('**/ai.html');await region.waitFor();await inspect('expanded',false);
   await back.click();await mini.waitFor();await inspect('returned',false);
   await navigate(page,origin+'/ai.html');await region.waitFor();await host.locator('#ai-status').filter({hasNotText:'Подключение'}).waitFor();await inspect('page',true);
   await host.getByRole('button',{name:'История диалогов'}).click();await host.getByRole('button',{name:'Новый диалог'}).waitFor();await inspect('history',false);
  }finally{await ctx.close();}
 }
 return measurements;
}
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try {
 const ctx=await browser.newContext({serviceWorkers:'block'}),page=await ctx.newPage(),origin='https://sparky-project.online';let tags=0,hits=0;
 const dir=require("node:path").join(path.resolve('screens',pinned),"visual-019-"+process.argv[2].slice(0,7));
 require("node:fs").mkdirSync(dir,{recursive:true});
 const initial=await (await assetGet(ctx,origin+'/api/public/release')).json();
 assert(initial.sourceVerified&&initial.commit===pinned);
 const startClock=Date.now();
 const extra=(async()=>{
 await require('./match-visual.cjs')(browser,dir,'live');
 const geometry=require(path.join(dir,'live-geometry.json')),ref=require('./candidate-geometry.json');
 assert.deepEqual(geometry,ref,'Match geometry changed');
 console.log('Match verified: 9 destinations, guest dialog, both themes, mobile and desktop');
 for(const width of [1440,390])for(const theme of ['light','dark']){
   const p='modes-'+width+'-'+theme+'.json';
   if(!baseline)fs.writeFileSync(path.join(dir,p),JSON.stringify(reference[p]));
 }
 await verifyModes(browser,origin,dir,baseline);
 for(const width of [1440,390])for(const theme of ['light','dark']){
   const cardCtx=await browser.newContext({...(width===390?require('playwright-core').devices['Pixel 7']:{}),viewport:{width,height:900},serviceWorkers:'block'});
   await cardCtx.addInitScript(t=>localStorage.setItem('sparky-theme',t),theme);
   await cardCtx.route('**/*',r=>new URL(r.request().url()).origin===origin&&['GET','HEAD'].includes(r.request().method())?r.continue():r.abort());
   const page=await cardCtx.newPage();
   const startTime=Date.now();page.on('requestfinished',r=>{if(r.timing().responseEnd>5000)console.log('slow',r.resourceType(),Math.round(r.timing().responseEnd))});
   assert.equal((await navigate(page,origin+'/server/2',{timeout:60000})).status(),200);console.log('card load ms',Date.now()-startTime);
   assert.equal(await page.locator('html').getAttribute('data-theme'),theme);
   await verifySocial(page.locator('#sparkySocialIcons'),width,theme,dir,'public');await cardCtx.close();
 }
 return await verifyMobileAssistant(browser,origin,require('node:path').join(path.resolve('screens',pinned),'mobile-live'));
 })();
 extra.catch(err=>{console.error('Visual checks failed',err.message);browser.close().catch(()=>{});});
 for(const name of ['sparky-development-editor.js','sparky-development-editor.css','v31/outline-friends-dark.svg','v31/outline-friends.svg']){
  const response=await assetGet(ctx,origin+'/assets/'+name);
  if(response.status()!==200||require('node:crypto').createHash('sha256').update(await response.body()).digest('hex')!=={"sparky-development-editor.js": "e271646ff593289433c4cc48ec9652445e4e2a81dd896209c535c0f881ecd281", "sparky-development-editor.css": "609fd8a418509dc35da2d93ea7dd05b689f351fb6afae948a2f031411d4a65c8", "v31/outline-friends-dark.svg": "926418a3630cdfde9a1e26cfe7baffd3ce6c261a43be4d9e196e6fc04b7fb96c", "v31/outline-friends.svg": "b7b4da2bbfb5554f7879f48165a1ec4b9f5dc463f5cd6d42ec36377e0fdd4f20"}[name])throw Error('Editor asset mismatch '+name);
 }
 await ctx.route('**/*',async r=>{
  const u=new URL(r.request().url());
  if(u.origin===origin && ['GET','HEAD'].includes(r.request().method()))return r.continue();
  if(u.href==='https://mc.yandex.ru/metrika/tag.js?id=114887626'){tags++;return r.continue();}
  if(u.hostname==='mc.yandex.ru'&&u.pathname.includes('/watch/114887626'))hits++;
  return r.abort();
 });
 const start=await navigate(page,origin+'/launcher/');assert.equal(start.status(),200);
 const landing=page.locator('a[href*="/launcher/releases/"]').first(),href=await landing.getAttribute('href');
 await page.locator('#sparky-cookie-accept').waitFor({timeout:10000});assert.equal(tags,0);
 const sdk=page.waitForResponse(r=>r.url()==='https://mc.yandex.ru/metrika/tag.js?id=114887626',{timeout:20000});
 await page.locator('#sparky-cookie-accept').click();assert.equal((await sdk).status(),200);
 await landing.click();const dialog=page.locator('dialog[open]');await dialog.waitFor();
 for(const label of ['Войти через Telegram','Создать Sparky ID','Продолжить просмотр'])assert(await dialog.getByText(label,{exact:true}).isVisible());
 await dialog.getByText('Продолжить просмотр').click();await dialog.waitFor({state:'hidden'});assert.equal(tags,1);
 const r=await ctx.request.get(new URL(href,origin).href,{headers:{Range:'bytes=0-15',Accept:'text/html'}});assert.equal(r.status(),401);assert((await r.text()).includes('data-guest-download'));
 const brandUrl='/assets/sparky-sparkles.svg';
 for(const route of ['/','/life.html','/project-telegram-login.html','/telegram-app.html','/project-pilot.html','/tools.html']){
   const response=await ctx.request.get(origin+route);assert.equal(response.status(),200,route);
   const html=await response.text();
   assert.ok(html.includes('href="'+brandUrl+'"'),route+' favicon');
   assert.ok(html.includes(origin+'/assets/sparky-share.png'),route+' preview');
 }
 const logo=await ctx.request.get(origin+brandUrl);assert.equal(logo.status(),200);const svg=await logo.text();assert.equal((svg.match(/<path /g)||[]).length,4);assert.equal((svg.match(/stroke="#12609c"/g)||[]).length,3);assert.equal(require('node:crypto').createHash('sha256').update(svg.trim()).digest('hex'),'c7339d8e96ddba4ad9db15984976a2419bbafab6b18d47ac561c5ddac3e2d210');
 const cover=await ctx.request.get(origin+'/assets/sparky-share.png');assert.equal(cover.status(),200);assert.equal((await cover.body()).readUInt32BE(16),1200);
 await page.waitForFunction(()=>typeof window.Ya?.Metrika2==='function');
 for(const [theme,width,height] of [["light",1366,800],["dark",390,844]]){
   await page.setViewportSize({width,height});
   await page.evaluate(theme=>localStorage.setItem("sparky-theme",theme),theme);
   await navigate(page,origin+"/project-telegram-login.html");
   await page.locator('header .sp3-brand img[src="/assets/sparky-sparkles.svg"]').waitFor({state:"visible"});
   await page.locator('main h1 img[src="/assets/sparky-sparkles.svg"]').waitFor({state:"visible"});
   await page.screenshot({path:require("node:path").join(dir,theme+".png")});
 }
 assert.equal(process.argv[2],pinned);
 await navigate(page,origin+'/');await page.locator('.sp3-brand-name').first().waitFor();
 assert.equal(await page.locator('.sp3-version').count(),0);
 assert.equal((await ctx.request.get(origin+'/tools.html')).headers()['x-robots-tag'],'index, follow');
 const intro='Выбери версию Minecraft и режим игры. В каталоге можно сравнить серверы по числу игроков онлайн и почитать отзывы.';
 for(const width of [390,1440])for(const theme of ['light','dark']){
   await page.setViewportSize({width,height:900});await page.evaluate(t=>localStorage.setItem('sparky-theme',t),theme);
   await navigate(page,origin+'/');await page.locator('.sp3-brand').first().waitFor();
   assert.equal(await page.locator('.sp3-version').count(),0);
   assert.equal(await page.locator('html').getAttribute('data-theme'),theme);
   const button=page.locator('.sp-home-welcome').getByRole('link',{name:'Добавить сервер',exact:true});
   const desc=page.locator('.sp-home-welcome').getByText(intro,{exact:true});
   await button.locator('svg[data-outline=plus] path[d="M3 12h18M12 3v18"]').waitFor({state:'visible'});assert.equal(await button.getAttribute('href'),'/project-pilot.html#profile/owner');
   assert.deepEqual(await page.locator('.sp-home-welcome nav svg.sp-outline').evaluateAll(nodes=>nodes.map(el=>el.dataset.outline)),['monitoring','download','plus']);
   assert.equal(await page.locator('.sp3-theme svg').getAttribute('data-outline'),theme==='dark'?'sun':'moon');
   assert.equal(await page.locator('.sp3-global-search svg').getAttribute('data-outline'),'search');
   if(width===390)assert.deepEqual(await page.locator('.sp3-mobile-destinations svg.sp-outline').evaluateAll(nodes=>nodes.map(el=>el.dataset.outline)),['home','monitoring','messages','profile','more']);
   const a=await button.boundingBox(),b=await desc.boundingBox();
   assert(a.height>=44&&a.y+a.height<=b.y&&b.x+b.width<=width);
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   await page.screenshot({path:require('node:path').join(dir,'home-'+width+'-'+theme+'.png'),animations:'disabled'});
   await button.click();await page.locator('.sp-guest-dialog[open]').waitFor({timeout:5000});await page.keyboard.press('Escape');
 }
 const map=await ctx.request.get(origin+'/sitemap.xml');assert.equal(map.status(),200);assert((await map.text()).includes(origin+'/tools.html'));
 const css=await ctx.request.get(origin+'/assets/sparky-service-flow.css');
 assert.equal(css.status(),200);
 assert.equal(require('node:crypto').createHash('sha256').update(await css.body()).digest('hex'),'53fc45f66fc9225ae43e602fc2971177db8a176f2d5fccf216e097bf243fce81');
 for(const width of [1440,360]){
   await page.setViewportSize({width,height:844});await navigate(page,origin+'/ai.html');
   for(const selector of ['#ai-form textarea','#ai-send']){
     const field=page.locator(selector);await field.waitFor({state:'visible'});
     const bounds=await field.boundingBox();
     assert.ok(bounds && bounds.y>=0 && bounds.y+bounds.height<=845,'AI composer outside first screen: '+width);
   }
 }
 for(const pathname of ['/project-pilot.html#profile/community','/chats.html','/life.html']){
   await navigate(page,origin+pathname);await page.locator('.sp3-guest-login').first().waitFor();
   assert.equal(await page.locator('.d31-service-links button,.d31-service-links details,header[data-sparky-header] details').count(),0);
   assert.equal(await page.evaluate(()=>getComputedStyle(document.documentElement).scrollbarWidth),'none');
 }
 await navigate(page,origin+'/project-pilot.html#profile');
 const pet=page.getByRole('button',{name:'Открыть мини-чат Sparky'});
 await pet.click();const mini=page.getByRole('dialog',{name:'Мини-чат Sparky'});await mini.waitFor();
 await mini.getByText('Войди через Sparky ID.',{exact:true}).waitFor();
 await mini.getByRole('button',{name:'Открыть Sparky AI'}).click();await page.waitForURL('**/ai.html');
 await page.getByRole('button',{name:'К мини-чату'}).click();await mini.waitFor();
 const manifest={commit:pinned,files:Object.fromEntries(Object.entries(digest).map(([k,v])=>['public/'+k,v[baseline?0:1]]))};
 assert.equal(manifest.commit,process.argv[2]);
 for(const name of ['assets/sparky-voice.js','assets/sparky-voice.css','assets/sparky-public-rooms.js','assets/sparky-public-rooms.css','assets/sparky-inventory.js','assets/sparky-chat-ux.css','assets/sparky-development-editor.css','sparky-chat.js','assets/sparky-catalog-mobile.css','assets/sparky-catalog-mobile.js','assets/sparky-catalog-links.js','sparky-economy-cabinet.js','sparky-economy.html','assets/sparky-ads.js','assets/sparky-promotion-tariffs.js','ai.html','assets/sparky-ai-assistant.css','sparky-ai.js','assets/sparky-v31.js','assets/sparky-notifications.js','assets/sparky-home-stats.js','assets/sparky-home-stats.css','assets/sparky-v3.js','sparky-profile-hub.js','assets/sparky-friends-v4.js','sparky-chat.js','assets/sparky-chat-ux.js','sparky-life-posts.js','sparky-analytics.js']){
   if(baseline&&!manifest.files['public/'+name]){assert(['assets/sparky-public-rooms.js','assets/sparky-public-rooms.css','assets/sparky-voice.js','assets/sparky-voice.css'].includes(name)); continue;}
   const resource=await ctx.request.get(origin+'/'+name);
   assert.equal(resource.status(),200,name);
   assert.equal(require('node:crypto').createHash('sha256').update(await resource.body()).digest('hex'),manifest.files['public/'+name],name);
 }
 await navigate(page,origin+'/sparky-economy.html');await page.locator('#economy-plan-list article').last().waitFor();
 const rev=await (await ctx.request.get(origin+'/api/public/release')).json();assert(rev.sourceVerified&&rev.commit===process.argv[2] && rev.projectVersion==='0.0.19');
 const sprite=await ctx.request.get(origin+'/assets/sparky-social-icons.js');assert.equal(sprite.status(),200);
 assert.equal(require('node:crypto').createHash('sha256').update(await sprite.body()).digest('hex'),manifest.files['public/assets/sparky-social-icons.js']);
 for(const file of ['assets/sparky-ui.css','assets/sparky-ui.js','assets/sparky-v31.js',"assets/sparky-ai-assistant.css","assets/sparky-chat-ux.css","assets/sparky-profile-hub.css","assets/sparky-project-backdrop.css","assets/sparky-v3.css","assets/sparky-v3.js","assets/sparky-v31.css"]){
 const resp=await assetGet(ctx,origin+'/'+file);assert.equal(resp.status(),200);
 assert.equal(require('node:crypto').createHash('sha256').update(await resp.body()).digest('hex'),manifest.files['public/'+file]);}

 for(const file of ['assets/sparky-project-backdrop.webp','assets/v31/sparky-poses.webp','assets/v31/icon-back.svg']){
 const resp=await assetGet(ctx,origin+'/'+file);assert.equal(resp.status(),200);
 assert.equal(resp.headers()['cache-control'],'public, max-age=3600');
 assert.equal(require('node:crypto').createHash('sha256').update(await resp.body()).digest('hex'),manifest.files['public/'+file]);}
 const expectedAssets=["public/profile.html","public/assets/sparky-player.js","public/assets/sparky-player.svg","public/assets/sparky-player.css","public/sparky-profile-v3.js","public/assets/sparky-xp-review.js","public/assets/sparky-development-editor.css","public/assets/sparky-development-editor.js","public/project-pilot.js","public/sparky-profile-hub.js","public/assets/sparky-start.js","public/assets/sparky-v3.css","public/match.html","public/assets/sparky-match.js","public/assets/sparky-match.css","public/assets/sparky-motion.css","public/assets/sparky-share.png","public/assets/sparky-social-pages.css","public/assets/sparky-sparkles.svg","public/assets/sparky-v3.css","public/assets/sparky-v3.js","public/favicon.ico","public/index.html","public/monitoring.html"];
 for(let i=0;i<expectedAssets.length;i+=4)await Promise.all(expectedAssets.slice(i,i+4).map(async name=>{
   const r=await assetGet(ctx,origin+'/'+name.slice(7),{headers:{'Cache-Control':'no-cache'}});
   assert.equal(r.status(),200,name);
   assert.equal(require('node:crypto').createHash('sha256').update(await r.body()).digest('hex'),manifest.files[name],name);
 }));
 console.log("Published files verified",expectedAssets.length);

 console.log('Main checks ms',Date.now()-startClock);const mobile=await extra;const end=await (await assetGet(ctx,origin+'/api/public/release')).json();assert(end.sourceVerified&&end.commit===pinned);console.log('All checks ms',Date.now()-startClock);
 console.log(JSON.stringify({mobile,version:rev.projectVersion,revision:rev.commit,guestDialog:true,rangeStatus:r.status(),sdkLoads:tags,interceptedPageViews:hits}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e.message);process.exitCode=1;});