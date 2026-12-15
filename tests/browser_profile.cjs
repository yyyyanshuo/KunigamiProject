'use strict';
const assert=require('node:assert/strict');
const {chromium}=require('../agent-test/node_modules/playwright');
const profile=require('../agent-test/browser_profile');
(async()=>{
 const browser=await chromium.launch();
 const job={id:'test',step_token:'test',char_id:'demo',cookie:'internal=private'};
 let state=null,errors=0;
 global.fetch=async(url,options)=>{
   const data=JSON.parse(options.body);
   assert.equal(data.step_token,job.step_token);
   if(data.action==='save' && data.state)state=data.state;
   return {ok:true,json:async()=>({state})};
 };
 async function open(){
   const store=profile(job,'http://127.0.0.1:8010',()=>errors++);
   const context=await store.open(browser,{serviceWorkers:'block'});
   const page=await context.newPage();
   await page.route('**/*',r=>r.fulfill({body:'<title>Game</title>',contentType:'text/html'}));
   await page.goto('https://game.example/play');
   store.start(page);
   return {page,store,context};
 }
 try{
   const a=await open();
   await a.page.evaluate(async()=>{
     localStorage.theme='blue';
     document.cookie='session=demo; Secure';
     await new Promise(resolve=>{
       const req=indexedDB.open('game',1);
       req.onupgradeneeded=()=>req.result.createObjectStore('progress').put(12,'score');
       req.onsuccess=()=>{req.result.close();resolve()};
     });
   });
   await a.store.finish();
   await a.context.close();
   const b=await open();
   assert.deepEqual(await b.page.evaluate(async()=>[document.cookie,localStorage.theme,await new Promise(resolve=>{
     const req=indexedDB.open('game');
     req.onsuccess=()=>{
       const read=req.result.transaction('progress').objectStore('progress').get('score');
       read.onsuccess=()=>resolve(read.result);
     };
   })]),['session=demo','blue',12]);
   await b.store.finish();
   assert.equal(errors,0);
   global.fetch=async()=>({ok:false});
   const c=await open();
   assert.equal(await c.page.evaluate(()=>document.cookie),'');
   await c.store.finish();
   assert.equal(errors,1);
   console.log('PASS restored cookies, localStorage and IndexedDB, isolated fallback');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
