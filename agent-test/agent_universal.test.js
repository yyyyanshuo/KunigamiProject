const test = require('node:test');
const assert = require('node:assert/strict');

const {
    captureSnapshot,
    chatViaCharApi,
    executeCommands,
    hasWebCommands,
    normalizeClickableText
} = require('./agent_universal');

function makeElement({
    text = '',
    value = '',
    enabled = true,
    visible = true,
    attributes = {},
    tagName = 'BUTTON'
} = {}) {
    return {
        innerText: text,
        value,
        visible,
        disabled: !enabled,
        tagName,
        clicked: 0,
        attributes: { ...attributes },
        getAttribute(name) {
            return Object.prototype.hasOwnProperty.call(this.attributes, name)
                ? this.attributes[name]
                : null;
        },
        setAttribute(name, attributeValue) {
            this.attributes[name] = String(attributeValue);
        }
    };
}

class FakeLocator {
    constructor(elements) {
        this.elements = elements;
    }

    first() {
        return new FakeLocator(this.elements.slice(0, 1));
    }

    nth(index) {
        return new FakeLocator(this.elements.slice(index, index + 1));
    }

    async count() {
        return this.elements.length;
    }

    async isVisible() {
        return Boolean(this.elements[0]?.visible);
    }

    async isEnabled() {
        return Boolean(this.elements[0] && !this.elements[0].disabled);
    }

    async innerText() {
        return this.elements[0]?.innerText || '';
    }

    async getAttribute(name) {
        return this.elements[0]?.getAttribute(name) ?? null;
    }

    async click() {
        const element = this.elements[0];
        if (!element) throw new Error('missing element');
        if (element.disabled) throw new Error('disabled element');
        element.clicked += 1;
    }
}

class FakePage {
    constructor(elements) {
        this.elements = elements;
    }

    locator(selector) {
        const refMatch = selector.match(
            /^\[data-kunigami-agent-ref="(.+)"\]$/
        );
        if (refMatch) {
            return new FakeLocator(
                this.elements.filter(element =>
                    element.getAttribute('data-kunigami-agent-ref') === refMatch[1]
                )
            );
        }
        return new FakeLocator(this.elements);
    }
}

test('normalizes layout whitespace between emoji and text', () => {
    assert.equal(
        normalizeClickableText('🇨🇳\n中国'),
        normalizeClickableText('🇨🇳 中国')
    );
});

test('executes only the first web command and matches split button text', async () => {
    const china = makeElement({ text: '🇨🇳\n中国' });
    const start = makeElement({ text: '开始答题', enabled: false });
    const page = new FakePage([china, start]);

    const result = await executeCommands(
        page,
        '[CLICK:🇨🇳 中国]\n[CLICK:开始答题]'
    );

    assert.deepEqual(result, {
        command: '[CLICK:🇨🇳 中国]',
        success: true,
        message: '操作执行成功'
    });
    assert.equal(china.clicked, 1);
    assert.equal(start.clicked, 0);
});

test('clicks a snapshot element by reference', async () => {
    const china = makeElement({
        text: '🇨🇳\n中国',
        attributes: { 'data-kunigami-agent-ref': 'btn-3' }
    });
    const page = new FakePage([china]);

    const result = await executeCommands(page, '[CLICK_REF:btn-3]');

    assert.equal(result.success, true);
    assert.equal(china.clicked, 1);
    assert.equal(hasWebCommands('[CLICK_REF:btn-3]'), true);
});

test('returns a failure result for a disabled referenced element', async () => {
    const start = makeElement({
        text: '开始答题',
        enabled: false,
        attributes: { 'data-kunigami-agent-ref': 'btn-16' }
    });
    const page = new FakePage([start]);

    const result = await executeCommands(page, '[CLICK_REF:btn-16]');

    assert.equal(result.success, false);
    assert.match(result.message, /不可点击|禁用/);
    assert.equal(start.clicked, 0);
});

test('snapshot exposes stable references and enabled state', async () => {
    const china = makeElement({ text: '🇨🇳\n中国' });
    const start = makeElement({ text: '开始答题', enabled: false });
    const originalDocument = global.document;
    const originalWindow = global.window;

    const page = {
        async waitForLoadState() {},
        async evaluate(callback, arg) {
            global.document = {
                body: { innerText: '中国\n开始答题' },
                querySelectorAll(selector) {
                    if (selector.startsWith('input, textarea')) return [];
                    return [china, start];
                }
            };
            global.window = {
                location: { href: 'https://example.test/config' }
            };

            try {
                return callback(arg);
            } finally {
                global.document = originalDocument;
                global.window = originalWindow;
            }
        }
    };

    const snapshot = await captureSnapshot(page);

    assert.match(snapshot.buttons, /btn-0 🇨🇳 中国/);
    assert.doesNotMatch(snapshot.buttons, /CLICK_REF/);
    assert.match(snapshot.buttons, /btn-1 开始答题 enabled=false/);
    assert.equal(
        china.getAttribute('data-kunigami-agent-ref'),
        'btn-0'
    );
});

