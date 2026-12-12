(function(global) {
  'use strict';
  const t = (text, values) => global.SakiI18n.t(text, values);
  const PREVIEW_TAG = '[IMAGE](preview.jpg)(preview)';

  function compose(caption, imageTag) {
    const text = String(caption || '').trim();
    const complete = global.KunigamiImageTags.findAll(text);
    const positions = Array.from(text.matchAll(/\[(?:图片|画像|IMAGE)\](?!\()/g))
      .filter(m => !complete.some(tag => m.index >= tag.start && m.index < tag.end));
    if (positions.length > 1) throw new Error(t('一张图片只能指定一个位置，请删除多余的 [图片]。'));
    const at = positions[0];
    const before = (at ? text.slice(0, at.index) : text).trimEnd();
    const after = (at ? text.slice(at.index + at[0].length) : '').trimStart();
    // Space separates the delimiter from URLs; never rewrite slashes within text/tags.
    const beforeIsUrl = /https?:\/\/\S+$/.test(before);
    const left = before ? before + (before.endsWith('/') && !beforeIsUrl ? ' ' : ' / ') : '';
    const right = after ? (after.startsWith('/') ? ' ' : ' / ') + after : '';
    return left + imageTag + right;
  }

  function prepareTranslation(source) {
    source = String(source || '').trim();
    compose(source, PREVIEW_TAG); // Validate image positions before requesting a translation.
    let prefix = '__SAKI_CAPTION_';
    while (source.includes(prefix)) prefix += 'X_';
    const literals = [], tokens = [];
    const tags = new Map(global.KunigamiImageTags.findAll(source).map(tag => [tag.start, tag]));
    let text = '';
    for (let index = 0; index < source.length;) {
      const tag = tags.get(index);
      const match = tag ? tag.raw : source.slice(index).match(/^(?:https?:\/\/[^\s<>\[\]]+|\[(?:图片|画像|IMAGE)\](?!\()|\/)/)?.[0];
      if (match) {
        const token = prefix + tokens.length + '__';
        tokens.push(token); literals.push(match); text += token; index += match.length;
      } else { text += source[index++]; }
    }
    const pattern = new RegExp(prefix + '\\d+__', 'g');
    const hasText = Boolean(text.replace(pattern, '').trim());
    return {text, tokens, hasText, restore(result) {
      const invalid = () => new Error(t('译文中的图片位置或分隔符发生变化，请重试。'));
      if (typeof result !== 'string' || !result.trim()) throw invalid();
      const found = result.match(pattern) || [];
      if (found.length !== tokens.length || found.some((token, index) => token !== tokens[index])) throw invalid();
      const plain = result.replace(pattern, '');
      if ((hasText && !plain.trim()) || /\/|\[(?:图片|画像|IMAGE)\]/.test(plain) || plain.includes(prefix)) throw invalid();
      // Replace in one pass so literal text can never become another replacement token.
      const restored = result.replace(pattern, token => literals[tokens.indexOf(token)]).trim();
      compose(restored, PREVIEW_TAG);
      return restored;
    }};
  }

  function create(options) {
    const el = id => document.getElementById(id);
    const modal = el('imageDescriptionModal'), fields = el('imageComposerFields');
    const prompt = el('imageVisionPrompt'), caption = el('imageCaption');
    const confirm = el('imageDescriptionConfirm'), cancel = el('imageDescriptionCancel');
    const status = el('imageComposerStatus'), fallback = el('imageManualFallback');
    const translationRow = el('imageCaptionTranslationRow'), translationInput = el('imageCaptionTranslationInput');
    const translationButton = el('imageCaptionTranslationButton');
    const savedPrompts = global.SakiVisionPrompts?.attach(prompt, el('imagePromptPresets'));
    let state = null, busy = false, previousFocus = null;

    const tray = document.createElement('div');
    fields.prepend(tray);
    const album = global.SakiAlbum;
    const makeItem = file => ({file, url:URL.createObjectURL(file), mode:'ai', description:''});
    const uploadKey = (item, instruction) => JSON.stringify([item.mode,
      item.mode === 'ai' ? instruction : item.description.trim()]);
    const isProcessed = (item, instruction) => item.uploaded?.key === uploadKey(item, instruction);
    const bulk = modal.querySelector('.album-bulk');
    const layout = document.createElement('div');
    layout.className = 'album-layout';
    bulk.after(layout);
    function draw() {
      const {items} = state;
      const multi = items.length > 1;
      updateConfirmLabel();
      confirm.disabled = !items.length || busy || !!state.translation;
      album.picker(tray, items, draw, () => {
        const picker = document.createElement('input');
        picker.type = 'file';
        picker.multiple = true;
        picker.accept = 'image/*';
        picker.onchange = () => {
          if (state?.items !== items || busy) return;
          if (items.length+picker.files.length>9) alert(album.labels.limit);
          items.push(...Array.from(picker.files).slice(0,9-items.length).map(makeItem));
          draw();
        };
        picker.click();
      });
      bulk.hidden = layout.hidden = !multi;
      layout.replaceChildren();
      if (multi) {
        const choices = document.createElement('div');
        choices.className = 'image-description-modes';
        layout.append(album.layoutLabel, choices);
        [album.labels.fold,album.labels.expand].forEach((label,i) => {
          const option = album.button(label,()=>{state.expanded=!!i; draw();});
          option.className = 'image-description-mode';
          option.classList.toggle('active',state.expanded===!!i);
          option.setAttribute('aria-pressed', String(state.expanded===!!i));
          choices.append(option);
        });
      }
      bulk.querySelectorAll('button').forEach(b => {
        const active = items.every(i=>i.mode===b.dataset.mode);
        b.classList.toggle('active',active);
        b.setAttribute('aria-pressed',String(active));
      });
      const hasAI = items.some(item=>item.mode==='ai');
      el('imagePromptPanel').hidden = !hasAI;
      el('imageDescriptionHelp').textContent = !items.length ? '' :
        (multi ? album.summary(items)+' · ' : '') + t(hasAI ?
          'AI 会自动理解图片内容，此操作会消耗较多 Token。' :
          '手动描述最多4000字，仅供角色理解，不显示在图片气泡上。');
      if (!items.includes(state.failed) || state.failed?.mode==='manual') fallback.hidden = true;
      preview();
    }
    function notice(message = '', error = false) {
      status.textContent = message;
      status.classList.toggle('error', error);
    }
    function updateConfirmLabel() {
      if (!state) return;
      const index = state.retryUpload && !busy
        ? state.items.findIndex(item => !isProcessed(item, prompt.value.trim())) : -1;
      confirm.textContent = index >= 0
        ? t('从第{index}张继续', {index: index + 1})
        : t('发送') + (state.items.length > 1 ? ' ('+state.items.length+')' : '');
    }
    function setBusy(value) {
      busy = value;
      fields.disabled = value;
      cancel.disabled = value;
      updateConfirmLabel();
      updateTranslationUi();
    }
    function updateTranslationUi() {
      const translating = Boolean(state?.translation);
      translationButton.disabled = busy || translating;
      translationButton.textContent = t(translating ? '翻译中...' : '翻译');
      confirm.disabled = busy || translating || !state?.items.length;
      modal.setAttribute('aria-busy', String(busy || translating));
    }
    function setMode(mode) {
      state.items.forEach(item=>item.mode=mode);
      draw();
      if (mode === 'manual') tray.querySelector('textarea')?.focus();
    }
    function preview() {
      const target = el('imageMessagePreview');
      target.replaceChildren();
      try {
        const message = compose(caption.value, PREVIEW_TAG);
        for (const segment of options.splitBubbles(message)) {
          if (segment !== PREVIEW_TAG) {
            const bubble = document.createElement('div');
            bubble.textContent = segment;
            target.append(bubble);
            continue;
          }
          const images = state.items.map(item => {
            const image = new Image();
            image.src = item.url;
            image.alt = t('待发送图片预览');
            return image;
          });
          for (const image of state.expanded ? images : images.slice(0,1)) {
            const bubble = document.createElement('div');
            bubble.className = 'album-preview';
            bubble.append(image);
            if (!state.expanded && images.length>1) album.stack(bubble,images);
            target.append(bubble);
          }
        }
      } catch (error) { target.textContent = error.message; }
    }
    function close() {
      if (!state) return;
      state.translation?.controller.abort();
      state.items.forEach(item=>URL.revokeObjectURL(item.url));
      tray.replaceChildren();
      state = null;
      modal.classList.remove('show');
      el('imageMessagePreview').replaceChildren();
      previousFocus?.focus({preventScroll:true});
    }
    function open(file) {
      if (busy || state || !options.canSend()) return;
      previousFocus = document.activeElement;
      const files = Array.isArray(file) ? file : [file];
      if (files.length>9) alert(album.labels.limit);
      state = {items:files.slice(0,9).map(makeItem), expanded:album?.preference('default') || false, draft: options.getDraft(),
        source: options.getDraftSource?.() || null, translation: null};
      state.translatedCaption = state.source ? state.draft : null;
      prompt.value = ''; savedPrompts?.reset(); savedPrompts?.load(); caption.value = state.draft;
      translationInput.value = '';
      const translationSettings = options.translationSettings();
      translationRow.hidden = !translationSettings.enabled;
      translationInput.placeholder = translationSettings.placeholder;
      updateTranslationUi();
      fallback.hidden = true;
      el('imagePreviewSection').open = false;
      draw(); notice();
      modal.classList.add('show');
      options.resizeTranslationInput(translationInput);
      modal.querySelector('.image-composer-body').scrollTop = 0;
      modal.querySelector('[role="dialog"]').focus();
    }

    el('imageInsertPosition').onclick = () => {
      caption.setRangeText('[图片]', caption.selectionStart, caption.selectionEnd, 'end');
      caption.focus(); caption.dispatchEvent(new Event('input', {bubbles: true}));
    };
    caption.addEventListener('input', () => {
      if (!state) return;
      state.source = null; state.translatedCaption = null;
      preview();
    });
    translationInput.addEventListener('input', () => options.resizeTranslationInput(translationInput));
    translationInput.addEventListener('keydown', event => {
      if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
        event.preventDefault(); translationButton.click();
      }
    });
    translationButton.onclick = async () => {
      if (busy || !state || state.translation || translationRow.hidden) return;
      const source = translationInput.value.trim();
      if (!source) return;
      const session = state, draft = caption.value;
      const request = {controller: new AbortController()};
      try {
        const prepared = prepareTranslation(source);
        if (!prepared.hasText) { notice(t('没有可翻译的文字')); return; }
        session.translation = request; updateTranslationUi(); notice();
        const raw = await options.translate(prepared.text, {protectedTokens: prepared.tokens, signal: request.controller.signal});
        if (state !== session || session.translation !== request) return;
        const result = prepared.restore(raw);
        if ((caption.value || caption.value !== draft) && !global.confirm(t('用翻译结果替换当前草稿？'))) return;
        caption.value = result;
        session.source = source; session.translatedCaption = result;
        if (translationInput.value.trim() === source) translationInput.value = '';
        options.resizeTranslationInput(translationInput);
        preview(); notice();
      } catch (error) {
        if (state === session) notice(error.message || t('翻译失败，请重试'), true);
      } finally {
        if (state === session) { session.translation = null; updateTranslationUi(); }
      }
    };
    bulk.querySelectorAll('button').forEach(button => {
      button.onclick = () => { if (!busy) { setMode(button.dataset.mode); notice(); } };
    });
    fallback.onclick = () => {
      if (state.items.length===1) setMode('manual');
      else if (state.items.includes(state.failed)) { state.failed.mode='manual'; draw(); }
      fallback.hidden = true;
      notice();
    };
    cancel.onclick = () => { if (!busy) close(); };
    fields.addEventListener('input', updateConfirmLabel);
    modal.onclick = event => { if (event.target === modal && !busy) close(); };
    document.addEventListener('keydown', event => {
      // Disabling the focused translation button can move focus to <body>.
      if (state && event.key === 'Escape') { event.preventDefault(); if (!busy) close(); }
    });
    modal.addEventListener('keydown', event => {
      if (event.key === 'Tab') {
        const nodes = Array.from(modal.querySelectorAll('button, textarea, select, input, summary, [tabindex="0"]'))
          .filter(node => !node.matches(':disabled') && node.getClientRects().length);
        const index = nodes.indexOf(document.activeElement);
        if (nodes.length && ((event.shiftKey && index <= 0) || (!event.shiftKey && (index < 0 || index === nodes.length - 1)))) {
          event.preventDefault(); nodes[event.shiftKey ? nodes.length - 1 : 0].focus();
        }
      }
    });
    confirm.onclick = async () => {
      if (busy || !state?.items.length || state.translation) return;
      if (!options.canSend()) { notice(t('请等待当前消息发送完成。'), true); return; }
      const session = state;
      try {
        compose(caption.value, PREVIEW_TAG);
        const instruction = prompt.value.trim();
        for (const [i,item] of state.items.entries()) {
          const detail = item.description.trim();
          const prefix = state.items.length>1 ? '#'+(i+1)+' ' : '';
          if (item.mode==='manual' && !detail) throw new Error(prefix+t('请填写图片描述'));
          if (item.mode==='manual' && Array.from(detail).length>4000) throw new Error(prefix+t('图片描述不得超过4000字'));
          if (item.mode==='ai' && Array.from(instruction).length>2000) throw new Error(t('总结要求不得超过2000字'));
        }
        state.failed = null;
        setBusy(true); options.lock(true); fallback.hidden = true;
        for (const [i,item] of state.items.entries()) {
          const progress = state.items.length>1 ? (i+1)+'/'+state.items.length+' ' : '';
          const detail = item.description.trim();
          const key = uploadKey(item, instruction);
          if (!isProcessed(item, instruction)) {
            state.failed = item;
            notice(progress + t(item.mode === 'ai' ? '正在上传并识别图片…' : '正在上传图片…'));
            const body = new FormData();
            body.append('file', item.file);
            body.append('description_mode', item.mode);
            if (item.mode === 'ai') body.append('vision_prompt', instruction);
            else body.append('description', detail);
            const response = await options.fetch('/api/vision/upload', {method: 'POST', body});
            const data = await response.json();
            if (!response.ok || data.status !== 'success') {
              if (data.code === 'vision_failed') fallback.hidden = false;
              throw new Error(data.error || t('图片上传失败'));
            }
            item.uploaded = {key, data};
          }
        }
        state.failed = null;
        state.retryUpload = false;
        const results = state.items.map(item=>item.uploaded.data);
        const tags = results.map(data => `[IMAGE](${data.path})(${data.description})`);
        const message = compose(caption.value, tags.join(' / '));
        if (results.length>1) {
          const urls = results.map(data=>location.origin+'/api/user/image/'+encodeURIComponent(data.path));
          album.preference(album.albumKey(urls), state.expanded);
        }
        notice(t('正在发送图片消息…'));
        await options.send(message, () => {
          if (results.length>1) album.preference('default', session.expanded);
          options.clearDraft(session.draft);
          close();
        }, session.translatedCaption === caption.value ? session.source : null);
      } catch (error) {
        if (state === session) {
          const interrupted = ['AbortError', 'TimeoutError'].includes(error.name);
          const message = interrupted ? t('图片处理请求中断，请重试。')
            : error.message || t('图片发送失败，请重试。');
          if (busy && state.failed) {
            state.retryUpload = true;
            if (interrupted && state.failed.mode === 'ai') fallback.hidden = false;
            const index = state.items.indexOf(state.failed) + 1;
            const done = state.items.filter(item => isProcessed(item, prompt.value.trim())).length;
            notice(t('第{index}张处理未完成。已处理 {done}/{total} 张，本组尚未发送。', {
              index, done, total: state.items.length
            }) + '\n' + message, true);
          } else notice(message, true);
        }
      }
      finally { setBusy(false); options.lock(false); }
    };
    return Object.freeze({open, isOpen: () => !!state});
  }
  global.SakiImageComposer = Object.freeze({compose, prepareTranslation, create});
})(window);
