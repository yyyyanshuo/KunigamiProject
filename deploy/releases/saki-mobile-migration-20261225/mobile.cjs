// Installed Flask endpoints over SSH with isolated data, no public test listener.

const assert = require('node:assert/strict');
const { chromium } = require('../../../agent-test/node_modules/playwright');
const child = require('node:child_process').spawn('wsl',['python3','-B','deploy/releases/saki-mobile-migration-20261225/isolated_bridge.py'],{stdio:['pipe','pipe','inherit'],windowsHide:true});
const lines = require('node:readline').createInterface({input:child.stdout})[Symbol.asyncIterator]();
async function api(body) {
    console.log('check', body?.action || body || 'status');
    child.stdin.write(JSON.stringify(body)+'\n');
    while (true) {
        const {done,value} = await lines.next();
        if (done) throw Error('Isolated session ended');
        if (value.startsWith('RESULT ')) return JSON.parse(value.slice(7));
    }
}
(async () => {
    const browser = await chromium.launch({ executablePath: process.env.KUNIGAMI_BROWSER_EXECUTABLE || undefined });
    try {
        const context = await browser.newContext({viewport:{width:360,height:800}});
        const email = 'synthetic@example.test';
        let scripts = {}; const errors=[];
        await context.route('**/*', async route => {
            const req = route.request();
            if (req.url() === 'https://demo.invalid/') {
                const data = await api('page');
                scripts = data.scripts;
                return route.fulfill({contentType:'text/html',body:data.html});
            }
            const {pathname,search}=new URL(req.url());
            if (scripts[pathname+search]) return route.fulfill({contentType:'text/javascript',body:scripts[pathname+search]});
            if (pathname === '/api/admin/circuit_status') return route.fulfill({json:{users:[]}});
            if (pathname === '/api/admin/stats') return route.fulfill({json:null});
            if (!req.url().endsWith('/api/admin/migration')) return route.abort();
            if (req.method()==='POST') assert.equal(req.headers()['x-requested-with'],'XMLHttpRequest');
            return route.fulfill({json:await api(req.method()==='POST'?req.postDataJSON():null)});
        });
        async function open() {
            const page = await context.newPage();
            page.setDefaultTimeout(18000); page.on('pageerror', e => errors.push(e.message));
            await page.goto('https://demo.invalid/', {timeout:45000});
            page.on('dialog', d => d.type() === 'prompt' ? d.accept(email) : d.accept());
            return page;
        }
        const page = await open();
        await page.fill('#migration-email',email);
        await page.click('#migration-submit');
        await page.getByText(/已保存任务/).waitFor();
        await page.close();
        assert.equal(await api('closed'),'reopened');
        const again = await open();
        const button = again.getByText('备份并替换新站个人资料');
        await button.waitFor();
        assert(await again.evaluate(() => document.body.scrollWidth <= innerWidth));
        await button.click();
        await again.getByText(/已完成 · synthetic/).waitFor();
        assert.deepEqual(errors, []);
        console.log('PASS mobile email, reopen, replacement prompt, status');
    } finally {
        child.stdin.end(); await browser.close();
    }
})().catch(e => { console.error(e); process.exitCode = 1; });
