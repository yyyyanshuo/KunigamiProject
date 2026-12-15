const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const Module=require('node:module');
const root=fs.mkdtempSync(path.join(os.tmpdir(),'saki-agent-lifecycle-'));
process.env.SAKI_DATA_ROOT=root;
const {runUniversalAgent}=require('../agent-test/agent_universal');
const {messages}=require('../agent-test/agent_prompts');
test.after(()=>fs.rmSync(root,{recursive:true,force:true}));

for(const lang of ['ja','en','zh-CN']) {
  test(`task lifecycle keeps session out of browser and follows ${lang} with French replies`, async()=>{
    const originalLoad=Module._load, originalFetch=global.fetch;
    let closed=false, launchOptions, contextOptions, sent;
    const page={setDefaultTimeout(){},async goto(){},async waitForTimeout(){},async waitForLoadState(){},
      async evaluate(){return{url:'https://public.example',text:'Page content',inputs:'',buttons:''}}};
    const context={async route(){},async newPage(){return page},on(){}};
    const browser={async newContext(options){contextOptions=options;return context;},async close(){closed=true;}};
    Module._load=function(name,...args){
      if(name==='playwright')return{chromium:{async launch(options){launchOptions=options;return browser;}}};
      return originalLoad.call(this,name,...args);
    };
    global.fetch=async(url,options)=>{
      assert.equal(url,'http://127.0.0.1:8010/api/hero/agent/step');
      assert.equal(options.headers.Cookie,'session=synthetic');
      assert.equal(options.redirect,'error');
      sent=JSON.parse(options.body).message;
      return{ok:true,async json(){return{full_reply:'Terminé. [FINISH]'}}};
    };
    try {
      await runUniversalAgent({user_id:1,char_id:'hero',url:'https://public.example',cookie:'session=synthetic',
        ui_language:lang,output_language:'French',proxy:'http://127.0.0.1:9999'});
      assert.ok(closed);
      assert.ok(sent.includes(messages(lang).language+' "French"'));
      assert.ok(!JSON.stringify(launchOptions).includes('synthetic'));
      assert.ok(!JSON.stringify(contextOptions).includes('synthetic'));
      assert.equal(launchOptions.proxy.bypass,'<-loopback>');
      assert.equal(contextOptions.serviceWorkers,'block');
      assert.equal(contextOptions.acceptDownloads,false);
      assert.equal(fs.existsSync(path.join(root,'users/1/agent_state.json')),false);
    }finally{Module._load=originalLoad;global.fetch=originalFetch;}
  });
}

for (const mode of ['text','demand','always']) {
  test('isolates current frame in '+mode,async()=>{
    const originalLoad=Module._load, originalFetch=global.fetch;
    let frames=0, launchArgs;
    const sent=[];
    const page={setDefaultTimeout(){},async goto(){},async waitForTimeout(){},async waitForLoadState(){},
      url:()=> 'https://example.org/',locator:()=>({evaluateAll:async()=>({count:0,masked:[]})}),async goBack(){},
      async screenshot(){return Buffer.from('frame'+(++frames))},
      async evaluate(fn,arg){return typeof arg==='string' ? true : {url:this.url(),text:'page'+sent.length}}};
    const context={async route(){},async newPage(){return page},on(){}};
    const browser={async newContext(){return context},async close(){}};
    Module._load=function(name,...args){
      if(name==='playwright')return{chromium:{async launch(options){launchArgs=options.args;return browser}}};
      return originalLoad.call(this,name,...args);
    };
    const commands=mode==='demand'?['[SCREENSHOT]','[BACK]','[FINISH]']:['[BACK]','[FINISH]'];
    global.fetch=async(url,options)=>{
      sent.push(JSON.parse(options.body));
      return {ok:true,json:async()=>({full_reply:commands.shift()})};
    };
    try {
      await runUniversalAgent({user_id:1,char_id:'hero',url:page.url(),cookie:'session=test',vision:mode,
        ui_language:'en',output_language:'en',proxy:'http://127.0.0.1:9999',step_token:'private'});
      assert.equal(launchArgs.includes('--disable-gpu-compositing'),true);
      assert.deepEqual(sent.map(x=>x.screenshot ? Buffer.from(x.screenshot,'base64').toString():null),
        mode==='text'?[null,null]:mode==='demand'?[null,'frame1',null]:['frame1','frame2']);
      for (const [i,request] of sent.entries()) {
        assert.equal(request.step_token,'private');
        assert.ok(request.message.includes('page'+i));
        if (i) assert.ok(!request.message.includes('page0'));
      }
    } finally {Module._load=originalLoad;global.fetch=originalFetch;}
  });
}

test('same field is not overwritten and three attempts pause for help',async()=>{
  const originalLoad=Module._load, originalFetch=global.fetch;
  let content='', attempts=0, fills=0, stalled=false;
  const folder=path.join(root,'users','1');
  const field={first(){return this},async count(){return 1},async isEditable(){return true},
    async evaluate(){return true},async inputValue(){return content},async fill(s){content=s; fills++}};
  const page={setDefaultTimeout(){},async goto(){},async waitForLoadState(){},locator:()=>field,
    async waitForTimeout(){
      const file=path.join(folder,'agent_state.json');
      if(!fs.existsSync(file))return;
      const state=JSON.parse(fs.readFileSync(file));
      if(state.status==='waiting_for_user'){
        stalled=state.progress==='stalled';
        fs.writeFileSync(path.join(folder,'agent_input.json'),JSON.stringify({command:'stop'}));
      }
    },
    async evaluate(){return {url:'https://example.org/',text:'same',inputs:'ID:msg length='+content.length,buttons:'send'}}};
  const browser={async newContext(){return {async route(){},on(){},async newPage(){return page}}},async close(){}};
  Module._load=function(name,...args){
    if(name==='playwright')return {chromium:{async launch(){return browser}}};
    return originalLoad.call(this,name,...args);
  };
  global.fetch=async(url,opts)=>{
    assert.doesNotMatch(JSON.parse(opts.body).message,/secret/);
    attempts++;
    return {ok:true,json:async()=>({full_reply:attempts>4?'[FINISH]':'[TYPE:ID:msg|secret'+attempts+']'})};
  };
  try{
    await runUniversalAgent({user_id:1,char_id:'hero',url:'https://example.org/',cookie:'session=test',
      ui_language:'en',output_language:'en',proxy:'http://127.0.0.1:9999'});
    assert.deepEqual([fills,content,attempts,stalled],[1,'secret1',3,true]);
  }finally{Module._load=originalLoad;global.fetch=originalFetch}
});
