const fs = require('node:fs'), http = require('node:http'), assert = require('node:assert/strict');
const { chromium } = require('../../../agent-test/node_modules/playwright');
const read = n => fs.readFileSync(n, 'utf8');
const root = process.argv[2] || '.';
const page = read(root+'/templates/profile.html');
const handler = page.slice(page.indexOf('async function uploadUserAvatar'),page.indexOf('// 2. 渲染 UI (把缓存'));
const photo = fs.readFileSync('static/default_avatar.png');
let received, mime;
const server = http.createServer((req,res)=>{
  if(req.url==='/api/upload_user_avatar'){
    mime=req.headers['content-type'];
    const chunks=[];
    req.on('data',d=>chunks.push(d));
    req.on('end',()=>{
      received=Buffer.concat(chunks);
      setTimeout(()=>res.end(JSON.stringify({status:'success',url:'/saved.png'})),250);
    });
  } else if(req.url==='/saved.png') res.end(photo);
  else if(req.url.endsWith('.js')){
    res.setHeader('Content-Type','application/javascript');
    res.end(req.url==='/sw.js'?read(root+'/static/sw.js'):'');
  } else {
    res.setHeader('Content-Type','text/html; charset=utf-8');
    res.end('<img id="user-avatar-img"><small id="avatar-upload-status"></small><div id="container-user"><button class="btn-save">Save</button></div><input type=file onchange="uploadUserAvatar(this)"><script>const SakiI18n={t:s=>s};'+read('static/auth-guard.js')+'\n'+handler+'</script>');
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
    await p.setInputFiles('input',{name:'手机照片.png',mimeType:'image/png',buffer:photo});
    assert(await p.isDisabled('button'));
    await p.waitForSelector('img[src="/saved.png"]',{timeout:5000});
    assert.equal(mime,'application/octet-stream');
    assert.deepEqual(received,photo);
    assert(!(await p.isDisabled('button')));
    console.log('BROWSER_OK',photo.length);
  } finally {if(browser)await browser.close();server.close()}
});