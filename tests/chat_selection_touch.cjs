const {chromium}=require('../agent-test/node_modules/playwright');
const fs=require('node:fs');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined});
 try {
  const page=await browser.newPage({viewport:{width:390,height:700},hasTouch:true,isMobile:true});
  const html=fs.readFileSync('templates/chat.html','utf8');
  await page.setContent('<meta name="viewport" content="width=device-width,initial-scale=1">'+html.slice(html.indexOf('<style>'),html.indexOf('</style>')+8)+'<div class="chat-container" id="chatContainer"></div>');
  await page.addStyleTag({path:'static/chat-batch.css'});
  await page.addScriptTag({path:'static/chat-batch.js'});
  await page.evaluate(()=>{
   document.body.classList.add('selection-mode');
   chatContainer.innerHTML=Array.from({length:25},(_,i)=>'<div class="message-group"><div class="bubble">Message number '+i+' 聊天文字</div></div>').join('');
   window.log=[];
   for(const type of ['touchstart','touchmove','touchcancel','contextmenu','selectstart','touchend','click'])
     document.addEventListener(type,()=>log.push(type),true);
   window.resetPick=SakiBatch.bindSelection(chatContainer,()=>document.body.classList.contains('selection-mode'),'selected',()=>{});
  });
  const cdp=await page.context().newCDPSession(page);
  const touch=(type,x,y)=>cdp.send('Input.dispatchTouchEvent',{type,touchPoints:type==='touchEnd'?[]:[{x,y}]});
  const bubbles=page.locator('.bubble');
  const state=()=>page.evaluate(()=>({selected:[...chatContainer.children].flatMap((el,i)=>el.classList.contains('selected')?[i]:[]),text:getSelection().toString(),events:log.slice(),css:getComputedStyle(document.querySelector('.bubble')).userSelect}));
  const clear=()=>page.evaluate(()=>{resetPick();document.querySelectorAll('.selected').forEach(el=>el.classList.remove('selected'));getSelection().removeAllRanges();log.length=0;});
  const results=[];
  for(const drift of [0,4]){
   await clear();
   await bubbles.first().tap();
   const box=await bubbles.nth(4).boundingBox();
   await touch('touchStart',box.x+36,box.y+20);
   await page.waitForTimeout(100);
   if(drift) await touch('touchMove',box.x+36+drift,box.y+20);
   await page.waitForTimeout(650);
   await touch('touchEnd');
   await page.waitForTimeout(100);
   results.push(await state());
  }
  await clear();
  await page.evaluate(()=>{
   const fire=(type,x)=>chatContainer.children[4].firstChild.dispatchEvent(new TouchEvent(type,{bubbles:true,cancelable:true,touches:type==='touchend'?[]:[new Touch({identifier:1,target:chatContainer,clientX:x,clientY:80})]}));
   chatContainer.children[0].click();
   fire('touchstart',50);fire('touchmove',53);
   window.endPress=()=>fire('touchend',53);
  });
  await page.waitForTimeout(680);
  await page.evaluate(()=>endPress());
  results.push(await state());
  console.log(results);
  for(const r of results){assert.deepEqual(r.selected,[0,1,2,3,4]);assert.equal(r.text,'');assert.equal(r.css,'none');}
  await clear();
  await bubbles.first().tap();
  await touch('touchStart',95,360);
  for(let i=1;i<=6;i++){
   await page.waitForTimeout(50);
   await touch('touchMove',95,360-i*30);
  }
  await touch('touchEnd');
  await page.waitForTimeout(550);
  assert.ok(await page.evaluate(()=>chatContainer.scrollTop>0));
  assert.deepEqual((await state()).selected,[0]);
  await clear();
  await page.evaluate(()=>{
   const card=chatContainer.children[1].firstChild;
   card.onclick=e=>{window.opened=true;e.stopPropagation()};
   card.click();
  });
  assert.deepEqual((await state()).selected,[1]);
  assert.equal(await page.evaluate(()=>!!window.opened),false);
  await page.evaluate(()=>{
   document.body.classList.remove('selection-mode');
   chatContainer.children[1].firstChild.click();
  });
  assert.equal(await page.evaluate(()=>window.opened),true);
  assert.notEqual((await state()).css,'none');
  console.log('PASS scroll, card click, exit selection');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
