(() => {
'use strict';
const mode = document.currentScript.dataset.mode;
const root = document.getElementById('ob');
const path = location.pathname, query = new URLSearchParams(location.search);
const section = query.get('onboarding');
const lang = document.documentElement.lang;
const t = (zh,en,ja) => lang.startsWith('en') ? en : lang.startsWith('ja') ? ja : zh;
const el = (tag,text,cls) => {
  const n=document.createElement(tag);
  if(text!=null)n.textContent=text;
  if(cls)n.className=cls;
  return n;
};
const box = (cls,...children) => {
  const n=el('div',null,cls);
  n.append(...children);
  return n;
};
const title=t('新手入门','Getting started','はじめての方へ');
const back=t('返回教程','Back to guide','ガイドに戻る');
const later=t('稍后再说','Later','あとで');
const skip=t('跳过教程','Skip guide','スキップ');
const start=t('开始新手教程','Get started','はじめる');
const next=t('继续设置','Continue','続ける');
const finish=t('新手教程已完成，享受你们的聊天吧！','All set. Enjoy your chat!','準備完了。会話を楽しんでください！');
const error=t('暂时无法同步进度，请刷新重试。','Progress unavailable. Refresh to retry.','進捗を取得できません。再読み込みしてください。');
const links = {
  password:'/profile?onboarding=account&focus=password',
  legal:'/profile?onboarding=account&focus=legal',
  profile:'/profile?onboarding=identity&focus=profile',
  persona:'/profile?onboarding=identity&focus=user-persona',
  model:'/profile?onboarding=model&focus=model-settings',
  square:'/square?onboarding=character',
  create:'/?onboarding=character&action=create'
};
const steps = [
  ['account',t('守护你的账号','Secure your account','アカウントを守る'),t('修改初始密码，确认协议','Password and agreements','パスワードと利用規約')],
  ['identity',t('你是谁？','Who are you?','あなたはどんな人？'),t('名字和全局用户人设','Name and global persona','名前とユーザー設定')],
  ['model',t('连接 AI 服务','Connect an AI service','AI サービスに接続'),t('获取并填写 API Key','Get and save an API key','API キーを取得して保存')],
  ['character',t('遇见你的 TA','Meet your character','相手と出会う'),t('添加角色，完善角色人设','Add a character and their persona','キャラクターと人物設定')],
  ['relationship',t('你们是什么关系？','How do you know each other?','ふたりの関係は？'),t('在关系图谱中添加你自己','Add yourself to the relationship graph','関係図に自分を追加')],
  ['first_chat',t('开始你们的故事','Start your story','物語を始める'),t('发一条消息，等 TA 回复','Send a message and get a reply','メッセージを送って返信を待つ')]
];
const first = s => steps.find(([id])=>!s.steps[id])?.[0] || 'first_chat';
const count = s => Object.values(s.steps).filter(Boolean).length;
const paragraph = text=>el('p',text);
const link = (label,href,style='primary')=>{
  const a=el('a',label,style);
  a.href=href;
  if(href.startsWith('https:')){a.target='_blank';a.rel='noopener noreferrer';}
  return a;
};
const button = (label,action,style='secondary')=>{
  const b=el('button',label,style);
  b.type='button';
  b.onclick=async()=>{
    b.disabled=true;
    try{await action(b);}catch{b.textContent=error;}finally{b.disabled=false;}
  };
  return b;
};
async function api(action='status',data={}){
  const options=action==='status'?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest'},body:JSON.stringify(data)};
  const response=await fetch('/api/onboarding/'+action,{...options,cache:'no-store'});
  if(!response.ok)throw Error('onboarding');
  return response.json();
}
const leave=async action=>{await api(action);location.assign('/');};
function copy(text){
  return button(t('复制示例','Copy example','例をコピー'),async b=>{
    try{
      await navigator.clipboard.writeText(text);
      b.textContent=t('已复制','Copied','コピーしました');
    }catch{
      b.textContent=t('请长按文字复制','Select the text to copy','長押しでコピー');
    }
  });
}
function check(ok,label){
  return el('div',(ok?'✓  ':'○  ')+label,'check'+(ok?' ok':''));
}
function hero(heading,description){
  const h=box('hero',el('h1',heading),paragraph(description));
  root.append(h);
  return h;
}
function nav(right){
  const n=el('nav');
  n.append(link('‹  '+(root.dataset.page==='deepseek'?back:t('联系人','Contacts','連絡先')),root.dataset.page==='deepseek'?'/onboarding?step=model':'/',''),right);
  root.append(n);
}
function samples(node,items){
  const select=el('select');
  select.setAttribute('aria-label',t('参考示例','Examples','例文'));
  for(const [name] of items)select.add(new Option(name));
  const example=el('pre'),actions=box('sample-actions');
  example.setAttribute('aria-live','polite');
  select.onchange=()=>{
    const text=items[select.selectedIndex][1];
    example.textContent=text;
    actions.querySelector('button')?.remove();
    actions.prepend(copy(text));
  };
  select.onchange();
  const sample=box('ob-sample',select,example,actions);
  sample.setAttribute('role','group');
  sample.setAttribute('aria-label',select.getAttribute('aria-label'));
  node.append(sample);
}
const relationExamples=[
  [t('恋人','Partners','恋人'),t('我们交往两年了。每周五一起做晚饭，你负责挑电影，我负责买甜点。','We have been dating for two years. Every Friday we cook together. You pick a movie and I bring dessert.','付き合って2年。金曜は一緒に料理をして、あなたが映画を選び、私がデザートを買う。')],
  [t('青梅竹马','Childhood friends','幼なじみ'),t('我们从小住在隔壁，放学总一起回家。','We grew up next door and walked home together after school.','小さい頃から隣同士で、いつも一緒に下校していた。')],
  [t('好朋友','Close friends','親友'),t('我们在摄影社认识，周末经常一起出去拍照。','We met at the photography club and take weekend photo walks.','写真部で出会い、週末によく撮影に出かける。')],
  [t('暧昧对象','A crush','両片思い'),t('我们每天互道晚安，彼此喜欢，却谁也没有表白。','We say goodnight every day. Neither of us has confessed yet.','毎晩おやすみと言い合う。お互いに好きだけど、まだ告白していない。')],
  [t('同学','Classmates','クラスメイト'),t('我们是同桌，正一起准备校园祭。','We sit together and are planning our school festival.','席が隣で、一緒に学園祭の準備をしている。')],
  [t('同事','Colleagues','同僚'),t('你是带我入职的前辈，我们中午常一起吃饭。','You mentored me at work. We often have lunch together.','あなたは新人時代の指導係。よく一緒にランチをする。')],
  [t('初次见面','First meeting','初対面'),t('今天我们第一次见面，还不知道彼此的名字。','We just met today and do not know each other’s names yet.','今日初めて出会ったばかりで、名前もまだ知らない。')]
];
function content(id,node,s){
  const actions=box('action');
  const cid=encodeURIComponent(s.target||'');
  const character=s.characters.find(c=>c.id===s.target)?.name;
  const memory='/memory/'+cid+'?onboarding=';
  if(id==='account'){
    node.append(paragraph(t('请先修改管理员提供的初始密码。重新登录后继续阅读并确认用户协议和隐私政策。花期仅面向成年人。','Change your initial password, sign back in, then review the terms and privacy policy. Adults only.','初期パスワードを変更し、再ログイン後に利用規約とプライバシーポリシーを確認してください。18歳以上限定です。')),
      check(s.password,t('账号密码','Account password','パスワード')),check(s.legal,t('协议与隐私政策','Terms and privacy policy','規約とプライバシー')));
    if(!s.password)actions.append(link(t('修改初始密码','Change password','パスワード変更'),links.password));
    actions.append(link(t('查看协议','Review terms','規約を確認'),links.legal,s.password?'primary':'secondary'));
  }
  if(id==='identity'){
    node.append(paragraph(t('写下希望角色记住的自己。头像和年龄可以稍后补充。你和某个角色的关系留到第 5 步。','Describe yourself as you want to be known. Photo and age are optional. Add relationships in step 5.','相手に覚えてほしい自分のことを書きましょう。画像と年齢は任意です。関係はステップ5で設定します。')),
      check(s.named,t('显示名称','Display name','表示名')),check(s.persona,t('全局用户人设','Global persona','ユーザー設定')));
    samples(node,[[t('人设示例','Example persona','設定例'),t('我叫林晚，是一名插画师。刚认识时比较慢热，熟悉后很爱开玩笑。赶稿时常忘记吃饭，喜欢草莓蛋糕和下雨天。','I’m Lin, an illustrator. I’m quiet at first, then playful. I forget meals on deadline days and love strawberry cake and rain.','イラストレーターのリンです。人見知りだけど仲良くなると冗談好き。締切前は食事を忘れがち。苺ケーキと雨の日が好き。')],
      [t('空白模板','Blank template','テンプレート'),t('姓名：\n年龄：\n性格：\n职业：\n喜好：\n生活习惯：','Name:\nAge:\nPersonality:\nWork:\nInterests:\nHabits:','名前：\n年齢：\n性格：\n職業：\n好きなもの：\n習慣：')]]);
    node.querySelector('.sample-actions').append(link(t('完善资料','Edit profile','プロフィール'),links.profile,'secondary'));
    actions.append(link(t('填写全局人设','Edit persona','設定を書く'),links.persona));
  }
  if(id==='model'){
    node.append(paragraph(t('新账号已选好 DeepSeek 和推荐模型。填写自己的 API Key 并保存即可。模型服务商按用量收费。','DeepSeek models are preset for new accounts. Save your API key. Your provider charges for usage.','新規アカウントは DeepSeek 設定済みです。自分の API キーを保存してください。利用料は提供元が従量課金します。')),
      check(s.steps.model,s.provider+' · '+(s.has_key?s.model:t('尚未填写 Key','Key needed','キー未設定'))));
    if(s.steps.model)node.append(paragraph(t('已保存，首次聊天时验证连接。','Saved. The first chat tests the connection.','保存済み。最初の会話で接続を確認します。')));
    actions.append(link(t('获取 Key 图文教程','Get a key','キー取得ガイド'),'/onboarding/deepseek'),link(t('去配置或换线路','Configure or switch','設定・接続先変更'),links.model,'secondary'));
  }
  if(id==='character'){
    node.append(paragraph(t('可以从角色广场添加，也可以自己创建。新建后请写下 TA 的性格、背景和说话习惯，或用 AI 生成角色人设。','Add from the square or create a character. Describe their personality, background and speech, or generate a persona with AI.','広場から追加するか新規作成します。性格・背景・話し方を記入するか AI で設定を生成しましょう。')));
    if(s.characters.length){
      const select=el('select');
      select.setAttribute('aria-label',t('目标角色','Character','相手'));
      select.add(new Option(t('选择角色','Choose a character','相手を選ぶ'),''));
      s.characters.forEach(c=>select.add(new Option(c.name+' · '+c.id,c.id)));
      select.value=s.target||'';
      select.onchange=async()=>{
        if(!select.value)return;
        try{await choose(select.value);}catch{node.append(paragraph(error));}
      };
      node.append(select);
      if(cid)actions.append(link(t('编辑角色人设','Edit character','人物設定を編集'),memory+'character&focus=persona'));
    }
    actions.append(link(t('角色广场','Character square','キャラクター広場'),links.square,'secondary'),link(t('自己创建','Create','新規作成'),links.create,'secondary'));
  }
  if(id==='relationship'){
    if(!character){node.append(link(steps[3][1],'/onboarding?step=character'));return;}
    node.append(paragraph(character+' · '+t('在「我的视角」下填写 TA 眼中的你。写下关系定位或共同经历。可以从初次见面开始，也可以自定义。','In the character’s own view, describe who you are to them. Pick a first meeting or write your own history.','本人視点で、相手から見たあなたの立場や思い出を書きます。初対面や自由な設定も選べます。')));
    if(s.steps.relationship)node.append(check(true,s.role||steps[4][1]));
    samples(node,relationExamples);
    node.querySelector('.sample-actions').append(link(t('设置关系','Edit relationship','関係を設定'),memory+'relationship&focus=relationship&target=self'));
  }
  if(id==='first_chat'){
    if(character){
      const portrait=(name,src)=>{
        const face=el('span',Array.from(name)[0],'ob-face');
        if(src && src!=='/static/default_avatar.png'){
          const img=el('img');img.alt='';
          img.onload=()=>face.replaceChildren(img);
          img.src=src;
        }
        return box('ob-person',face,el('strong',name));
      };
      node.append(box('ob-pair',portrait(s.name,'/user_avatar'),el('span','♡'),portrait(character,s.avatar)),
        paragraph([s.role,s.provider,s.model].filter(Boolean).join(' · ')));
    }
    steps.slice(0,5).forEach(([key,label])=>node.append(s.steps[key]?check(true,label):link('○  '+label+' ›','/onboarding?step='+key,'foot')));
    if(s.status==='completed'){node.append(check(true,finish));}
    else if(s.ready){
      node.append(paragraph(t('发一句你平时会说的话。收到 TA 的有效回复后，教程就完成了。','Send a greeting. The guide finishes when your character replies.','ひと言送ってみましょう。返信が届くとガイド完了です。')));
      actions.append(link(t('去聊天','Start chatting','チャットへ'),'/chat/'+cid+'?onboarding=first-chat'));
    }
  }
  if(actions.childElementCount)node.append(actions);
}
async function choose(id){
  const r=await api('target',{id});
  if(!r.changed)throw Error();
  location.assign('/onboarding');
}
function render(s,open){
  root.dataset.count=String(count(s));
  root.dataset.target=s.target||'';
  root.replaceChildren();
  const active=s.status==='active';
  nav(['active','deferred','pending'].includes(s.status)?button(skip,()=>leave('skip'),'muted'):link(title,'/onboarding','muted'));
  const done=s.status==='completed'?6:count(s);
  const sheet=box('ob-sheet');
  const heading=box('ob-heading',conversationMark(),el('h1',title));
  const progress=box('ob-progress');
  for(let i=0;i<6;i++)progress.append(el('i',null,i<done?'filled':''));
  const caption=el('span',t('已完成 ','Completed ','完了 ')+done+' / 6');
  sheet.append(heading,paragraph(done===6?finish:t('完成以下设置，开始第一次聊天。','Get ready for your first conversation.','最初の会話の準備をしましょう。')),box('ob-progress-line',progress,caption));
  root.append(sheet);
  if(!active){
    const b=button(['completed','skipped'].includes(s.status)?t('重新开始','Restart guide','もう一度始める'):start,async()=>{
      await api(['completed','skipped'].includes(s.status)?'restart':'start');
      location.assign('/onboarding');
    },'primary');
    sheet.append(box('panel',paragraph(t('开始后按现有设置计算进度。重新开始不会删除资料或聊天。','Your saved settings count. Restarting keeps your data and chats.','保存済みの設定を反映します。再開してもデータや会話は消えません。')),b));
  }
  for(const [i,[id,label,hint]] of steps.entries()){
    const d=el('details');
    d.id='ob-'+id;
    const summary=el('summary'),text=el('span',label);
    text.append(el('small',hint));
    summary.append(el('span',s.steps[id]?'✓':String(i+1),'num'+(s.steps[id]?' done':'')),text);
    d.append(summary);
    if(active){
      const inside=box('inside');
      content(id,inside,s);
      d.append(inside);
      d.open=id===(open||first(s));
      d.ontoggle=()=>{if(d.open)root.querySelectorAll('details').forEach(x=>{if(x!==d)x.open=false;});};
    }else {
      const inside=box('inside');
      content(id,inside,s);
      inside.querySelectorAll('select[aria-label],a').forEach(n=>{
        if(n.tagName==='SELECT'&&id==='character')n.disabled=true;
        if(n.tagName==='A'&&n.getAttribute('href')!=='/onboarding/deepseek')n.remove();
      });
      d.append(inside);
    }
    sheet.append(d);
  }
  root.append(link(t('查看完整使用指南','Full guide','使い方ガイド'),'/guide','foot'));
  if(active && (open || count(s)>2))document.getElementById('ob-'+(open||first(s)))?.scrollIntoView({block:'nearest'});
}
function deepseek(){
  nav(link('DeepSeek ↗','https://platform.deepseek.com/api_keys','muted'));
  hero(t('获取 DeepSeek Key','Get a DeepSeek key','DeepSeek キーを取得'),t('下方为操作示意，实际页面以官方平台为准。','Illustrations only. The platform may look different.','操作イメージです。実際の画面は公式サイトを確認してください。'));
  const panel=(heading,body,...rest)=>root.append(box('panel',el('h2',heading),paragraph(body),...rest));
  panel(t('01  登录开放平台','01  Sign in','01  ログイン'),t('打开官方平台，注册或登录。保留本页，拿到 Key 后再回来。','Register or sign in. Keep this tab open.','公式サイトで登録またはログインします。このページは閉じないでください。'),link('DeepSeek Platform ↗','https://platform.deepseek.com/'));
  panel(t('02  查看余额','02  Check balance','02  残高を確認'),t('API 按量计费。查看账户余额和价格，需要时自行选择充值金额。','API usage is billed separately. Check your balance and pricing before topping up.','API は従量課金です。残高と料金を確認し、必要に応じてチャージしてください。'),link(t('查看官方价格 ↗','Official pricing ↗','公式料金 ↗'),'https://api-docs.deepseek.com/quick_start/pricing/','secondary'));
  panel(t('03  创建并复制 Key','03  Create and copy a key','03  キーを作成してコピー'),t('在 API keys 中新建密钥，名称可填 Saki。复制完整密钥，妥善保管，不要分享或截图。','Create a key named Saki under API keys. Copy it in full, store it securely and never share it.','API keys で Saki という名前のキーを作成。全文をコピーし、安全に保管して共有しないでください。'),box('demo',el('strong','API keys'),el('span','Saki','key'),el('b','＋ Create API key')),link(t('打开密钥管理 ↗','Manage keys ↗','キー管理 ↗'),'https://platform.deepseek.com/api_keys'));
  panel(t('04  回到花期保存','04  Save in Saki','04  戻って保存'),t('选择 DeepSeek，粘贴 Key，保留推荐模型并保存。不用手填地址。识图用 Flash，暂不支持生图。','Choose DeepSeek, paste the key and save the suggested models. No URL needed. Flash reads images. Image generation is unavailable.','DeepSeek を選び、キーを貼り付け、推奨モデルのまま保存。URL は不要です。画像認識は Flash、画像生成は非対応です。'),
    box('demo',el('strong','◉ DeepSeek     ○ Gemini'),el('span','sk-••••••••••••','key'),el('div','deepseek-flash'),el('div','deepseek-v4-pro'),el('b',t('保存配置','Save','保存'))),link(t('去填写 Key','Enter key','キーを入力'),links.model));
  root.append(link(back,'/onboarding?step=model','foot'));
}


function banner(message,label=back,href='/onboarding',inline=false){
  document.getElementById('ob-banner')?.remove();
  const b=box('ob banner'+(inline?'':' float'),el('span',message),link(label+' ›',href,''));
  b.id='ob-banner';
  if(inline){
    b.style.margin='8px 14px';
    document.getElementById('list').before(b);
  }else{
    b.append(button('×',()=>b.remove(),''));
    document.body.append(b);
  }
  return b;
}
function conversationMark(){
  const mark=box('ob-conversation',el('i'),el('i'));
  mark.setAttribute('aria-hidden','true');
  return mark;
}
async function contacts(){
  if(mode==='pending' && (await api('welcome')).changed){
    const dialog=el('dialog',null,'ob');
    const dismiss=button('×',()=>dialog.close(),'ob-later');
    dismiss.title=later;
    dismiss.setAttribute('aria-label',later);
    const mark=conversationMark();
    const heading=el('h1',t('欢迎来到花期','Welcome to Saki','咲きへようこそ'));
    heading.id='ob-welcome-title';
    const intro=paragraph(t('从介绍自己到设定你们的关系，六个小步骤，陪你和 TA 聊上第一句。','Introduce yourself and tell your character how you know each other. Six steps take you to your first chat.','自己紹介をして、ふたりの関係を伝えましょう。6つのステップで最初の会話を始められます。'));
    intro.id='ob-welcome-intro';
    dialog.setAttribute('aria-labelledby',heading.id);
    dialog.setAttribute('aria-describedby',intro.id);
    const begin=button(t('开始引导','Get started','はじめる'),async()=>{await api('start');location.assign('/onboarding');},'primary');
    const skipGuide=button(skip,async()=>{await api('skip');dialog.remove();document.getElementById('ob-banner')?.remove();},'muted');
    dialog.append(mark,dismiss,heading,intro,box('ob-welcome-actions',skipGuide,begin));
    document.body.append(dialog);
    heading.tabIndex=-1;
    heading.autofocus=true;
    dialog.showModal();
  }
  const s=await api();
  if(!['active','deferred'].includes(s.status))return;
  if(s.status==='active'&&section==='character'&&query.get('action')==='create'){
    document.getElementById('addCharModal').style.display='flex';
    window.obCreated=choose;
  }
  banner(title+'  '+count(s)+'/6 · '+steps.find(([id])=>id===first(s))[1],next,'/onboarding',true);
}
function spotlight(node){
  if(!node)return;
  document.querySelectorAll('.ob-focus').forEach(n=>n.classList.remove('ob-focus'));
  node.classList.add('ob-focus');
  requestAnimationFrame(()=>node.scrollIntoView({block:'start'}));
  setTimeout(()=>node.classList.remove('ob-focus'),4200);
}
function waitFor(check){
  if(check())return Promise.resolve(check());
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{observer.disconnect();reject(Error('timeout'));},15000);
    const observer=new MutationObserver(()=>{
      const node=check();
      if(node){clearTimeout(timer);observer.disconnect();resolve(node);}
    });
    observer.observe(document.body,{subtree:true,childList:true,attributes:true});
  });
}
async function focusProfile(focus){
  const selector={password:'#current-password-input',legal:'#legal-section',profile:'#current-username-input','user-persona':'#container-user','model-settings':'#module-api'}[focus];
  if(!selector)return;
  const node=document.querySelector(selector);
  const panel=node.closest('.section-container');
  panel?.classList.remove('collapsed');
  if(panel)panel.querySelector('.section-arrow')?.setAttribute('aria-expanded','true');
  if(focus==='user-persona'){
    await waitFor(()=>node.querySelector('.btn-edit-toggle:not(:disabled)'));
    if(!node.classList.contains('editing'))window.enterEdit('user');
  }
  if(focus==='model-settings'){
    await waitFor(()=>document.querySelector('#model-settings-overview .api-status-item'));
    if(document.getElementById('api-edit-mode').hidden)window.toggleApiEdit(true);
  }
  spotlight(node);
}
async function focusMemory(s){
  if(path!=='/memory/'+encodeURIComponent(s.target))return;
  const rel=section==='relationship';
  const module=document.getElementById(rel?'module-relation':'module-base');
  const edit=await waitFor(()=>module.querySelector('.btn-edit'));
  if(module.classList.contains('editing'))return;
  await window.toggleEdit(edit);
  let node=module;
  const list=module.querySelector('.edit-mode .edit-list-container');
  if(rel && list && module.querySelector('.view-mode')?.dataset.mode!=='reverse'){
    const rows=Array.from(list.querySelectorAll('.rel-edit-card'));
    let card=rows.find(row=>row.querySelector('.input-key').value===s.self_key)
      || rows.find(row=>row.querySelector('.input-key').value===s.name);
    if(!card){
      card=window.createRelationCardElement(s.self_key,{});
      list.prepend(card);
    }
    const key=card.querySelector('.input-key');
    key.readOnly=true;
    card.prepend(el('strong',t('你','You','あなた')+' · '+s.name));
    node=card;
  }
  spotlight(node);
}
const hints={
  password:t('修改后需重新登录，进度会保留。','Sign in again after changing your password.','変更後に再ログインしてください。'),
  legal:t('阅读两份文件后确认。','Review and accept both documents.','両方の文書を確認してください。'),
  profile:t('修改显示名称，点空白处保存。','Edit your name and tap outside to save.','表示名を編集し、外側を押して保存。'),
  'user-persona':t('写下你的身份、性格和生活习惯。','Describe yourself and your habits.','自分の性格や習慣を書きましょう。'),
  'model-settings':t('填入当前线路的 Key，保存配置。','Enter your key and save.','キーを入力して保存。'),
  persona:t('写下 TA 的性格和说话习惯。','Describe their personality and voice.','相手の性格や口調を書きましょう。'),
  relationship:t('填写你们的关系，保存关系图谱。','Describe your relationship and save.','ふたりの関係を書いて保存。')
};
async function bridge(){
  const focus=query.get('focus');
  const step=steps.find(([id])=>id===section);
  if(!step)return;
  banner(hints[focus]||step[2]);
  window.obSaved=async()=>{
    try{
      const s=await api();
      if(s.status!=='active')return;
      const destination=first(s);
      const choices={account:s.password?links.legal:links.password,identity:s.named?links.persona:links.profile,model:links.model};
      banner((s.steps[section]?'✓ ':'')+steps.find(([id])=>id===destination)[1], next,
        destination===section&&choices[destination]?choices[destination]:'/onboarding?step='+destination);
    }catch{banner(error);}
  };
  if(path==='/profile')await focusProfile(focus);
  else if(path.startsWith('/memory/'))await focusMemory(await api());
}
async function chat(){
  const s=await api();
  if(s.status!=='active'||path!=='/chat/'+encodeURIComponent(s.target))return;
  if(!s.steps.identity||!s.steps.relationship||!s.steps.character){
    const key='ob-reminded:'+window.SakiPrivacyUser+':'+s.target;
    window.obBeforeSend=()=>{
      try{if(sessionStorage.getItem(key))return true;}catch{return true;}
      if(confirm(t('TA 还不太了解你。现在去完善人设与关系吗？取消可直接聊天。','Finish your personas and relationship now? Cancel to chat anyway.','人物設定と関係を整えますか？キャンセルで会話を続けます。'))){
        location.assign('/onboarding');return false;
      }
      try{sessionStorage.setItem(key,'1');}catch{}return true;
    };
  }
  window.obReply=async()=>{
    try{
      if((await api()).status==='completed'){
        const b=banner(finish,t('查看','View','確認'));
        setTimeout(()=>b.remove(),4000);
        delete window.obReply;
      }
    }catch{}
  };
}
async function load(){
  if(root){
    if(root.dataset.page==='deepseek'){deepseek();return;}
    render(await api(),query.get('step'));
  }else if(path==='/')await contacts();
  else if(mode==='active'){
    if(path.startsWith('/chat/'))await chat();
    else if(section)await bridge();
  }
}
if(mode==='active' && section==='character' && path.startsWith('/square')){
  window.obCreated=choose;
  window.obSquare='?onboarding=character';
}
function fail(){
  if(root)root.replaceChildren(paragraph(error),link(back,'/onboarding'),link('‹','/','secondary'));
  else if(section)banner(error);
}
load().catch(fail);
window.addEventListener('pageshow',e=>{
  if(e.persisted&&(root||path==='/'))location.reload();
});
if(root && root.dataset.page==='steps'){
  document.addEventListener('visibilitychange',async()=>{
    if(!document.hidden){
      try{
        const data=await api();
        if(data.status!=='active'||root.dataset.count!==String(count(data))||root.dataset.target!==(data.target||''))render(data);
      }catch{}
    }
  });
}
})();
