window.SakiBatch = (() => {
  const el = id => document.getElementById(id);
  const t = s => SakiI18n.t(s);
  // Each picker owns its anchor. Never include a preview or another chat in a range.
  function bindSelection(root, active, marker, changed, signal) {
    const holdMs = 450, tolerance = 10;
    let anchor, timer, target, held, startX, startY;
    function pick(group, range) {
      if (range && anchor && root.contains(anchor)) {
        const groups = Array.from(root.querySelectorAll('.message-group'));
        const a = groups.indexOf(anchor), b = groups.indexOf(group);
        groups.slice(Math.min(a,b), Math.max(a,b)+1).forEach(item => item.classList.add(marker));
        navigator.vibrate?.(50);
      } else group.classList.toggle(marker);
      anchor = group;
      changed();
    }
    function cancel() {
      clearTimeout(timer);
      held = false;
      target = null;
    }
    // Capture before links and card actions. Leave normal chat interactions untouched.
    const on = (type, fn) => root.addEventListener(type, fn, {signal, passive:false, capture:true});
    on('click', e => {
      const group = e.target.closest('.message-group');
      if (!active() || !group) return;
      e.preventDefault();
      e.stopPropagation();
      pick(group, e.shiftKey);
    });
    on('touchstart', e => {
      cancel();
      if (!active() || e.touches.length !== 1) return;
      target = e.target.closest('.message-group');
      if (!target) return;
      startX = e.touches[0].clientX;
      startY = e.touches[0].clientY;
      timer = setTimeout(() => {
        if (active() && root.contains(target)) { held = true; pick(target, true); }
      },holdMs);
    });
    // Some devices report tiny movements even when the finger is resting.
    on('touchmove', e => {
      if (!target) return;
      if (e.touches.length !== 1) return cancel();
      const point = e.touches[0];
      if (Math.hypot(point.clientX-startX, point.clientY-startY) > tolerance) cancel();
    });
    root.addEventListener('scroll', cancel, {signal, passive:true});
    on('touchcancel', cancel);
    on('touchend', e => {
      if (target && active() && root.contains(target)) {
        if (e.cancelable) e.preventDefault();
        if (!held) pick(target,false);
      }
      cancel();
    });
    for (const type of ['selectstart','contextmenu','dragstart']) {
      on(type, e => {
        if (active() && e.target.closest?.('.message-group')) e.preventDefault();
      });
    }
    signal?.addEventListener('abort',cancel);
    return () => { cancel(); anchor = null; };
  }

  // Store PNGs without recompressing. ZIP headers use little-endian fields.
  async function archive(files) {
    const table = Uint32Array.from({length:256}, (_,x) => {
      for (let i=0;i<8;i++) x = (x>>>1) ^ ((x&1) ? 0xedb88320 : 0);
      return x;
    });
    const entries = [], directory = [];
    let offset = 0, size = 0;
    for (const file of files) {
      let crc = -1;
      for (const byte of new Uint8Array(await file.arrayBuffer())) crc = table[(crc^byte)&255] ^ (crc>>>8);
      const name = new TextEncoder().encode(file.name);
      const header = new Uint8Array(30 + name.length);
      const h = new DataView(header.buffer);
      h.setUint32(0,0x04034b50,true);
      h.setUint16(4,20,true);
      const date = new Date(file.lastModified);
      h.setUint16(12,((date.getFullYear()-1980)<<9)|((date.getMonth()+1)<<5)|date.getDate(),true);
      h.setUint32(14,~crc,true);
      h.setUint32(18,file.size,true);
      h.setUint32(22,file.size,true);
      h.setUint16(26,name.length,true);
      header.set(name,30);
      const record = new Uint8Array(46+name.length);
      const r = new DataView(record.buffer);
      r.setUint32(0,0x02014b50,true);
      r.setUint16(4,20,true);
      record.set(header.subarray(4,30),6);
      r.setUint32(42,offset,true);
      record.set(name,46);
      entries.push(header,file);
      directory.push(record);
      size += record.length;
      offset += header.length + file.size;
    }
    if (offset+size >= 0xffffffff || files.length >= 65535) throw new Error('ZIP size limit');
    const end = new Uint8Array(22);
    const v = new DataView(end.buffer);
    v.setUint32(0,0x06054b50,true);
    v.setUint16(8,files.length,true);
    v.setUint16(10,files.length,true);
    v.setUint32(12,size,true);
    v.setUint32(16,offset,true);
    return new Blob([...entries,...directory,end],{type:'application/zip'});
  }

  function create(source, capture) {
    const life = new AbortController();
    const list = el('batchList'), picture = el('batchPicture'), preview = el('batchPreview');
    const strip = el('batchStrip'), hide = el('batchHide'), status = el('batchStatus');
    const pages = [page()];
    let index = 0, mode = 'edit', job, start, zip;
    function page() { return { selected:new Set(), top:0 }; }
    function release(p) {
      if (p.url) URL.revokeObjectURL(p.url);
      p.url = p.blob = null;
      zip = null;
    }
    function fileAt(i) {
      return new File([pages[i].blob], 'chat_'+String(i+1).padStart(3,'0')+'.png',{type:'image/png'});
    }
    function files() { return pages.map((_,i)=>fileAt(i)); }
    function canShare(all) {
      try {
        return !!(navigator.share && navigator.canShare?.({files:all ? files() : [fileAt(index)]}));
      } catch { return false; }
    }
    const shareGroup=el('batchShareGroup'), downloadGroup=el('batchDownloadGroup');
    const groups=[shareGroup,downloadGroup];
    function closeMenus() {
      for (const group of groups) {
        group.querySelector('.batchOptions').hidden=true;
        group.querySelector('.batchArrow').setAttribute('aria-expanded','false');
      }
    }
    function positionMenu() {
      const menu=el('batchSave').querySelector('.batchOptions:not([hidden])');
      if (!menu) return;
      menu.classList.remove('above');
      const viewport=window.visualViewport;
      const bottom=viewport ? viewport.offsetTop+viewport.height : window.innerHeight;
      const inset=parseFloat(getComputedStyle(menu).marginBottom) || 0;
      if (menu.getBoundingClientRect().bottom > bottom-inset-6) menu.classList.add('above');
    }
    window.addEventListener('resize',positionMenu,{signal:life.signal});
    window.visualViewport?.addEventListener('resize',positionMenu,{signal:life.signal});
    window.visualViewport?.addEventListener('scroll',positionMenu,{signal:life.signal});
    function setScope(group,scope) {
      group.dataset.scope=scope;
      for (const option of group.querySelectorAll('[data-scope]')) {
        const active=option.dataset.scope===scope;
        option.setAttribute('aria-pressed',String(active));
        if (active) group.firstElementChild.textContent=option.textContent;
      }
    }
    for (const group of groups) {
      const arrow=group.querySelector('.batchArrow'), menu=group.querySelector('.batchOptions');
      setScope(group,'all');
      group.addEventListener('click',event=>{
        const option=event.target.closest('button[data-scope]');
        if (option) {
          setScope(group,option.dataset.scope);
          closeMenus();
          arrow.focus({preventScroll:true});
        } else if (event.target===arrow) {
          const open=menu.hidden;
          closeMenus();
          menu.hidden=!open;
          if (open) positionMenu();
          arrow.setAttribute('aria-expanded',String(open));
        } else closeMenus();
      },{signal:life.signal});
    }
    document.addEventListener('pointerdown',e=>{
      if (!e.target.closest('.batchSplit')) closeMenus();
    },{signal:life.signal});
    document.addEventListener('keydown',e=>{
      if (e.key==='Escape') {
        const arrow=el('batchSave').querySelector('[aria-expanded="true"]');
        closeMenus();
        arrow?.focus({preventScroll:true});
      }
    },{signal:life.signal});
    function refreshActions() {
      el('batchCopy').hidden=!(navigator.clipboard?.write && window.ClipboardItem);
      const all=canShare(true), current=canShare(false);
      shareGroup.hidden=!all && !current;
      shareGroup.querySelector('.batchArrow').hidden=!(all && current);
      if (!all || !current) setScope(shareGroup,all?'all':'current');
    }
    function notice(message) {
      status.textContent = message;
      status.hidden = !message;
    }
    function on(id,type,fn) {
      el(id).addEventListener(type,fn,{signal:life.signal});
    }
    const copies = source.map(item => {
      const node = item.cloneNode(true);
      node.classList.remove('selected');
      for (const child of [node,...node.querySelectorAll('*')]) {
        child.removeAttribute('id');
        for (const attr of Array.from(child.attributes)) if (attr.name.startsWith('on')) child.removeAttribute(attr.name);
        if (child.matches('a,button,input,textarea,[tabindex]')) child.tabIndex = -1;
      }
      return node;
    });
    list.replaceChildren(...copies);
    list.style.backgroundImage = getComputedStyle(document.body).backgroundImage;
    list.style.backgroundSize = 'cover';
    list.style.backgroundPosition = 'center';
    hide.checked = el('hideChatNameCheckbox').checked;
    const reset = bindSelection(list,()=>mode==='edit','batch-picked',()=>{
      const p=pages[index];
      release(p);
      p.selected = new Set(copies.flatMap((node,i)=>node.classList.contains('batch-picked') ? [i] : []));
      notice('');
      update();
    },life.signal);

    function update() {
      const n=pages[index].selected.size;
      el('batchCount').textContent = mode==='preview' ? t('左右滑动切换图片') :
        t('已选消息')+' '+n+' / '+source.length;
      el('batchPrev').disabled = !index;
      el('batchNext').disabled = !n;
      el('batchFinish').disabled = !pages.some(p=>p.selected.size);
    }
    function draw() {
      closeMenus();
      const edit = mode==='edit', ready = mode==='preview';
      el('batchTitle').textContent = ready ? (index+1)+' / '+pages.length :
        t('第 {n} 张').replace('{n}',index+1);
      el('batchBack').hidden = edit;
      el('batchCount').hidden = !edit;
      list.hidden = !edit;
      preview.hidden = edit;
      picture.hidden = !ready;
      el('batchEdit').hidden = !edit;
      el('batchSave').hidden = !ready;
      hide.disabled = mode==='busy';
      strip.hidden = mode==='busy';
      strip.replaceChildren();
      update();
      if (ready) {
        refreshActions();
        picture.src = pages[index].url;
        preview.scrollTop = 0;
      } else picture.removeAttribute('src');
      pages.forEach((p,i)=>{
        const btn = document.createElement('button');
        btn.textContent = String(i+1);
        btn.setAttribute('aria-current',String(i===index));
        if (ready) {
          const thumb = new Image();
          thumb.src=p.url;
          thumb.alt='';
          btn.prepend(thumb);
        }
        btn.onclick = ()=>go(i);
        strip.appendChild(btn);
      });
      const action = document.createElement('button');
      action.className = 'batchDelete';
      action.textContent = ready ? t('追加图片') : t('删除本张');
      action.hidden = !ready && pages.length===1;
      action.onclick = () => {
        if (ready) { pages.push(page()); editAt(pages.length-1); }
        else {
          release(pages[index]);
          pages.splice(index,1);
          editAt(Math.min(index,pages.length-1));
        }
      };
      strip.appendChild(action);
      const current=strip.children[index];
      if (current) strip.scrollLeft=current.offsetLeft-strip.offsetLeft-strip.clientWidth/2;
    }
    function editAt(i) {
      job?.abort();
      mode='edit';
      index=i;
      reset();
      copies.forEach((node,k)=>node.classList.toggle('batch-picked',pages[i].selected.has(k)));
      notice('');
      draw();
      list.scrollTop=pages[i].top;
    }
    function go(i) {
      if (mode==='busy' || i<0 || i>=pages.length) return;
      if (mode==='edit') {
        pages[index].top=list.scrollTop;
        editAt(i);
      } else { index=i; notice(''); draw(); }
    }
    async function finish() {
      const current=pages[index];
      if (mode==='edit') current.top=list.scrollTop;
      for (let i=pages.length-1;i>=0;i--) if (!pages[i].selected.size) pages.splice(i,1);
      if (!pages.length) { pages.push(page()); editAt(0); return; }
      const destination=pages.includes(current) ? pages.indexOf(current) : pages.length-1;
      job?.abort();
      job=new AbortController();
      const {signal}=job;
      mode='busy';
      index=Math.min(index,pages.length-1);
      draw();
      try {
        for (let i=0;i<pages.length;i++) {
          const p=pages[i];
          if (p.blob) continue;
          index=i;
          el('batchTitle').textContent=t('第 {n} 张').replace('{n}',i+1);
          notice(t('正在生成图片…')+' '+(i+1)+' / '+pages.length);
          const blob=await capture(hide.checked,signal,Array.from(p.selected,k=>source[k]));
          signal.throwIfAborted();
          p.blob=blob;
          p.url=URL.createObjectURL(blob);
        }
        index=destination;
        mode='preview';
        notice('');
        draw();
      } catch {
        if (!signal.aborted) { editAt(index); notice(t('生成失败，请重试或减少消息数量')); }
      }
    }
    on('batchPrev','click',()=>go(index-1));
    on('batchNext','click',()=>{
      if (index===pages.length-1) pages.push({...page(),top:list.scrollTop});
      go(index+1);
    });
    on('batchFinish','click',finish);
    on('batchBack','click',()=>editAt(index));
    on('batchHide','change',()=>{
      pages.forEach(release);
      if (mode==='preview') finish();
    });
    on('batchPreview','touchstart',e=>{start=e.touches.length===1?e.touches[0]:null;});
    preview.addEventListener('touchmove',e=>{
      if (!start || e.touches.length!==1) {start=null;return;}
      const point=e.touches[0];
      if (e.cancelable && Math.abs(point.clientX-start.clientX)>Math.abs(point.clientY-start.clientY)*1.5)
        e.preventDefault();
    },{passive:false,signal:life.signal});
    on('batchPreview','touchcancel',()=>{start=null;});
    on('batchPreview','touchend',e=>{
      if (!start || mode!=='preview') return;
      const end=e.changedTouches[0], dx=end.clientX-start.clientX;
      if (Math.abs(dx)>45 && Math.abs(dx)>Math.abs(end.clientY-start.clientY)*1.5) {
        if (e.cancelable) e.preventDefault();
        go(index-Math.sign(dx));
      }
      start=null;
    });
    function download(blob,name) {
      const link=document.createElement('a');
      link.href=URL.createObjectURL(blob);
      link.download=name;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(()=>URL.revokeObjectURL(link.href),60000);
    }
    on('batchCopy','click',async()=>{
      const url=pages[index].url;
      try {
        await navigator.clipboard.write([new ClipboardItem({'image/png':pages[index].blob})]);
        if (picture.src===url) notice(t('复制成功！'));
      } catch {
        if (picture.src===url) notice(t('复制失败，请尝试长按或下载'));
      }
    });
    on('batchDownload','click',async()=>{
      if (downloadGroup.dataset.scope==='current') {
        const file=fileAt(index);
        download(file,file.name);
        return;
      }
      const signal=job.signal;
      try {
        zip ||= archive(files());
        const blob=await zip;
        if (!signal.aborted) download(blob,'chat_images.zip');
      } catch { zip=null; if (!signal.aborted) notice(t('打包失败，请逐张下载')); }
    });
    on('batchShare','click',async()=>{
      try {
        const selection=shareGroup.dataset.scope==='all' ? files() : [fileAt(index)];
        await navigator.share({files:selection});
      }
      catch (err) { if (err.name!=='AbortError') notice(t('分享失败，请尝试长按或下载')); }
    });
    editAt(0);
    return {
      dispose() {
        job?.abort();
        life.abort();
        pages.forEach(release);
        list.replaceChildren();
        strip.replaceChildren();
        picture.removeAttribute('src');
        notice('');
        el('batchPanel').hidden=true;
      }
    };
  }
  return {bindSelection,create};
})();
