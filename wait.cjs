'use strict';
const assert=require('node:assert/strict');
const host='https://sparky-project.online/api/public/release';
(async()=>{
 const limit=Date.now()+720000;
 while(Date.now()<limit){
  const r=await fetch(host,{signal:AbortSignal.timeout(10000),redirect:'error',headers:{'Cache-Control':'no-cache'}});
  assert.equal(r.status,200);
  const x=await r.json();assert(x.sourceVerified);
  if(x.commit==='16079133a3d6d5e5720baa9901c658fe0402e911')return;
  assert.equal(x.commit,'90254a7734415724f7b515de0145ba267087ddad');
  await new Promise(resolve=>setTimeout(resolve,4500));
 }
 throw Error('Timed out waiting for expected public revision');
})().catch(err=>{console.error(err.message);process.exitCode=1;});
