const { chromium } = require('../agent-test/node_modules/playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const html = fs.readFileSync('templates/chat.html','utf8');
const part = (a,b) => html.slice(html.indexOf(a),html.indexOf(b,html.indexOf(a)));
const out = process.env.BATCH_OUTPUT;
(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL || undefined});
  try {
    const page=await browser.newPage({viewport:{width:390,height:844},hasTouch:true,isMobile:true,deviceScaleFactor:2});
    const errors=[];
    page.on('pageerror',e=>{console.error(e);errors.push(e);});
    page.setDefaultTimeout(8000);
    await page.setContent('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
      part('<style>','</style>')+'</style><style>'+part('#export-capture-target,','</style>')+'</style>'+
      part('<header class="chat-header">','</header>')+'</header><div id="chatContainer" class="chat-container"></div>'+
      part('<div class="input-container">','</div>')+'</div>'+
      part('<div class="ai-disclosure ai-disclosure--chat"','</div>')+'</div>'+
      part('<div id="exportResultModal"','<div id="searchModal"'));
    for(const name of ['ai-disclosure','chat-batch']) await page.addStyleTag({path:'static/'+name+'.css'});
    for(const name of ['vendor/html2canvas-1.4.1.min','chat-png','chat-batch']) await page.addScriptTag({path:'static/'+name+'.js'});
    await page.addScriptTag({content:`
      const SakiI18n={t:s=>s},currentConfig={name:'小满'},exportLyrics=new Map();
      const recordDateKey=()=>'2026年12月18日',recordWeekday=()=>'金',waitForSelectedVoiceCallCards=async()=>{};
      const chatContainer=document.getElementById('chatContainer'), isSelectionMode=true;
      let batchExport;
      function updateSelectCount(){}
      const exportResultModal=document.getElementById('exportResultModal');
      ${part('const resetChatSelection =','function updateSelectCount()')}
      ${part('function switchExportTab(tab)','// 【转发】')}
      ${part('const imageResult = document','async function snapshotMemory')}
    `});
    await page.evaluate(()=>{
      document.body.classList.add('selection-mode');
      document.querySelector('.header-name').textContent=currentConfig.name;
      const messages=['下班了吗？','刚走出地铁站，怎么啦？','抬头看一下。','哇，今天的月亮好圆！','我刚刚也在看。','所以你特意叫我出来看月亮？','嗯。隔着这么远，也能一起看。','那就站一会儿吧。','好，等你先说晚安。'];
      const avatar=i=>'data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80"><rect width="80" height="80" fill="'+(i%2?'#fbe2d5':'#dbe6fa')+'"/><text x="40" y="56" font-size="45" text-anchor="middle">'+(i%2?'🌷':'🌙')+'</text></svg>');
      chatContainer.innerHTML=messages.map((msg,i)=>{
        const who=i%2?'user':'assistant';
        return '<div class="message-group '+who+'" data-timestamp="2026-12-18"><div class="message-content-row"><img class="avatar-img" src="'+avatar(i)+'"><div class="bubble-stack"><div class="message-wrapper '+who+'"><div class="bubble">'+msg+'</div></div></div></div></div>';
      }).join('');
    });
    const first=page.locator('#chatContainer .message-group');
    await first.first().click();
    await first.last().click({modifiers:['Shift']});
    await page.evaluate(()=>exportResultModal.style.display='flex');
    const modal=page.locator('#exportResultModal > div').first();
    const initial=await modal.boundingBox();
    await page.tap('#tabBatchBtn');
    assert.deepEqual(await modal.boundingBox(),initial);
    const groups=page.locator('#batchList .message-group');
    assert.equal(await groups.count(),9);
    await groups.first().tap();
    await groups.nth(3).click({modifiers:['Shift']});
    assert.equal(await page.locator('.batch-picked').count(),4);
    await page.tap('#batchNext');
    await groups.nth(3).tap();
    await groups.nth(6).scrollIntoViewIfNeeded();
    const box=await groups.nth(6).boundingBox();
    const cdp=await page.context().newCDPSession(page);
    async function touch(type,x,y) {
      await cdp.send('Input.dispatchTouchEvent',{type,touchPoints:type==='touchEnd'?[]:[{x,y}]});
    }
    await touch('touchStart',box.x+40,box.y+10);
    await page.waitForTimeout(680);
    await touch('touchEnd');
    assert.equal(await page.locator('.batch-picked').count(),4);
    const top=await page.evaluate(()=>batchList.scrollTop);
    await page.tap('#tabTextBtn');
    await page.tap('#tabBatchBtn');
    assert.equal(await page.evaluate(()=>batchList.scrollTop),top);
    assert.equal(await page.locator('.batch-picked').count(),4);
    await page.waitForTimeout(400);
    if(out) await page.screenshot({path:out+'/selection.png',scale:'css'});
    await page.tap('#batchNext');
    await groups.nth(6).tap();
    await groups.last().click({modifiers:['Shift']});
    await page.evaluate(()=>{
      Object.defineProperty(navigator,'clipboard',{value:{write:async items=>{
        window.copied=await items[0].getType('image/png');
      }}});
      window.ClipboardItem ||= class {constructor(data){this.getType=type=>data[type]}};
      navigator.canShare=({files})=>files.length>0;
      navigator.share=async ({files})=>{window.sent=files.map(f=>f.name);throw new DOMException('', 'AbortError');};
    });
    await page.tap('#batchFinish');
    await page.waitForSelector('#batchSave:visible');
    assert.equal(await page.locator('#batchTitle').textContent(),'3 / 3');
    await touch('touchStart',60,330);
    for (let i=1;i<=8;i++) {
      await page.waitForTimeout(35);
      await touch('touchMove',60+i*24,334);
    }
    await touch('touchEnd');
    await page.waitForFunction(()=>batchTitle.textContent==='2 / 3');
    const url=await page.evaluate(()=>batchPicture.src);
    await page.tap('#tabImageBtn');
    await page.waitForSelector('#exportImageResult:visible');
    await page.tap('#tabBatchBtn');
    assert.equal(await page.evaluate(()=>batchPicture.src),url);
    assert.equal(await page.locator('#batchTitle').textContent(),'2 / 3');
    await page.evaluate(()=>batchPicture.decode());
    await page.waitForTimeout(400);
    if(out) await page.screenshot({path:out+'/preview.png',scale:'css'});
    await page.tap('#batchShare');
    assert.deepEqual(await page.evaluate(()=>window.sent),['chat_001.png','chat_002.png','chat_003.png']);
    async function assertMenu(action,down) {
      const group=await page.locator('#batch'+action+'Group').boundingBox();
      const menu=await page.locator('#batch'+action+'Options').boundingBox();
      assert.ok(menu.y>=0 && menu.y+menu.height<=page.viewportSize().height);
      assert.ok(down ? menu.y>=group.y+group.height : menu.y+menu.height<=group.y);
      assert.ok(await page.locator('#batch'+action+'Options').evaluate(node=>{
        const r=node.getBoundingClientRect();
        return node.contains(document.elementFromPoint(r.left+18,r.bottom-16));
      }));
    }
    await page.tap('#batchShareGroup .batchArrow');
    await assertMenu('Share',true);
    await page.waitForTimeout(400);
    if(out) await page.screenshot({path:out+'/share-options.png',scale:'css'});
    await page.tap('#batchShareOptions [data-scope=current]');
    assert.equal(await page.locator('#batchShare').textContent(),'分享当前');
    await page.tap('#batchShare');
    assert.deepEqual(await page.evaluate(()=>window.sent),['chat_002.png']);
    const download=page.waitForEvent('download');
    await page.tap('#batchDownload');
    const file=await download;
    assert.equal(file.suggestedFilename(),'chat_images.zip');
    if(out) await file.saveAs(out+'/chat_images.zip');
    await page.tap('#batchDownloadGroup .batchArrow');
    await assertMenu('Download',true);
    await page.setViewportSize({width:375,height:667});
    await page.waitForTimeout(400);
    await assertMenu('Download',false);
    if(out) await page.screenshot({path:out+'/download-options.png',scale:'css'});
    await page.tap('#batchDownloadOptions [data-scope=current]');
    await page.setViewportSize({width:390,height:844});
    const one=page.waitForEvent('download');
    await page.tap('#batchDownload');
    assert.equal((await one).suggestedFilename(),'chat_002.png');
    await page.tap('#batchCopy');
    await page.waitForFunction(()=>window.copied);
    assert.ok(await page.evaluate(async()=>window.copied.size===(await (await fetch(batchPicture.src)).blob()).size));
    await page.tap('#batchBack');
    assert.equal(await page.locator('.batch-picked').count(),4);
    await page.tap('.batchDelete');
    await page.tap('#batchFinish');
    await page.waitForSelector('#batchSave:visible');
    assert.equal(await page.locator('#batchTitle').textContent(),'2 / 2');
    await page.evaluate(()=>{
      navigator.canShare=({files})=>files.length===3;
      navigator.share=async ({files})=>{window.sent=files.map(f=>f.name);throw new DOMException('', 'AbortError');};
    });
    await page.tap('.batchDelete');
    await groups.first().tap();
    await page.tap('#batchFinish');
    await page.waitForSelector('#batchShare:visible');
    await page.tap('#batchShare');
    assert.deepEqual(await page.evaluate(()=>window.sent),['chat_001.png','chat_002.png','chat_003.png']);
    await page.tap('#batchClose');
    assert.equal(await page.locator('#chatContainer .selected').count(),9);
    assert.deepEqual(errors,[]);
    console.log('PASS range, touch, overlap, swipe, ZIP, edit, delete, isolation');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
