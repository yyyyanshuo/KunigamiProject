const { chromium } = require('../agent-test/node_modules/playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const html = fs.readFileSync('templates/chat.html','utf8');
const section = (a,b) => html.slice(html.indexOf(a), html.indexOf(b,html.indexOf(a)));
(async () => {
  const browser = await chromium.launch({channel:process.env.CHROME_CHANNEL || undefined});
  try {
    const page = await browser.newPage({ viewport:{width:375,height:800} });
    page.on('pageerror', console.error);
    await page.setContent(section('<style>', '</style>') + '</style><style>' +
      section('#export-capture-target,','</style>') + '</style>' +
      section('<div id="exportResultModal"', '<div id="searchModal"') +
      section('<header class="chat-header">','</header>') + '</header><div id="messages"></div>' +
      section('<div class="input-container">','</div>') + '</div>' +
      section('<div class="ai-disclosure ai-disclosure--chat"', '</div>') + '</div>');
    await page.addScriptTag({path:'static/vendor/html2canvas-1.4.1.min.js'});
    await page.addScriptTag({path:'static/chat-png.js'});
    await page.addScriptTag({content:`
      const SakiI18n = {t:s=>s}, currentConfig = {name:'Test'}, exportLyrics = new Map();
      const recordDateKey = ()=>'2026', recordWeekday = ()=>'Thu', waitForSelectedVoiceCallCards = async()=>{};
      navigator.canShare = ()=>true;
      navigator.share = async ({files})=>{window.shared = files[0]; throw new DOMException('', 'AbortError')};
      let batchExport; const exportResultModal = document.getElementById('exportResultModal');
      exportResultModal.style.display = 'flex';
      ${section('function switchExportTab(tab)', '// 【转发】')}
      ${section('const imageResult = document', 'async function snapshotMemory')}
    `});
    for (const count of [1, 50, 200]) {
      await page.evaluate(count => {
        exportResultModal.style.display = 'flex';
        messages.innerHTML = Array.from({length:count},(_,i)=>
          '<div class="message-group selected ' + (i%2 ? 'user' : 'assistant') + '" data-timestamp="2026-01-01">' +
          '<div class="message-content-row"><img class="avatar-img" src="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=">' +
          '<div class="bubble-stack"><div class="message-wrapper ' + (i%2 ? 'user' : 'assistant') + '"><div class="bubble">' +
          i + ' 你好 hello! The quick brown fox jumps over the lazy dog. '.repeat(3) + '</div></div></div></div></div>').join('');
        switchExportTab('image');
      },count);
      await page.waitForFunction(()=> !exportImageResult.hidden || !retryImageBtn.hidden);
      const result = await page.evaluate(async () => {
        if (exportImageResult.hidden) throw Error(exportImageStatus.textContent);
        shareImageBtn.click();
        const img = exportImageResult;
        return [img.naturalWidth,img.naturalHeight,shared.type,shared.size, img.clientWidth];
      });
      console.log(count,result);
      assert.equal(result[0],860);
      assert.equal(result[2],'image/png');
      assert.ok(result[4] > 0 && result[4] <= 375);
      if(count===200) assert.ok(result[1]>32767);
      if (count === 1) {
        const download = page.waitForEvent('download');
        await page.click('#downloadImageBtn');
        const file = await download;
        assert.match(file.suggestedFilename(), /^chat_export_\d+\.png$/);
        assert.equal(fs.statSync(await file.path()).size,result[3]);
        const previous = await page.evaluate(() => {
          const previous = exportImageResult.src;
          switchExportTab('text');
          switchExportTab('image');
          if (previous !== exportImageResult.src) throw Error('Preview was regenerated');
          navigator.canShare = () => false;
          hideChatNameCheckbox.click();
          if (!exportImageResult.hidden || !downloadImageBtn.hidden) throw Error('Stale image');
          return previous;
        });
        await page.waitForFunction(()=> !exportImageResult.hidden || !retryImageBtn.hidden);
        assert.ok(await page.evaluate(old => !exportImageResult.hidden && exportImageResult.src !== old &&
          shareImageBtn.hidden && !downloadImageBtn.hidden, previous));
        await page.evaluate(()=>{navigator.canShare=()=>true; hideChatNameCheckbox.checked=false;});
      }
      if (count === 50) {
        // Compare every pixel, including the strip boundary, to one full canvas.
        const equal = await page.evaluate(async () => {
          const img = exportImageResult;
          const canvas = document.createElement('canvas');
          canvas.width = img.naturalWidth;
          canvas.height = img.naturalHeight;
          const ctx = canvas.getContext('2d', {willReadFrequently:true});
          ctx.drawImage(img, 0, 0);
          const pixels = () => ctx.getImageData(0, 0, canvas.width, canvas.height).data;
          const before = pixels();
          if (!before.some(v=>v < 100)) throw Error('Blank image');
          const original = window.CompressionStream;
          window.CompressionStream = undefined;
          const blob = await generateExportImageContent(false, new AbortController().signal);
          window.CompressionStream = original;
          const ref = await createImageBitmap(blob);
          ctx.clearRect(0,0,canvas.width,canvas.height);
          ctx.drawImage(ref,0,0);
          const after = pixels();
          // Chromium may round soft shadows differently on different canvas sizes.
          let changed = 0, maxDelta = 0;
          for (let i=0; i<before.length; i++) {
            if (before[i] === after[i]) continue;
            changed++;
            maxDelta = Math.max(maxDelta, Math.abs(before[i]-after[i]));
          }
          return {sameHeight:ref.height === canvas.height, changed:changed/before.length, maxDelta};
        });
        console.log('Reference comparison', equal);
        assert.ok(equal.sameHeight && equal.changed < 0.001 && equal.maxDelta <= 8);
      }
      await page.evaluate(()=>closeExportResult());
    }
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
