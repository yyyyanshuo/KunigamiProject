window.SakiAlbum = (() => {
  const language = document.documentElement.lang;
  const tr = (zh, ja, en) => language.startsWith('ja') ? ja : language.startsWith('en') ? en : zh;
  const labels = {
    limit: tr('最多 9 张，超出的图片未添加','9枚まで追加できます','Only the first 9 photos were kept'),
    reverse: tr('⇅ 反转顺序','⇅ 逆順','⇅ Reverse'),
    fold: tr('叠起','重ねる','Stack'), expand: tr('展开','展開','Expand'),
    manual: tr('手动','手動','Manual'), all: tr('全部','すべて','All'),
    remove: tr('移除','削除','Remove'), retry: tr('重试','再試行','Retry'),
    hint: tr('长按拖动排序','長押しで並べ替え','Hold to reorder')
  };
  function button(text, click) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'album-btn';
    b.textContent = text;
    b.onclick = click;
    return b;
  }
  function order(box, items, render) {
    if (items.length < 2) return;
    const bar = document.createElement('div');
    bar.className = 'album-order';
    bar.append(items.length + '/9 · ' + labels.hint, button(labels.reverse, () => {
      items.reverse();
      render();
    }));
    box.append(bar);
  }
  function tile(card, img, items, item, render, sources) {
    const index = items.indexOf(item);
    card.dataset.albumIndex = index;
    img.draggable = false;
    img.tabIndex = 0;
    img.classList.add('album-handle');
    const number = document.createElement('span');
    number.className = 'album-number';
    number.textContent = index + 1;
    if (items.length > 1) img.parentNode.append(number);
    function move(to) {
      if (card.closest('fieldset:disabled')) return;
      if (to === index || to < 0 || to >= items.length) return;
      items.splice(to, 0, ...items.splice(index, 1));
      render();
    }
    img.onkeydown = e => {
      if (e.key === 'Enter') view(sources(), index);
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault();
        move(index + (e.key === 'ArrowLeft' ? -1 : 1));
      }
    };
    let active = false, timer, target, suppress = false;
    const stop = () => {
      clearTimeout(timer);
      card.classList.remove('album-moving');
      target?.classList.remove('album-target');
      active = false;
      target = null;
    };
    img.onclick = () => { if (!suppress) view(sources(), index); };
    img.oncontextmenu = e => e.preventDefault();
    img.onpointerdown = e => {
      if (card.closest('fieldset:disabled')) return;
      if (!e.isPrimary || e.button !== 0) return;
      suppress = false;
      img.setPointerCapture(e.pointerId);
      const x = e.clientX, y = e.clientY;
      const start = () => {
        if (items.length < 2) return;
        active = true;
        suppress = true;
        card.classList.add('album-moving');
        img.setPointerCapture(e.pointerId);
        navigator.vibrate?.(12);
      };
      if (e.pointerType !== 'mouse') timer = setTimeout(start, 300);
      img.onpointermove = ev => {
        if (!ev.buttons) return;
        if (!active && Math.hypot(ev.clientX-x, ev.clientY-y) > 7) {
          clearTimeout(timer);
          if (ev.pointerType === 'mouse') start();
        }
        if (!active) return;
        target?.classList.remove('album-target');
        target = document.elementFromPoint(ev.clientX, ev.clientY)?.closest('[data-album-index]');
        if (target?.parentElement !== card.parentElement) target = null;
        target?.classList.add('album-target');
        const panel = card.closest('.image-composer-body, .moment-modal-body, .modal-body');
        if (panel) {
          const rect = panel.getBoundingClientRect();
          if (ev.clientY < rect.top+35) panel.scrollTop -= 12;
          if (ev.clientY > rect.bottom-35) panel.scrollTop += 12;
        }
      };
    };
    img.addEventListener('touchmove', e => { if (active && e.cancelable) e.preventDefault(); }, {passive:false});
    img.onlostpointercapture = stop;
    img.onpointercancel = stop;
    img.onpointerup = () => {
      const dest = target?.dataset.albumIndex;
      stop();
      if (dest != null) move(Number(dest));
    };
  }
  function picker(grid, items, render, add) {
    grid.replaceChildren();
    grid.classList.add('album-grid');
    order(grid, items, render);
    items.forEach((item, index) => {
      const card = document.createElement('div');
      card.className = 'album-card preview-item';
      const frame = document.createElement('div');
      frame.className = 'preview-image-wrap';
      const img = new Image();
      img.src = item.url;
      img.alt = String(index + 1);
      const remove = button('×', () => {
        URL.revokeObjectURL(item.url);
        items.splice(index, 1);
        render();
      });
      remove.className = 'preview-delete';
      remove.setAttribute('aria-label', labels.remove + ' ' + (index + 1));
      frame.append(img, remove);
      const modes = document.createElement('div');
      modes.className = 'preview-mode-row';
      for (const mode of ['ai', 'manual']) {
        const choice = button(mode === 'ai' ? 'AI' : labels.manual, () => {
          if (item.mode === mode) return;
          item.mode = mode;
          render();
          if (mode === 'manual') grid.querySelector('[data-idx="'+index+'"]').focus();
        });
        choice.className = 'preview-mode-btn';
        choice.dataset.mode = mode;
        choice.setAttribute('aria-pressed', String(item.mode === mode));
        choice.classList.toggle('active', item.mode === mode);
        modes.append(choice);
      }
      const area = document.createElement('textarea');
      area.className = 'preview-description';
      area.dataset.idx = index;
      area.hidden = item.mode !== 'manual';
      area.placeholder = tr('图片描述','画像の説明','Description') + ' ' + (index+1);
      area.value = item.description;
      area.oninput = () => item.description = area.value;
      card.append(frame, modes, area);
      grid.append(card);
      tile(card, img, items, item, render, () => items.map(entry => entry.url));
    });
    if (items.length < 9) {
      const plus = button('＋', add);
      plus.className = 'upload-add-btn';
      plus.setAttribute('aria-label', tr('添加图片','画像を追加','Add photos'));
      grid.append(plus);
    }
  }
  function summary(items) {
    const n = items.length, ai = items.filter(item=>item.mode==='ai').length;
    return tr('共 '+n+' 张，AI 识图 '+ai+' 张，手动描述 '+(n-ai)+' 张',
      '全'+n+'枚 · AI '+ai+'枚 · 手動 '+(n-ai)+'枚',
      n+' photos · '+ai+' AI · '+(n-ai)+' manual');
  }
  function view(urls, index) {
    if (!urls[index]) return;
    const dialog = document.createElement('dialog');
    dialog.className = 'album-view';
    dialog.innerHTML = '<header></header><main><img alt=""></main><footer></footer>';
    const [head, stage, strip] = dialog.children;
    const image = stage.firstChild, count = document.createElement('span');
    const save = document.createElement('a');
    save.download = '';
    save.textContent = '↓';
    save.title = tr('保存图片','保存','Save');
    const close = () => dialog.close();
    const previousFocus = document.activeElement;
    dialog.addEventListener('close',()=>previousFocus?.focus({preventScroll:true}));
    head.append(button('×', close), count, save);
    let scale = 1, x = 0, y = 0;
    function zoom(value) {
      scale = Math.max(1, Math.min(5,value));
      x = Math.max(-image.width*(scale-1)/2, Math.min(image.width*(scale-1)/2,x));
      y = Math.max(-image.height*(scale-1)/2, Math.min(image.height*(scale-1)/2,y));
      image.style.transform = 'translate('+x+'px,'+y+'px) scale('+scale+')';
    }
    const retry = button(labels.retry, () => show(index));
    stage.append(retry);
    function show(i) {
      if (!urls[i]) return;
      index = i;
      zoom(1);
      retry.hidden = true;
      image.src = save.href = urls[i];
      count.textContent = (i+1)+' / '+urls.length;
      Array.from(strip.children).forEach((b,j) => b.classList.toggle('chosen', j===i));
      strip.children[i].scrollIntoView({block:'nearest', inline:'center'});
    }
    image.onerror = () => retry.hidden = false;
    urls.forEach((url,i) => {
      const thumb = button('', () => show(i));
      const pic = new Image();
      pic.src = url;
      pic.alt = String(i+1);
      thumb.append(pic);
      strip.append(thumb);
    });
    image.draggable = false;
    stage.ondblclick = () => zoom(scale === 1 ? 2 : 1);
    let start, distance;
    const span = touches => Math.hypot(touches[0].clientX-touches[1].clientX, touches[0].clientY-touches[1].clientY);
    stage.ontouchstart = e => {
      const p = e.touches[0];
      start = {left:p.clientX, top:p.clientY, x,y,scale, pinch:e.touches.length>1};
      if (start.pinch) distance = span(e.touches);
    };
    stage.ontouchmove = e => {
      if (!start) return;
      if (e.touches.length===2) zoom(start.scale*span(e.touches)/distance);
      else if (scale>1 && !start.pinch) {
        x = start.x+e.touches[0].clientX-start.left;
        y = start.y+e.touches[0].clientY-start.top;
        zoom(scale);
      }
    };
    stage.ontouchend = e => {
      if (!start || scale>1 || start.pinch) return;
      const dx = e.changedTouches[0].clientX-start.left, dy = e.changedTouches[0].clientY-start.top;
      if (Math.abs(dx)>50 && Math.abs(dx)>Math.abs(dy)) show(index+(dx<0?1:-1));
      else if (dy>90) close();
    };
    dialog.onkeydown = e => {
      e.stopPropagation();
      if (e.key==='ArrowLeft') show(index-1);
      if (e.key==='ArrowRight') show(index+1);
    };
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
    show(index);
  }
  function photos(node) {
    const imgs = Array.from(node.parentElement.querySelectorAll('.photo-item img'));
    view(imgs.map(img=>img.src), imgs.indexOf(node.querySelector('img')));
  }
  function albumKey(urls) {
    return location.pathname + ':' + urls.map(url=>new URL(url,'https://local.invalid').pathname).join('|');
  }
  function preference(key, value, fallback = false) {
    try {
      const name = 'saki.album.' + window.SakiPrivacyUser + '.' + key;
      if (value !== undefined) localStorage.setItem(name, value ? '1':'0');
      const stored = localStorage.getItem(name);
      return stored === null ? fallback : stored==='1';
    } catch { return fallback; }
  }
  function stack(cover, images) {
    cover.classList.add('album-stack');
    cover.style.setProperty('--step', images.length > 2 ? '10px' : '5px');
    images.slice(1,3).reverse().map(img => {
      const layer = document.createElement('span');
      layer.className = 'album-layer';
      layer.style.backgroundImage = 'url("'+img.src+'")';
      cover.prepend(layer);

    });
    const badge = document.createElement('span');
    badge.className = 'album-badge';
    badge.textContent = '▧ '+images.length;
    cover.append(badge);
  }
  function mount(group) {
    const images = Array.from(group.querySelectorAll('[data-album-photo]'));
    if (images.length < 2) return;
    const urls = images.map(i=>i.src);
    const wrappers = Array.from(group.querySelectorAll('.message-wrapper'));
    const positions = images.map(img=>wrappers.indexOf(img.closest('.message-wrapper')));
    if (positions.some((pos,i)=>pos!==positions[0]+i)) return;
    images.forEach((img,i) => {
      img.parentElement.onclick = () => {
        if (!document.body.classList.contains('selection-mode')) view(urls,i);
      };
    });

    const rows = images.map(img=>img.closest('.message-wrapper'));
    const key = group.dataset.id ? location.pathname + ':message:' + group.dataset.id : albumKey(urls);
    let expanded = preference(key, undefined, preference(albumKey(urls)));
    const cover = images[0].parentElement;
    const toggle = button('', () => {
      const box = document.getElementById('chatContainer');
      const top = cover.getBoundingClientRect().top;
      expanded = !expanded;
      preference(key,expanded);
      paint();
      const delta = cover.getBoundingClientRect().top - Math.max(box.getBoundingClientRect().top,top);
      box.scrollBy({top:delta,behavior:'instant'});
    });
    toggle.classList.add('album-toggle');
    function paint() {
      cover.querySelectorAll('.album-layer,.album-badge').forEach(node=>node.remove());
      cover.classList.remove('album-stack');
      if (!expanded) stack(cover, images);
      toggle.textContent = expanded ? '⌃ '+labels.fold : '⌄ '+labels.expand;
      toggle.setAttribute('aria-expanded',String(expanded));
      (expanded ? images.at(-1).parentElement : cover).after(toggle);
      rows.slice(1).forEach(row => {
        row.querySelector('.bubble').hidden = !expanded;
        row.classList.toggle('album-empty', !expanded && !row.querySelector('.controls-container'));
      });
    }
    paint();
  }
  return {picker,summary,stack,view,photos,preference,albumKey,mount,button,labels,
    layoutLabel:tr('展示方式','表示形式','Display')};
})();
