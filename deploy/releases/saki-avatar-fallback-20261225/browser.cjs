const fs = require('node:fs'), http = require('node:http'), assert = require('node:assert/strict');
const { chromium } = require('../../../agent-test/node_modules/playwright');
const read = n => fs.readFileSync(n, 'utf8');
const root = process.argv[2] || '.';
const user = process.argv[3] === 'profile';
const page = read(root+'/templates/'+(user?'profile':'memory')+'.html').replaceAll('\r','');
const handler = page.slice(page.indexOf(user?'async function uploadUserAvatar':'async function uploadAvatar'),page.indexOf(user?'// 2. 渲染 UI (把缓存':'function copyText('));
const photo = fs.readFileSync('static/default_avatar.png');
let received, mime, retry;
const calls=[];
const server = http.createServer((req,res)=>{
  if(req.url===(user?'/api/upload_user_avatar':'/api/demo/upload_avatar')){
    mime=req.headers['content-type'];
    const chunks=[];
    req.on('data',d=>chunks.push(d));
    req.on('end',()=>{
      received=Buffer.concat(chunks);
      calls.push(mime);
      if (mime.startsWith('multipart/')) {
        assert(received.includes(photo));
        if (retry) {
          res.statusCode=400;
          res.end(JSON.stringify({code:'avatar_missing'}));
          return;
        }
      }
      setTimeout(()=>res.end(JSON.stringify({status:'success',url:'/saved.png'})),250);
    });
  } else if(req.url==='/saved.png') res.end(photo);
  else if(req.url.endsWith('.js')){
    res.setHeader('Content-Type','application/javascript');
    res.end(req.url==='/sw.js'?read(root+'/static/sw.js'):'');
  } else {
    res.setHeader('Content-Type','text/html; charset=utf-8');
    res.end('<img id="view-avatar"><img id="edit-avatar-preview"><img id="user-avatar-img"><small id="avatar-upload-status"></small><div id="'+(user?'container-user':'module-meta')+'" ><button class="btn-save">Save</button></div><input type=file onchange="'+(user?'uploadUserAvatar':'uploadAvatar')+'(this)" ><script>const charId=\'demo\';const SakiI18n={t:s=>s};'+read('static/auth-guard.js')+'\n'+read(root+'/static/avatar-upload.js')+'\n'+handler+'</script>');
  }
});
server.listen(0,'127.0.0.1',async()=>{
  let browser;
  try {
    browser=await chromium.launch({executablePath:process.env.KUNIGAMI_BROWSER_EXECUTABLE || undefined});
    const p=await browser.newPage({viewport:{width:390,height:844},isMobile:true});
    await p.goto('http://127.0.0.1:'+server.address().port);
    await p.evaluate(async()=>{await navigator.serviceWorker.register('/sw.js');await navigator.serviceWorker.ready});
    await p.waitForFunction(()=>!!navigator.serviceWorker.controller);
    for (retry of [false,true]) {
      calls.length=0;
      await p.setInputFiles('input',{name:'相册.png',mimeType:'image/png',buffer:photo});
      assert(await p.isDisabled('button'));
      await p.waitForFunction(()=>!document.querySelector('button').disabled,null,{timeout:5000});
      assert.equal(calls.length,retry?2:1);
      assert(calls[0].startsWith('multipart/form-data; boundary='));
      if(retry){
        assert.equal(mime,'application/octet-stream');
        assert.deepEqual(received,photo);
      }
      assert(await p.locator('img[src="/saved.png"]').count());
    }
    console.log('BROWSER_OK',photo.length);
  } finally {if(browser)await browser.close();server.close()}
});