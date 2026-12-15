'use strict';
window.SakiBrowserLibrary=async function(charId,visit){
  const t={
    'zh-CN':['角色浏览器','打开','最近访问','清除浏览数据','清除此角色的登录状态、网站设置、本地存档和访问记录？','请先结束浏览','无法读取或清除浏览数据','关闭','暂无记录'],
    ja:['キャラクターのブラウザ','開く','最近の履歴','閲覧データを消去','このキャラクターのログイン状態、設定、ローカルセーブ、履歴を消去しますか？','先に閲覧を終了してください','データの取得または消去に失敗しました','閉じる','履歴なし'],
    en:['Character browser','Open','Recent sites','Clear browsing data','Clear this character’s sign-ins, site settings, local saves and history?','End browsing first','Cannot load or clear browsing data','Close','No history']
  }[document.documentElement.lang==='zh-CN'?'zh-CN':document.documentElement.lang==='ja'?'ja':'en'];
  const dialog=document.createElement('dialog');
  dialog.className='sb-library';
  const add=(parent,tag,text='')=>{
    const el=document.createElement(tag);
    el.textContent=text;
    parent.append(el);
    return el;
  };
  const close=add(dialog,'button',t[7]);
  close.style.float='right';
  close.onclick=()=>dialog.close();
  add(dialog,'h3',t[0]);
  const form=add(dialog,'form');
  const input=add(form,'input');
  input.type='url';input.placeholder='https://';input.required=true;input.pattern='https?://.+';
  add(form,'button',t[1]);
  function open(url){dialog.close();visit(url)}
  form.onsubmit=e=>{e.preventDefault();open(input.value.trim())};
  add(dialog,'h4',t[2]);
  const list=add(dialog,'div','…');
  const clear=add(dialog,'button',t[3]);
  clear.disabled=true;
  dialog.onclose=()=>dialog.remove();
  document.body.append(dialog);
  dialog.showModal();
  input.focus();
  async function request(action){
    const res=await fetch('/api/agent/profile',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({char_id:charId,action}),signal:AbortSignal.timeout(8000)});
    if(!res.ok)throw Error();
    return res.json();
  }
  clear.onclick=async()=>{
    if(!confirm(t[4]))return;
    clear.disabled=true;
    try{await request('clear');list.textContent=t[8]}
    catch{list.textContent=t[6];clear.disabled=false}
  };
  try{
    const {history,busy}=await request('history');
    list.textContent=history.length?'':t[8];
    for(const item of history){
      const link=add(list,'button',item.title);
      add(link,'small',item.url+' · '+new Date(item.visited*1000).toLocaleString());
      link.onclick=()=>open(item.url);
    }
    clear.disabled=busy;
    if(busy)clear.textContent=t[5];
  }catch{list.textContent=t[6];clear.disabled=false}
};

