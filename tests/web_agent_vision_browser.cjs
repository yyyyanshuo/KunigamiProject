// Local fixtures only. No web requests or model credentials required.
const {chromium} = require('../agent-test/node_modules/playwright');
const {captureSnapshot, captureVisualSnapshot} = require('../agent-test/agent_universal');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const source = fs.readFileSync(require.resolve('../templates/chat.html'),'utf8');
const dialog = source.slice(source.indexOf('  function chooseAgentVision'),source.indexOf('  async function triggerAgent'));

(async () => {
  const browser = await chromium.launch({headless:true});
  try {
    const page = await browser.newPage({viewport:{width:1280,height:800}});
    await page.route('**/*',route=>route.fulfill({contentType:'text/html',body:'<html><body></body></html>'}));
    await page.goto('https://example.test/demo?query=private');
    await page.setContent('<canvas></canvas><button hidden>Secret</button><button>Play</button><input value="hello"><input hidden placeholder="recovery code">');
    const snapshot = await captureSnapshot(page,'en');
    assert.match(snapshot.inputs,/value="hello"/);
    assert.equal(snapshot.buttons,'btn-0 Play');
    assert.doesNotMatch(JSON.stringify(snapshot),/private|Secret|recovery|FPS/);
    const draw = color=>page.evaluate(c=>{
      const ctx=document.querySelector('canvas').getContext('2d');
      ctx.fillStyle=c;
      ctx.fillRect(0,0,200,100);
    },color);
    await draw('red');
    const first = await captureVisualSnapshot(page,snapshot);
    assert.ok(first?.startsWith('/9j'));
    await draw('blue');
    const second = await captureVisualSnapshot(page,snapshot);
    assert.ok(second && first!==second);
    await page.setContent('<style>input,textarea,[contenteditable]{display:block;box-sizing:border-box;background:#fff;height:48px;width:420px;margin:0}</style>'+
      '<input id="chat" value="hello"><input type="password" value="hidden-pass">'+
      '<input autocomplete="one-time-code" value="543216"><textarea aria-label="API key">hidden-key</textarea>'+
      '<input type="search" value="search-test"><input name="recovery_code" value="hidden-recovery">'+
      '<input autocomplete="cc-number" value="hidden-card"><div contenteditable="true" aria-label="密码">hidden-editor</div>'+
      '<textarea id="persona">role prompt</textarea><input value="sk-proj-0123456789abcdef">'+
      '<input id="auth" value="hidden-labelled"><label for="auth">認証コード</label>');
    const mixed=await captureSnapshot(page);
    assert.match(mixed.inputs,/hello/);
    assert.match(mixed.inputs,/search-test/);
    assert.match(mixed.inputs,/role prompt/);
    assert.doesNotMatch(JSON.stringify(mixed),/hidden-|543216|sk-proj-/);
    for(const preview of [true,false]){
      const frame=await captureVisualSnapshot(page,mixed,preview);
      assert.ok(frame,'mixed page must remain viewable');
      const visible=await page.evaluate(async jpeg=>{
        const img=new Image();
        img.src='data:image/jpeg;base64,'+jpeg;
        await img.decode();
        const canvas=document.createElement('canvas');
        canvas.width=img.width;canvas.height=img.height;
        const ctx=canvas.getContext('2d');
        ctx.drawImage(img,0,0);
        return Array.from(document.querySelectorAll('input,textarea,[contenteditable]'),el=>{
          const box=el.getBoundingClientRect();
          return ctx.getImageData(box.right-60,box.y+23,1,1).data[0]>190;
        });
      },frame);
      assert.deepEqual(visible,[true,false,false,false,true,false,false,false,true,false,false]);
    }
    const {executeCommands}=require('../agent-test/agent_universal');
    assert.equal((await executeCommands(page,'[TYPE:ID:auth|demo]')).success,false);
    assert.equal(await page.locator('#auth').inputValue(),'hidden-labelled');
    assert.equal((await executeCommands(page,'[TYPE:ID:chat|new draft]')).success,true);
    assert.match((await captureSnapshot(page)).inputs,/new draft/);
    await page.locator('#persona').fill('x'.repeat(500));
    const limited=await captureSnapshot(page);
    assert.match(limited.inputs,/length=500/);
    assert.equal(limited.inputs.match(/x+/g).at(-1).length,300);
    await page.setContent('<input type="text" placeholder="Search">'.repeat(8));
    await page.evaluate(()=>document.querySelectorAll('input').forEach(el=>el.value='z'.repeat(500)));
    assert.equal((await captureSnapshot(page)).inputs.match(/z/g).length,1200);
    await page.goto('https://example.test/checkout');
    await page.setContent('<input value="never-shared">');
    const protectedPage=await captureSnapshot(page);
    assert.doesNotMatch(protectedPage.inputs,/never-shared/);
    assert.equal(await captureVisualSnapshot(page,protectedPage),undefined);

    await page.addScriptTag({content:'const currentUserId=1,SakiI18n={ui:()=> "example.test"};\n'+dialog});
    for(const [lang,label] of [['zh-CN','按需视觉'],['en','Images on demand'],['ja','必要なときに画像を取得']]){
      await page.evaluate(lang=>{
        document.documentElement.lang=lang;
        window.choice=chooseAgentVision('https://example.test/');
      },lang);
      assert.ok((await page.locator('dialog').innerText()).includes(label));
      assert.equal(await page.locator('dialog :checked').inputValue(),lang==='zh-CN'?'text':'demand');
      await page.locator('dialog input[value=demand]').check();
      await page.locator('dialog button[value=start]').click();
      assert.equal(await page.evaluate(()=>window.choice),'demand');
    }
    await page.evaluate(()=>{window.choice=chooseAgentVision('https://example.test/')});
    await page.keyboard.press('Escape');
    assert.equal(await page.evaluate(()=>window.choice),null);
    console.log('PASS canvas frames, ordinary drafts, mixed sensitive field pixels, limits, credentials, language, preferences and cancel');
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
