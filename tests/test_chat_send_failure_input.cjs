const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {webcrypto} = require('node:crypto');

const root = path.resolve(__dirname, '..');
const chatSource = fs.readFileSync(path.join(root, 'templates/chat.html'), 'utf8');
const uiCatalog = JSON.parse(fs.readFileSync(path.join(root, 'static/locales/ui.json'), 'utf8'));

function extractSendSection(source) {
  const startMarker = '    async function sendMessage()';
  const endMarker = '    // ==============================';
  const start = source.indexOf(startMarker);
  const end = source.indexOf(endMarker, start);
  assert(start >= 0 && end > start, 'Expected sendMessage/sendChatContent slice markers in templates/chat.html');
  return source.slice(start, end);
}

const sendSlice = extractSendSection(chatSource);

function createChatHarness({isGroupMode = false, withAutoResize = true} = {}) {
  const renderedMessages = [];
  const generationErrors = [];
  const systemMessages = [];
  const persistCalls = [];
  const chatCalls = [];
  const cachedSources = new Map();
  const pendingSentTranslations = new Map();
  let agentStateChecks = 0;
  let pollCalls = 0;
  let resizeCalls = 0;
  let stickerCalls = 0;
  let stickerCounter = 0;

  const ctx = {
    SakiI18n: {t: text => text},
    input: {value: '', style: {height: '84px'}},
    btn: {disabled: false, textContent: '发送'},
    chatContainer: {scrollTop: 0, scrollHeight: 400},
    isGroupMode,
    currentId: isGroupMode ? 'grp_demo' : 'char_demo',
    charId: 'char_demo',
    currentUserId: 7,
    pendingUserTransSource: null,
    pendingSentTranslations,
    isLoading: false,
    isBrowsingHistory: false,
    agentIsRunning: false,
    agentIsWaiting: false,
    agentPollTimer: null,
    MESSAGE_INPUT_MAX_HEIGHT: 160,
    MESSAGE_INPUT_MIN_HEIGHT: 40,
    crypto: webcrypto,
    window: {location: {assign() {}}},
    console: {log() {}, warn() {}, error() {}},
    clearInterval() {},
    updateAgentUI() {},
    hasWebCommands: text => /\[(?:CLICK_REF|CLICK|TYPE|GOTO):.+?\]|\[BACK\]|\[FINISH\]/i.test(text),
    renderSystemMessage: text => systemMessages.push(text),
    checkAgentState: async () => { agentStateChecks += 1; },
    pollNewMessages: async () => { pollCalls += 1; },
    _chatTransSet: (key, value) => cachedSources.set(key, value),
    _getChatSourceCacheKey: id => `source:${id}`,
    _applyPendingTranslation() {},
    replaceRenderedMessageGroup() {},
    showCbModal() {},
    showAffinityToast() {},
    showMemorySyncWarning() {},
    generationErrorPayload: err => ({message: err.message, ...(err.payload || {})}),
    renderGenerationErrorGroup: (payload, userMessageId, userContent) => {
      const entry = {payload, userMessageId, userContent};
      generationErrors.push(entry);
      return entry;
    },
    renderMessageGroup: msg => {
      renderedMessages.push(msg);
      return msg;
    },
    randomizeStickersInText: async text => {
      stickerCalls += 1;
      if (ctx.onRandomizeSticker) return ctx.onRandomizeSticker(text, stickerCalls);
      if (text.includes('[表情]开心')) {
        stickerCounter += 1;
        return text.replace('[表情]开心', `[表情]official:pack:happy_${stickerCounter}.gif`);
      }
      return text;
    },
    returnToLatestMessages: async () => {
      if (ctx.onReturnToLatest) return ctx.onReturnToLatest();
      ctx.isBrowsingHistory = false;
      return true;
    },
    fetchWithTimeout: async (url, options = {}) => {
      const payload = JSON.parse(options.body || '{}');
      if (url.endsWith('/messages')) {
        persistCalls.push({url, payload});
        if (ctx.onPersistRequest) return ctx.onPersistRequest(url, payload, persistCalls.length);
        return {ok: true, status: 201, json: async () => ({user_id: persistCalls.length})};
      }
      chatCalls.push({url, payload});
      if (ctx.onChatRequest) return ctx.onChatRequest(url, payload, chatCalls.length);
      return {ok: true, status: 200, json: async () => ({replies: [{content: 'ok'}]})};
    },
    fetch: async (url, options = {}) => {
      const payload = JSON.parse(options.body || '{}');
      if (ctx.onAgentFetch) return ctx.onAgentFetch(url, payload);
      return {ok: true, status: 200, json: async () => ({status: 'ok'})};
    },
    onRandomizeSticker: null,
    onReturnToLatest: null,
    onPersistRequest: null,
    onChatRequest: null,
    onAgentFetch: null
  };

  if (withAutoResize) {
    ctx.autoResizeTextarea = (el, maxH, minH) => {
      resizeCalls += 1;
      el.style.height = el.value ? `${Math.min(maxH, Math.max(minH, 84))}px` : `${minH}px`;
    };
  }

  vm.createContext(ctx);
  vm.runInContext(chatSource.slice(chatSource.indexOf('  function decodeMusicLyric('),
    chatSource.indexOf('  function renderMessageGroup(')), ctx);
  vm.runInContext(sendSlice, ctx);

  return {
    ctx,
    renderedMessages,
    generationErrors,
    systemMessages,
    persistCalls,
    chatCalls,
    cachedSources,
    pendingSentTranslations,
    getStats: () => ({agentStateChecks, pollCalls, resizeCalls, stickerCalls})
  };
}