test('includes the previous browser action result in the next AI prompt', async () => {
    const originalFetch = global.fetch;
    let sentMessage = '';

    global.fetch = async (_url, options) => {
        sentMessage = JSON.parse(options.body).message;
        return {
            ok: true,
            async json() {
                return { full_reply: '[WAIT]' };
            }
        };
    };

    try {
        await chatViaCharApi(
            {
                url: 'https://example.test',
                text: '测试页面',
                inputs: '',
                buttons: ''
            },
            'sushi',
            2,
            'session=test',
            {
                command: '[CLICK_REF:btn-3]',
                success: false,
                message: '元素编号已失效'
            }
        );
    } finally {
        global.fetch = originalFetch;
    }

    assert.match(sentMessage, /【上一轮浏览器操作结果】/);
    assert.match(sentMessage, /指令: \[CLICK_REF:btn-3\]/);
    assert.match(sentMessage, /状态: 失败/);
    assert.match(sentMessage, /每轮只能输出一个操作指令/);
});

const { messages, buildPrompt } = require('./agent_prompts');
const { validateTarget } = require('./agent_universal');
for (const lang of ['ja', 'en', 'zh-CN']) {
    test(`runtime prompt, snapshot and action feedback use ${lang}`, async () => {
        const t = messages(lang);
        const snapshot = {url: 'https://example.org', text: 'Website in a different language', inputs: 'email', buttons: 'go'};
        const prompt = buildPrompt(snapshot, {command: '[BACK]', success: false, message: t.actionFailed}, lang, 'French');
        for (const key of ['page','inputs','buttons','previous','failure','language']) assert.ok(prompt.includes(t[key]));
        for (const tag of ['CLICK_REF', 'CLICK', 'TYPE', 'GOTO', 'BACK', 'FINISH', 'ASK', 'WAIT']) assert.ok(prompt.includes('['+tag));
        assert.ok(prompt.includes('"French"'));
        if (lang === 'en') assert.doesNotMatch(prompt, /[\u4e00-\u9fff\u3040-\u30ff]/);
        const button = makeElement({enabled: false, attributes: {'data-kunigami-agent-ref': 'btn-0'}});
        const result = await executeCommands(new FakePage([button]), '[CLICK_REF:btn-0]', lang);
        assert.equal(result.message, t.disabled);
        const fallback = await captureSnapshot({async waitForLoadState(){}, async evaluate(){throw new Error('unavailable')}, url(){return snapshot.url}}, lang);
        assert.equal(fallback.text, t.unavailable);
    });
}

test('refuses file and script navigation without calling browser', async () => {
    for (const url of ['file:///etc/passwd', 'javascript:alert(1)', 'https://user:pass@example.org', 'https://example.org:8010']) {
        assert.throws(() => validateTarget(url));
        let navigated = false;
        const result = await executeCommands({async goto(){navigated=true;}}, `[GOTO:${url}]`, 'en');
        assert.equal(result.success, false);
        assert.equal(navigated, false);
    }
});

test('does not click an empty label when a text target is requested', async () => {
    const empty = makeElement();
    const page = new FakePage([empty]);
    assert.equal((await executeCommands(page, '[CLICK:Confirm]', 'en')).success, false);
    assert.equal(empty.clicked, 0);
});

test('failed internal HTTP requests stop instead of being interpreted as model output', async () => {
    const original = global.fetch;
    global.fetch = async () => ({ok: false, status: 401, async json(){throw new Error('must not decode');}});
    try { await assert.rejects(chatViaCharApi({url:'https://example.org',text:'page'},'hero',1,'session=synthetic'), /Chat request failed/); }
    finally {global.fetch=original;}
});


test('bounded action history drops input values and stale page details', () => {
    const {rememberAction, hasWebCommands} = require('./agent_universal');
    const session = {history:[],mode:'demand'};
    for (let i=0;i<20;i++) rememberAction(session,{command:'[CLICK_REF:btn-1]',success:true},{labels:{'btn-1':'item'+i}});
    const result = rememberAction(session,{command:'[TYPE:field|private]',success:true},{});
    assert.equal(session.history.length,6);
    const prompt = buildPrompt({url:'https://example.org',text:'current'},result,'en','en',session);
    assert.match(prompt,/item19/);
    assert.doesNotMatch(prompt,/private|item12|btn-1/);
    assert.equal(prompt.match(/\[WEB_SNAPSHOT\]/g).length,1);
    assert.ok(hasWebCommands('[SCREENSHOT]'));
    assert.match(prompt,/\[SCREENSHOT\]/);
});

test('screenshot failures, unsafe pages, navigation and oversized frames fail closed', async () => {
    const {captureVisualSnapshot} = require('./agent_universal');
    let count=0;
    const page={url:()=> 'https://example.org/', locator:()=>({evaluateAll:()=>page.evaluate()}), evaluate:async()=>null,
        screenshot:async()=>{ count++; return Buffer.alloc(512001); }};
    assert.equal(await captureVisualSnapshot(page,{}),undefined);
    assert.equal(count,0);
    page.evaluate=async()=>({count:0,masked:[]});
    assert.equal(await captureVisualSnapshot(page,{}),undefined);
    assert.equal(count,2);
    page.screenshot=async()=>{throw Error('timeout')};
    assert.equal(await captureVisualSnapshot(page,{}),undefined);
    page.screenshot=async()=>{page.url=()=> 'https://example.org/login';return Buffer.from('unsafe')};
    assert.equal(await captureVisualSnapshot(page,{}),undefined);
});