window.SakiSharedBrowser = function (root, charId, refresh, stop) {
  // Keep the bottom of a live conversation visible when the preview opens.
  const chat=document.getElementById('chatContainer');
  if (chat && window.ResizeObserver) {
    let oldHeight=chat.clientHeight;
    new ResizeObserver(()=>{
      if (chat.scrollHeight-chat.scrollTop-oldHeight<90 &&
          document.getElementById('historyBrowseBar')?.hidden && !chat.querySelector('[contenteditable=true]')) {
        chat.scrollTop=chat.scrollHeight;
      }
      oldHeight=chat.clientHeight;
    }).observe(chat);
  }
  const labels = {
    'zh-CN': ['一起浏览','连接中','正在读网页','正在思考','正在输入','正在点击','等待网页更新','等待你的回复','已暂停','你正在操作','操作未推进，请帮忙','收起','展开','全屏','缩小','暂停','我来操作','继续','交还角色','返回','输入文字','结束','允许一次','拒绝','请输入普通文字，请勿填写凭证','画面暂不可用或已保护','请先点选普通输入框','页面已变化，请重试','等待画面','网页预览','点按操作 · 上下滑动滚动'],
    ja: ['一緒に閲覧','接続中','読み取り中','考え中','入力中','クリック中','更新を待っています','返事を待っています','一時停止中','あなたが操作中','進めません。手伝ってください','閉じる','開く','全画面','縮小','一時停止','自分で操作','再開','操作を返す','戻る','文字入力','終了','今回のみ許可','拒否','通常の文章のみ。認証情報は入力しないでください','表示できないか保護された画面です','先に入力欄を選んでください','画面が変わりました。再試行してください','画面を取得中','ページのプレビュー','タップで操作・上下スワイプでスクロール'],
    en: ['Browse together','Connecting','Reading','Thinking','Typing','Clicking','Waiting for page','Waiting for you','Paused','You have control','Stuck · please help','Collapse','Expand','Full screen','Minimize','Pause','Take over','Resume','Hand back','Back','Type','End','Allow once','Decline','Plain text only. Never enter credentials.','Screen unavailable or protected','Select a text field first','View changed. Try again.','Getting preview','Page preview','Tap to click · swipe to scroll']
  };
  const t=labels[document.documentElement.lang] || labels.en;
  const lang=document.documentElement.lang;
  const words={
    'zh-CN':['🔒 私密接管','角色暂停查看。输入经过花期服务器，请核对域名，勿在聊天框输入凭证。','取消','填写','交还前确认','勾选要告诉角色的操作。原文默认不分享。交还后角色能看到当前网页。','分享原文','仍有受保护或未分享的内容，请先离开该页面再交还。','仅能在 HTTPS 网页输入','请先点选网页输入框','已选原文最多共 900 字','请核对网页上实际接收输入的字段。网站可能显示原文。','暂无操作','继续接管'],
    ja:['🔒 プライベート操作','キャラクターの閲覧は停止中です。入力は花期のサーバーを経由します。ドメインを確認し、チャットに認証情報を入力しないでください。','キャンセル','入力','操作を返す前に確認','伝える操作を選択。原文は初期状態で非共有です。操作を返すと現在のページが見えます。','原文も共有','保護対象または非共有の内容があります。別のページに移動してください。','HTTPS のみ入力できます','入力欄を選択してください','共有する原文は合計900文字まで','入力先を確認してください。サイトに原文が表示される場合があります。','操作なし','操作を続ける'],
    en:['🔒 Private control','The character cannot watch. Input passes through Saki’s server. Check the domain. Never send credentials in chat.','Cancel','Fill','Review before handing back','Choose actions to share. Text is off by default. The character can see the page after handoff.','Share text','Protected or unshared content remains. Leave this page before handing back.','Input requires HTTPS','Select a field first','Share up to 900 characters total','Check the selected field. The site may display your input.','No actions','Keep control']
  };
  const w=words[lang]||words.en;
  const localized=values=>values[lang==='zh-CN'?0:lang==='ja'?1:2];
  const privacyHints={
    login:localized(['当前是登录或验证页面，请完成登录或退出登录页后再交还。','ログインまたは認証を完了するか、この画面を閉じてください。','Finish signing in or leave the verification page before handing back.']),
    sensitivePage:localized(['当前页面涉及凭证、支付或恢复操作，请先返回普通页面。','認証情報、支払い、復旧の画面を閉じてください。','Leave the credentials, payment or recovery page first.']),
    exposed:localized(['输入框外还有敏感或未分享的内容，请隐藏正文中的内容或换页后再交还。','入力欄の外に保護対象の内容があります。非表示にするか別のページへ移動してください。','Private text appears outside a field. Hide it or change pages before handing back.']),
    overlap:localized(['选择分享的文字里含有未分享的内容，请取消对应的「分享原文」。','共有文に非共有の内容が含まれています。原文の共有を解除してください。','The selected text contains private information. Uncheck Share text for that entry.']),
    unavailable:localized(['暂时无法检查页面，请等加载完成再试。','確認できません。読み込み後に再試行してください。','Cannot check the page yet. Try again after it loads.']),
    stale:t[27]
  };
  const names={
    displayName:['填写了显示姓名','表示名を入力','Filled display name'],
    password:['填写了密码','パスワードを入力','Filled password'],code:['填写了验证码','認証コードを入力','Filled verification code'],
    account:['填写了账号信息','アカウント情報を入力','Filled account details'],protected:['填写了敏感字段','機密情報を入力','Filled sensitive field'],
    field:['填写了一个字段','入力欄に記入','Filled a field'],persona:['填写了人设','キャラクター設定を入力','Filled persona'],
    search:['填写了搜索词','検索語を入力','Filled search query'],message:['填写了消息','メッセージを入力','Filled message'],
    login:['点击了登录','ログインをクリック','Clicked sign in'],save:['点击了保存','保存をクリック','Clicked save'],
    submit:['点击了提交','送信をクリック','Clicked submit'],click:['点击了页面','ページをクリック','Clicked the page'],
    scroll:['滚动了页面','スクロール','Scrolled'],back:['返回上一页','前に戻った','Went back']
  };
  const describe=kind=>(names[kind]||names.field)[lang==='zh-CN'?0:lang==='ja'?1:2];
  const el=(tag,parent,cls,text)=>{
    const node=document.createElement(tag);
    node.className=cls;
    node.textContent=text || '';
    parent.append(node);
    return node;
  };
  const button=(parent,label,fn,cls='')=>{
    const node=el('button',parent,cls,t[label]);
    node.type='button';
    node.onclick=fn;
    return node;
  };
  let state=null, folded=false, timer, pending=false, working=false, pointer, frame, epoch=0;
  const head=el('div',root,'sb-line');
  el('strong',head,'',t[0]);
  const status=el('span',head,'sb-status');
  const toggle=button(head,11,()=>{folded=!folded; root.classList.remove('sb-full'); resetFrame(); render()});
  const full=button(head,13,()=>{folded=false; root.classList.toggle('sb-full'); render()});
  const stage=el('div',root,'sb-stage');
  const notice=el('span',stage,'',t[28]);
  const screen=el('img',stage,'');
  screen.alt=t[29];
  screen.draggable=false;
  screen.hidden=true;
  let scale=1,dx=0,dy=0;
  const points=new Map();
  const zoom=el('div',root,'sb-line');
  const zoomButton=(label,fn)=>{
    const b=button(zoom,0,fn);
    b.textContent=label;
    return b;
  };
  zoomButton('−',()=>resize(scale/1.25));
  const percent=zoomButton('100%',()=>resize(1,0,0));
  zoomButton('+',()=>resize(scale*1.25));
  const warning=el('span',zoom,'sb-status');
  function resize(value,x=dx,y=dy){
    const previous=scale;
    scale=Math.max(1,Math.min(6,value));
    const clamp=(n,d)=>scale===1?0:Math.sign(n)*Math.min(Math.abs(n),Math.abs(d)/2);
    const box=screen.getBoundingClientRect();
    const bounds=stage.getBoundingClientRect();
    dx=clamp(x,box.width*scale/previous-bounds.width);
    dy=clamp(y,box.height*scale/previous-bounds.height);
    screen.style.transform='translate('+dx+'px,'+dy+'px) scale('+scale+')';
    percent.textContent=Math.round(scale*100)+'%';
  }
  if(window.ResizeObserver)new ResizeObserver(()=>resize(scale)).observe(stage);
  const question=el('div',root,'sb-question');
  const prompt=el('div',question,'');
  const yes=button(question,22,()=>act('answer',{accept:true}),'sb-main');
  const no=button(question,23,()=>act('answer',{accept:false}));
  const tools=el('div',root,'sb-line');
  const pause=button(tools,15,()=>act((state.status==='paused'||state.status==='waiting_for_user')?'resume':'pause'));
  const back=button(tools,19,()=>act('back'));
  let selecting,checking;
  const type=button(tools,20,async()=>{
    if(!manual()||checking||modal)return;
    const job=state.job_id;
    const dialog=checking=el('dialog',document.body,'sb-library sb-private');
    el('strong',dialog,'',t[20]);
    const message=el('p',dialog,'',({'zh-CN':'正在确认网页输入框…',ja:'入力欄を確認中…'})[lang]||'Checking the selected field…');
    const cancel=button(dialog,0,()=>dialog.close());
    cancel.textContent=w[2];
    dialog.onclose=()=>{if(checking===dialog)checking=null;dialog.remove()};
    dialog.showModal();
    if(selecting){
      await selecting;
      if(privateError){message.textContent=privateError;return}
    }
    if(!dialog.open||!manual()||state.job_id!==job){dialog.close();return}
    await act('field',{},{dialog,message});
  });
  const takeover=button(tools,16,()=>act(manual()?'review':'take'),'sb-main');
  const origin=el('strong',root,'sb-origin');
  let modal,privateError='';
  function confirmPrivate(result,review){
    return new Promise(resolve=>{
      const dialog=modal=el('dialog',document.body,'sb-library sb-private');
      const form=el('form',dialog,'');
      form.autocomplete='off';
      el('strong',form,'',review?w[4]:result.origin);
      el('p',form,'',review?w[5]:w[1]+' '+w[11]);
      let input,output=null;
      const choices=[];
      if(review){
        const list=el('div',form,'sb-entries');
        if(!result.entries.length)el('p',list,'',w[12]);
        for(const item of result.entries){
          const row=el('section',list,'');
          const check=(text,on)=>{
            const label=el('label',row,'');
            const box=el('input',label,'');
            box.type='checkbox';box.checked=on;
            label.append(document.createTextNode(text));
            return box;
          };
          const include=check(describe(item.kind),true);
          const share=item.value?check(w[6]+' · '+item.value,false):null;
          if(share)include.onchange=()=>{share.disabled=!include.checked;if(!include.checked)share.checked=false};
          choices.push(()=>!include.checked?0:share?.checked?2:1);
        }
      }else{
        const ordinary=['displayName','persona','message','search'].includes(result.kind);
        input=el(ordinary?'textarea':'input',form,'sb-entry');
        if(!ordinary)input.type='password';
        input.maxLength=2000;input.autocomplete='off';input.spellcheck=false;
        input.setAttribute('aria-label',t[20]);
      }
      const error=el('p',form,'sb-error');
      const cancel=button(form,0,()=>dialog.close());
      cancel.textContent=review?w[13]:w[2];
      const submit=el('button',form,'sb-confirm',review?t[18]:w[3]);
      submit.type='submit';
      form.onsubmit=e=>{
        e.preventDefault();
        if(review){
          const selected=choices.map(fn=>fn());
          if(selected.reduce((n,v,i)=>n+(v===2?result.entries[i].value.length:0),0)>900){
            error.textContent=w[10];return;
          }
          output={id:result.id,choices:selected};
        }else output={id:result.id,text:input.value};
        dialog.close();
      };
      dialog.onclose=()=>{
        if(input)input.value='';
        dialog.remove();modal=null;resolve(output);
      };
      dialog.showModal();input?.focus();
    });
  }
  button(tools,21,stop,'sb-stop');
  const hint=el('div',root,'sb-hint');
  const manual=()=>state?.status==='manual';
  function resetFrame(keep=false){
    epoch++;
    clearTimeout(timer);
    timer=null;
    frame=null;
    pointer=null;
    points.clear();
    screen.setAttribute('aria-busy','true');
    if(keep)return;
    screen.removeAttribute('src');
    screen.hidden=true;
    notice.hidden=false;
    notice.textContent=t[28];
  }
  function render(){
    root.hidden=!state;
    if(!state)return;
    const waiting=state.status==='waiting_for_user';
    const paused=state.status==='paused';
    const ready=Number.isInteger(state.revision);
    const index={reading:2,thinking:3,typing:4,clicking:5,loading:6,stalled:10}[state.progress];
    status.textContent=manual()?w[0]:t[paused?8:waiting?(state.question?7:index===10?10:8):index||1];
    stage.hidden=zoom.hidden=folded;
    warning.textContent=state.profile_error?({'zh-CN':'浏览数据未能保存或恢复',ja:'閲覧データの保存または復元に失敗しました'}[document.documentElement.lang]||'Could not save or restore browsing data'):'';
    toggle.textContent=t[folded?12:11];
    full.textContent=t[root.classList.contains('sb-full')?14:13];
    question.hidden=!waiting || !state.question;
    prompt.textContent=state.question || '';
    pause.hidden=manual()||(waiting&&!!state.question);
    pause.textContent=t[paused||waiting?17:15];
    takeover.textContent=t[manual()?18:16];
    type.hidden=back.hidden=!manual();
    for(const btn of [pause,back,type,takeover,yes,no])btn.disabled=working||!ready;
    if(selecting&&manual())type.disabled=false;
    hint.textContent=waiting&&!state.question?({'zh-CN':'点继续，或在下方输入框发送指示',ja:'再開するか、下の入力欄から指示を送信してください'}[document.documentElement.lang]||'Resume or send instructions below'):manual()&&scale===1?t[30]:'';
    origin.hidden=!manual();
    if(!manual())origin.textContent='';
    if(manual())hint.textContent=privateError||w[1];
    if(paused&&privacyHints[state.progress])hint.textContent=privacyHints[state.progress];
    stage.classList.toggle('sb-control',manual());
    if(!folded && ready && !pending && !working && !timer)schedule(0);
  }
  function schedule(delay){
    clearTimeout(timer);
    timer=setTimeout(poll,delay);
  }
  async function send(action,extra={}){
    const payload={char_id:charId,job_id:state.job_id,revision:state.revision,action,...extra};
    const response=await fetch('/api/agent/browser',{
      method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(payload),signal:AbortSignal.timeout(9000)
    });
    if(action==='frame'&&response.status===409)return {error:'retry'};
    if(!response.ok)throw Error('stale');
    return response.json();
  }
  async function poll(){
    timer=null;
    if(!state || folded || working || pending || document.hidden)return;
    if(pointer){schedule(350);return}
    pending=true;
    const version=epoch;
    try{
      const result=await send('frame');
      if(version!==epoch || !state || pointer)return;
      if(result.error==='retry')return;
      if(!result.image)throw Error();
      const src='data:image/jpeg;base64,'+result.image;
      const decoded=new Image();
      decoded.src=src;
      await decoded.decode();
      if(version!==epoch || pointer)return;
      frame=result.frame;
      origin.textContent=result.origin||'';
      screen.src=src;
      screen.removeAttribute('aria-busy');
      if(hint.textContent===t[28])hint.textContent=manual()?w[1]:'';
      screen.hidden=false;
      notice.hidden=true;
    }catch{
      if(version===epoch){resetFrame();notice.textContent=t[25]}
    }finally{
      pending=false;
      if(state && !folded && !working)schedule(screen.hidden?950:frame?430:120);
    }
  }
  async function act(action,extra={},check=null){
    if(!state || working)return;
    working=true;
    privateError='';
    const current=state.job_id;
    const prior=frame;
    const revision=state.revision;
    resetFrame(true);
    render();
    let error;
    try{
      let result=await send(action,{frame:prior,...extra});
      if(check && !check.dialog.open)return;
      if(!result.error && (action==='field'||action==='review')){
        check?.dialog.close();
        if(!manual()||state.job_id!==current||state.revision!==revision)return;
        const payload=await confirmPrivate(result,action==='review');
        if(!payload||!manual()||state.job_id!==current||state.revision!==revision)return;
        action=action==='review'?'resume':'fill';
        result=await send(action,payload);
        if(action==='resume'&&!result.error)resetFrame();
      }
      if(result.error)error=result.error;
      if(action==='take')folded=false;
      if(action==='answer' || action==='resume')root.classList.remove('sb-full');
    }catch{error='stale'}
    finally{
      await refresh();
      working=false;
      if(state?.job_id===current){
        render();
        if(error){
          hint.textContent=privateError=privacyHints[error]||({field:w[9],protected:w[7],https:w[8]})[error]||t[27];
          if(check?.dialog.open)check.message.textContent=privateError;
        }else check?.dialog.close();
      }
    }
  }
  function midpoint(){
    const [a,b]=points.values();
    const rect=stage.getBoundingClientRect();
    return {x:(a.x+b.x-rect.left-rect.right)/2,y:(a.y+b.y-rect.top-rect.bottom)/2,
      distance:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))};
  }
  // Keep the image point originally under the fingers at their moving midpoint.
  function zoomAt(start,now,value){
    const ratio=Math.max(1,Math.min(6,value))/start.scale;
    resize(value,now.x-(start.x-start.dx)*ratio,now.y-(start.y-start.dy)*ratio);
  }
  function startGesture(moved){
    const point=points.size===2?midpoint():points.values().next().value;
    pointer=point?{...point,moved,scale,dx,dy}:null;
  }
  stage.onpointerdown=e=>{
    if(screen.hidden||points.size>=2||e.button!==0)return;
    stage.setPointerCapture(e.pointerId);
    points.set(e.pointerId,{x:e.clientX,y:e.clientY,slop:e.pointerType==='touch'?10:5});
    startGesture(points.size>1);
  };
  stage.onpointermove=e=>{
    const point=points.get(e.pointerId);
    if(!pointer||!point)return;
    point.x=e.clientX;point.y=e.clientY;
    if(points.size===2){
      const now=midpoint();
      zoomAt(pointer,now,pointer.scale*now.distance/pointer.distance);
    }else if(scale>1){
      const x=e.clientX-pointer.x,y=e.clientY-pointer.y;
      if(Math.hypot(x,y)>pointer.slop)pointer.moved=true;
      if(pointer.moved)resize(scale,pointer.dx+x,pointer.dy+y);
    }
  };
  stage.onpointercancel=stage.onlostpointercapture=e=>{
    if(points.delete(e.pointerId))startGesture(true);
  };
  stage.onpointerup=e=>{
    if(!points.delete(e.pointerId)||!pointer)return;
    const start=pointer;
    startGesture(true);
    if(start.moved||!manual()||!e.isPrimary)return;
    if(!frame||working){
      hint.textContent=t[28];
      return;
    }
    const rect=screen.getBoundingClientRect();
    const delta=start.y-e.clientY;
    if(Math.hypot(start.x-e.clientX,delta)>start.slop){
      if(scale===1&&Math.abs(delta)>start.slop){
        act('scroll',{dy:Math.max(-1600,Math.min(1600,Math.round(delta*800/rect.height)))});
      }
      return;
    }
    const x=(start.x-rect.left)/rect.width,y=(start.y-rect.top)/rect.height;
    if(x<0||x>1||y<0||y>1)return;
    selecting=act('click',{x,y}).finally(()=>{selecting=null});
    type.disabled=false;
  };
  stage.onwheel=e=>{
    if(screen.hidden||pointer)return;
    e.preventDefault();
    if(!manual()||e.ctrlKey||e.metaKey){
      const r=stage.getBoundingClientRect();
      const at={x:e.clientX-r.left-r.width/2,y:e.clientY-r.top-r.height/2};
      zoomAt({...at,dx,dy,scale},at,scale*Math.exp(-e.deltaY*.002));
      return;
    }
    if(frame)act('scroll',{dy:Math.round(Math.max(-1000,Math.min(1000,e.deltaY)))});
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden)resetFrame();else render()});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){root.classList.remove('sb-full');render()}});
  return {update(next){
    if(!next||next.job_id!==state?.job_id||next.revision!==state?.revision){
      modal?.close();
      privateError='';
    }
    if(next?.job_id!==state?.job_id||next?.status!=='manual')checking?.close();
    if(manual() && next?.status!=='manual')resetFrame();
    if(!next || next.job_id!==state?.job_id){
      resetFrame();resize(1,0,0);folded=false;root.classList.remove('sb-full');
    }else if(next.revision!==state.revision)resetFrame(true);
    state=next;
    render();
  }};
};