(async () => {
  // 1. Validate all inline scripts in templates/chat.html compile cleanly.
  let compiledScripts = 0;
  for (const match of chatSource.replace(/<!--[\s\S]*?-->/g, '').matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)) {
    const js = match[1].replace(/\{\{[\s\S]*?\}\}/g, '0').replace(/\{%[\s\S]*?%\}/g, '');
    new vm.Script(js, {filename: 'templates/chat.html'});
    compiledScripts += 1;
  }
  assert(compiledScripts > 0);

  // 2. Validate trilingual ui.json entries.
  for (const key of ['[消息发送失败，请稍后重试]', '[消息发送失败，内容已保留在输入框，请稍后重试]']) {
    assert(uiCatalog[key], `Missing ui.json key: ${key}`);
    for (const lang of ['zh-CN', 'en', 'ja']) {
      assert(typeof uiCatalog[key][lang] === 'string' && uiCatalog[key][lang].trim().length > 0, `${key}.${lang}`);
    }
  }

  // 3. Test both private and group modes across persist failure & retry scenarios.
  for (const isGroupMode of [false, true]) {
    for (const success of [false, true]) {
      const h = createChatHarness({isGroupMode});
      const draft = '听听！/Artist《Song》https://c6.y.qq.com/base/fcgi-bin/u?__=abc @QQ音乐';
      h.ctx.input.value = draft;
      let complete, entered;
      const fetching = new Promise(resolve => { entered = resolve; });
      h.ctx.onPersistRequest = () => new Promise(resolve => {
        complete = resolve;
        entered();
      });
      const sending = h.ctx.sendMessage();
      await fetching;
      assert.equal(h.ctx.input.value, draft);
      assert.equal(h.ctx.btn.textContent, '正在获取歌词…');
      assert.equal(h.renderedMessages.length, 0);
      assert.equal(h.chatCalls.length, 0);
      complete(success
        ? {ok: true, status: 201, json: async () => ({user_id: 42})}
        : {ok: false, status: 422, json: async () => ({error: 'music_lyrics_unavailable'})});
      await sending;
      assert.equal(h.ctx.input.value, success ? '' : draft);
      assert.equal(h.chatCalls.length, success ? 1 : 0);
      if (!success) assert.deepEqual(h.systemMessages, ['未取到歌词，消息尚未发送，请重试。']);
    }
    // 3a. Various persist failures preserve exact draft, height, translation source, and unlock button.
    const failureModes = [
      {
        name: 'HTTP 500',
        setup(h) { h.ctx.onPersistRequest = async () => ({ok: false, status: 500, json: async () => ({error: 'db_error'})}); }
      },
      {
        name: 'network error',
        setup(h) { h.ctx.onPersistRequest = async () => { throw new Error('network down'); }; }
      },
      {
        name: 'invalid JSON',
        setup(h) { h.ctx.onPersistRequest = async () => ({ok: true, status: 200, json: async () => { throw new SyntaxError('Unexpected token <'); }}); }
      },
      {
        name: 'missing user_id',
        setup(h) { h.ctx.onPersistRequest = async () => ({ok: true, status: 200, json: async () => ({})}); }
      },
      {
        name: 'returnToLatestMessages false',
        setup(h) {
          h.ctx.isBrowsingHistory = true;
          h.ctx.onReturnToLatest = async () => false;
        }
      }
    ];

    for (const mode of failureModes) {
      const h = createChatHarness({isGroupMode});
      const draft = '  第一行\n[表情]开心  ';
      h.ctx.input.value = draft;
      h.ctx.input.style.height = '112px';
      h.ctx.pendingUserTransSource = '原文内容';
      mode.setup(h);

      await h.ctx.sendMessage();

      assert.equal(h.ctx.input.value, draft, `${mode.name} (group=${isGroupMode}): input.value preserved`);
      assert.equal(h.ctx.input.style.height, '112px', `${mode.name} (group=${isGroupMode}): height preserved`);
      assert.equal(h.ctx.pendingUserTransSource, '原文内容', `${mode.name} (group=${isGroupMode}): translation source preserved`);
      assert.equal(h.ctx.btn.disabled, false, `${mode.name}: button unlocked`);
      assert.equal(h.ctx.btn.textContent, '发送', `${mode.name}: button label restored`);
      assert.equal(h.renderedMessages.at(-1).content, '[消息发送失败，内容已保留在输入框，请稍后重试]', `${mode.name}: notice`);
      assert.equal(h.chatCalls.length, 0, `${mode.name}: phase 2 not called`);
    }

    // 3b. Retry after persist failure succeeds, clears input/source, and reuses request_id + randomized sticker in single chat.
    {
      const h = createChatHarness({isGroupMode});
      const draft = '  你好\n[表情]开心  ';
      h.ctx.input.value = draft;
      h.ctx.input.style.height = '96px';
      h.ctx.pendingUserTransSource = '你好原文';
      let shouldFail = true;
      h.ctx.onPersistRequest = async (_url, _payload, callNo) => {
        if (shouldFail) return {ok: false, status: 500, json: async () => ({error: 'temp'})};
        return {ok: true, status: 201, json: async () => ({user_id: 100 + callNo})};
      };

      await h.ctx.sendMessage();
      assert.equal(h.ctx.input.value, draft);
      assert.equal(h.ctx.pendingUserTransSource, '你好原文');
      assert.equal(h.getStats().stickerCalls, 1);

      shouldFail = false;
      await h.ctx.sendMessage();

      assert.equal(h.ctx.input.value, '');
      assert.equal(h.ctx.input.style.height, '40px');
      assert.equal(h.ctx.pendingUserTransSource, null);
      assert.equal(h.ctx.btn.disabled, false);
      assert.equal(h.ctx.btn.textContent, '发送');
      assert.equal(h.persistCalls.length, 2);
      const lastPersistedId = '102';
      assert.equal(h.pendingSentTranslations.get(lastPersistedId), '你好原文');
      assert.equal(h.cachedSources.get(`source:${lastPersistedId}`), '你好原文');
      if (!isGroupMode) {
        assert.equal(h.getStats().stickerCalls, 1, 'Single-chat retry reuses previous randomized sticker message');
        assert.equal(h.persistCalls[0].payload.request_id, h.persistCalls[1].payload.request_id, 'Single-chat retry reuses request_id');
        assert.equal(h.persistCalls[0].payload.message, h.persistCalls[1].payload.message, 'Single-chat retry sends identical message');
      } else {
        assert.equal(h.getStats().stickerCalls, 2);
      }

      // Sending the exact same text again after a successful send must generate a fresh request_id and re-run stickers.
      h.ctx.input.value = draft;
      await h.ctx.sendMessage();
      assert.equal(h.ctx.input.value, '');
      if (!isGroupMode) {
        assert.equal(h.getStats().stickerCalls, 2);
        assert.notEqual(h.persistCalls[1].payload.request_id, h.persistCalls[2].payload.request_id);
      }

      // Network errors throwing twice in single chat (initial + internal retry) preserve input and reuse request_id on manual retry.
      if (!isGroupMode) {
        const netH = createChatHarness({isGroupMode: false});
        netH.ctx.input.value = '断网测试';
        let netFail = true;
        netH.ctx.onPersistRequest = async (_url, _payload, callNo) => {
          if (netFail) throw new Error('network reset');
          return {ok: true, status: 201, json: async () => ({user_id: callNo})};
        };
        await netH.ctx.sendMessage();
        assert.equal(netH.persistCalls.length, 2);
        assert.equal(netH.persistCalls[0].payload.request_id, netH.persistCalls[1].payload.request_id);
        assert.equal(netH.ctx.input.value, '断网测试');

        netFail = false;
        await netH.ctx.sendMessage();
        assert.equal(netH.persistCalls.length, 3);
        assert.equal(netH.persistCalls[0].payload.request_id, netH.persistCalls[2].payload.request_id);
        assert.equal(netH.ctx.input.value, '');
      }
    }

    // 3c. Editing input after persist failure uses fresh request_id and re-runs randomizeStickersInText.
    {
      const h = createChatHarness({isGroupMode});
      h.ctx.input.value = '失败草稿 [表情]开心';
      let fail = true;
      h.ctx.onPersistRequest = async (_url, _payload, callNo) => (
        fail ? {ok: false, status: 503, json: async () => ({error: 'busy'})}
             : {ok: true, status: 201, json: async () => ({user_id: callNo})}
      );
      await h.ctx.sendMessage();
      assert.equal(h.getStats().stickerCalls, 1);

      fail = false;
      h.ctx.input.value = '修改后的草稿 [表情]开心';
      await h.ctx.sendMessage();
      assert.equal(h.getStats().stickerCalls, 2);
      assert.equal(h.ctx.input.value, '');
      if (!isGroupMode) {
        assert.notEqual(h.persistCalls[0].payload.request_id, h.persistCalls[1].payload.request_id);
      }
    }

    // 3d. Sticker randomization failure keeps input & translation source and unlocks button.
    {
      const h = createChatHarness({isGroupMode});
      h.ctx.input.value = '带表情的消息 [表情]开心';
      h.ctx.pendingUserTransSource = '表情原文';
      h.ctx.onRandomizeSticker = async () => { throw new Error('sticker lookup boom'); };

      await h.ctx.sendMessage();
      assert.equal(h.ctx.input.value, '带表情的消息 [表情]开心');
      assert.equal(h.ctx.pendingUserTransSource, '表情原文');
      assert.equal(h.ctx.btn.disabled, false);
      assert.equal(h.ctx.btn.textContent, '发送');
      assert.equal(h.persistCalls.length, 0);
      assert.equal(h.renderedMessages.at(-1).content, '[消息发送失败，内容已保留在输入框，请稍后重试]');
    }

    // 3e. Editing input while POST /messages is in flight:
    //     - Persist success must NOT clear the user's newer draft.
    {
      const h = createChatHarness({isGroupMode});
      h.ctx.input.value = '第一条消息';
      let releasePersist;
      h.ctx.onPersistRequest = async () => new Promise(resolve => {
        releasePersist = () => resolve({ok: true, status: 201, json: async () => ({user_id: 55})});
      });

      const pending = h.ctx.sendMessage();
      await new Promise(r => setTimeout(r, 10));
      h.ctx.input.value = '正在输入的新草稿';
      releasePersist();
      await pending;

      assert.equal(h.ctx.input.value, '正在输入的新草稿');
    }

    //     - Persist failure while input changed must NOT overwrite newer draft and uses shorter error notice.
    {
      const h = createChatHarness({isGroupMode});
      h.ctx.input.value = '第一条消息';
      let releasePersist;
      h.ctx.onPersistRequest = async () => new Promise(resolve => {
        releasePersist = () => resolve({ok: false, status: 500, json: async () => ({error: 'boom'})});
      });

      const pending = h.ctx.sendMessage();
      await new Promise(r => setTimeout(r, 10));
      h.ctx.input.value = '正在输入的新草稿';
      releasePersist();
      await pending;

      assert.equal(h.ctx.input.value, '正在输入的新草稿');
      assert.equal(h.renderedMessages.at(-1).content, '[消息发送失败，请稍后重试]');
    }

    // 3f. Phase 2 failure (persist ok, reply generation failed): input stays cleared and generation error is rendered.
    {
      const h = createChatHarness({isGroupMode});
      h.ctx.input.value = '已保存但AI失败';
      h.ctx.pendingUserTransSource = '已保存原文';
      h.ctx.onChatRequest = async () => ({ok: false, status: 504, json: async () => ({error: 'ai_timeout', message: '回复超时'})});

      await h.ctx.sendMessage();
      assert.equal(h.ctx.input.value, '');
      assert.equal(h.ctx.pendingUserTransSource, null);
      assert.equal(h.generationErrors.length, 1);
      assert.equal(h.generationErrors[0].userMessageId, '1');
      assert.equal(h.generationErrors[0].userContent, '已保存但AI失败');
      assert.equal(h.renderedMessages.length, 0);
    }

    // 3g. 3-argument sendChatContent (image/transfer composers): still rethrows on persist failure and only calls onPersist on success.
    {
      const h = createChatHarness({isGroupMode});
      let persistedCalled = 0;
      h.ctx.onPersistRequest = async () => ({ok: false, status: 500, json: async () => ({error: 'save_err'})});
      await assert.rejects(
        () => h.ctx.sendChatContent('图片配文 / [IMAGE](a.jpg)(desc)', '原文', () => { persistedCalled += 1; }),
        /save_err/
      );
      assert.equal(persistedCalled, 0);
      assert.equal(h.renderedMessages.length, 0);

      h.ctx.onPersistRequest = async () => ({ok: true, status: 201, json: async () => ({user_id: 9})});
      await h.ctx.sendChatContent('图片配文 / [IMAGE](a.jpg)(desc)', '原文', id => { persistedCalled += Number(id); });
      assert.equal(persistedCalled, 9);
      assert.equal(h.pendingSentTranslations.get('9'), '原文');
    }
  }

  // 4. Private chat 4xx (400 / 409) persist failures preserve input and do NOT reuse request_id.
  for (const statusCode of [400, 409]) {
    const h = createChatHarness({isGroupMode: false});
    h.ctx.input.value = `冲突或无效消息_${statusCode}`;
    let fail = true;
    h.ctx.onPersistRequest = async () => (
      fail ? {ok: false, status: statusCode, json: async () => ({error: 'client_error'})}
           : {ok: true, status: 201, json: async () => ({user_id: 2})}
    );
    await h.ctx.sendMessage();
    assert.equal(h.ctx.input.value, `冲突或无效消息_${statusCode}`);
    assert.equal(h.renderedMessages.at(-1).content, '[消息发送失败，内容已保留在输入框，请稍后重试]');

    fail = false;
    await h.ctx.sendMessage();
    assert.equal(h.persistCalls.length, 2);
    assert.notEqual(h.persistCalls[0].payload.request_id, h.persistCalls[1].payload.request_id, `HTTP ${statusCode} must not reuse request_id`);
    assert.equal(h.ctx.input.value, '');
  }

  // 5. Agent [STOP] branch: preserves input on failure, clears input on success.
  {
    const h = createChatHarness();
    h.ctx.agentIsRunning = true;
    h.ctx.agentIsWaiting = true;
    h.ctx.input.value = '请 [STOP] 任务';
    h.ctx.onAgentFetch = async () => ({ok: false, status: 500});
    await h.ctx.sendMessage();
    assert.equal(h.ctx.input.value, '请 [STOP] 任务');
    assert.equal(h.ctx.btn.disabled, false);
    assert.equal(h.ctx.btn.textContent, '发送');
    assert.equal(h.renderedMessages.at(-1).content, '[消息发送失败，内容已保留在输入框，请稍后重试]');

    h.ctx.onAgentFetch = async () => { throw new Error('offline'); };
    await h.ctx.sendMessage();
    assert.equal(h.ctx.input.value, '请 [STOP] 任务');
    assert.equal(h.ctx.btn.disabled, false);

    h.ctx.onAgentFetch = async () => ({ok: true, status: 200});
    await h.ctx.sendMessage();
    assert.equal(h.ctx.input.value, '');
    assert.equal(h.ctx.btn.disabled, false);
    assert.equal(h.systemMessages.at(-1), '已发送停止请求。');
  }

  // 6. Agent agentIsWaiting branch: preserves input on /api/agent/reply failure, clears on success even if web_action throws.
  {
    const h = createChatHarness();
    h.ctx.agentIsWaiting = true;
    h.ctx.input.value = '  继续往下看\n第二行  ';
    h.ctx.input.style.height = '104px';
    h.ctx.onAgentFetch = async url => {
      assert.equal(url, '/api/agent/reply');
      return {ok: false, status: 409};
    };
    await h.ctx.sendMessage();
    assert.equal(h.ctx.input.value, '  继续往下看\n第二行  ');
    assert.equal(h.ctx.input.style.height, '104px');
    assert.equal(h.ctx.btn.disabled, false);
    assert.equal(h.ctx.btn.textContent, '发送');
    assert.equal(h.getStats().agentStateChecks, 1);

    h.ctx.input.value = '点这里 [CLICK:btn]';
    h.ctx.onAgentFetch = async url => {
      if (url === '/api/agent/reply') return {ok: true, status: 200};
      throw new Error('web_action failed');
    };
    await h.ctx.sendMessage();
    assert.equal(h.ctx.input.value, '', 'User reply already saved by /api/agent/reply; must not restore draft');
    assert.equal(h.ctx.btn.disabled, false);
    assert.equal(h.getStats().agentStateChecks, 2);
  }

  // 7. Harness without autoResizeTextarea (matching test_chat_poll_rendering.cjs) works cleanly.
  {
    const h = createChatHarness({isGroupMode: false, withAutoResize: false});
    h.ctx.input.value = '最小测试环境消息';
    await h.ctx.sendMessage();
    assert.equal(h.ctx.input.value, '');
    assert.equal(h.ctx.input.style.height, 'auto');
  }

  console.log('PASS: send failure preserves input/height/translation source across single/group, retries safely with request_id, protects in-flight edits, keeps Phase 2 cleared, handles agent STOP/reply and 3-arg composers');
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
