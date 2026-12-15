'use strict';
const assert=require('node:assert/strict');
const {chromium}=require('../agent-test/node_modules/playwright');
const {inspectPage,captureVisualSnapshot,captureSnapshot}=require('../agent-test/agent_universal');
const {buildPrompt}=require('../agent-test/agent_prompts');
const {sharedBrowser}=require('../agent-test/shared_browser');

(async()=>{
 const browser=await chromium.launch();
 try{
  const page=await browser.newPage({viewport:{width:1280,height:800}});
  await page.route('**/*',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:
   '<input type=email><input type=password><input autocomplete=one-time-code><button onclick="document.body.innerHTML=\'Home\'">登录</button>'}));
  await page.goto('https://example.test/login');
  let state,publicFrames=0;
  const states=[];
  const control=sharedBrowser(page,s=>{states.push(s);state=s},async()=>{
   publicFrames++;
   return captureVisualSnapshot(page,await captureSnapshot(page),true);
  },inspectPage);
  control.setProgress('thinking');
  const send=(action,extra={})=>control.request({action,revision:state.revision,...extra});
  assert.equal((await send('frame')).error,'unavailable');
  await send('take');
  async function frame(){
   await page.waitForTimeout(320);
   const result=await send('frame');
   assert.ok(result.image);
   return result.frame;
  }
  async function fill(selector,text,kind){
   await page.locator(selector).focus();
   const field=await send('field',{frame:await frame()});
   assert.equal(field.kind,kind);
   assert.equal(field.origin,'https://example.test');
   assert.equal((await send('fill',{id:field.id,text})).status,'manual');
   assert.equal((await send('fill',{id:field.id,text})).error,'field');
  }
  const first=await frame();
  await send('click',{frame:first,x:20/1280,y:16/800});
  const immediate=await send('field',{frame:null});
  assert.equal(immediate.kind,'account','focus survives a frame refresh');
  await fill('input[type=email]','demo@example.test','account');
  await fill('[type=password]','fakePassword!*','password');
  await fill('[autocomplete]','592631','code');
  assert.equal(publicFrames,1);
  const secrets=/demo@example|fakePassword|592631/;
  let review=await send('review');
  assert.doesNotMatch(JSON.stringify([review,states]),secrets);
  assert.equal((await send('resume',{id:review.id,choices:[0,2,2,2]})).error,'protected');
  const rect=await page.locator('button').boundingBox();
  await send('click',{frame:await frame(),x:(rect.x+4)/1280,y:(rect.y+6)/800});
  await page.goto('https://example.test/home');
  await page.setContent('<textarea placeholder="人设"></textarea><input name=unknown><p id=echo></p>');
  await fill('textarea','我是凯撒的女朋友','persona');
  await fill('input','hidden-draft','field');
  review=await send('review');
  assert.equal(review.entries[5].value,'我是凯撒的女朋友');
  assert.doesNotMatch(JSON.stringify(review),/hidden-draft/);
  const resume=choices=>send('resume',{id:review.id,choices:[0,...choices]});
  assert.equal((await resume([0,1,1,1,2,0])).error,'protected');
  await page.locator('input').fill('');
  assert.equal((await resume([0,1,1,1,1,0])).error,'protected');
  await page.locator('#echo').evaluate(e=>e.textContent='echo fakePassword!* now');
  assert.equal((await resume([0,1,1,1,2,0])).error,'protected');
  await page.locator('#echo').evaluate(e=>e.textContent='welcome');
  assert.equal((await resume([0,1,1,1,2,0])).status,'active');
  const summary=control.consumeReturn();
  assert.match(summary,/password.*verification code.*Clicked sign in.*我是凯撒的女朋友/);
  assert.doesNotMatch(summary,/account|hidden-draft/);
  const prompt=buildPrompt(await captureSnapshot(page),null,'zh-CN','zh-CN',{history:[summary]});
  assert.doesNotMatch(prompt,secrets);
  await page.locator('#echo').evaluate(e=>e.textContent='saved hidden-draft');
  assert.equal(await control.safe(),false);
  await page.waitForTimeout(320);
  assert.equal((await send('frame')).error,'unavailable');
  assert.equal(publicFrames,1);
  console.log('PASS login preview, field tokens, redacted summary, opt-in persona, reflected values and handoff');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
