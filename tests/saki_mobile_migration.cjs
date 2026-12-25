// Offline interaction check of the actual template with a synthetic queue.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const { chromium } = require('../agent-test/node_modules/playwright');
const html = fs.readFileSync('templates/admin/dashboard.html','utf8').split('<div id="loading"')[0]
    .replace(/<script src=.*?<\/script>/g,'').replace(/{%.*?%}/g,'');
(async () => {
    const browser = await chromium.launch({ executablePath: process.env.KUNIGAMI_BROWSER_EXECUTABLE || undefined });
    try {
        const context = await browser.newContext({viewport:{width:360,height:800}});
        const email = 'synthetic@example.test';
        let jobs = [];
        await context.route('**/*', async route => {
            const req = route.request();
            if (req.url() === 'https://demo.invalid/') return route.fulfill({contentType:'text/html',body:html});
            if (!req.url().endsWith('/api/admin/migration')) return route.abort();
            if (req.method() === 'POST') {
                const body = req.postDataJSON();
                assert.equal(body.email,email);
                if (body.action === 'start') jobs = [{id:7,email,revision:1,updated:100,state:'queued',message:'等待'}];
                else {
                    assert.equal(body.action,'replace');
                    assert.equal(body.revision,2);
                    jobs[0].state = 'done';
                }
            }
            return route.fulfill({json:{jobs}});
        });
        async function open() {
            const page = await context.newPage();
            page.setDefaultTimeout(5000);
            await page.goto('https://demo.invalid/');
            page.on('dialog', d => d.type() === 'prompt' ? d.accept(email) : d.accept());
            return page;
        }
        const page = await open();
        await page.fill('#migration-email',email);
        await page.click('#migration-submit');
        await page.getByText(/已保存任务/).waitFor();
        await page.close();
        Object.assign(jobs[0], {state:'conflict',revision:2,message:'新站有个人资料'});
        const again = await open();
        const button = again.getByText('备份并替换新站个人资料');
        await button.waitFor();
        assert(await again.evaluate(() => document.body.scrollWidth <= innerWidth));
        await button.click();
        await again.getByText(/已完成 · synthetic/).waitFor();
        console.log('PASS mobile email, reopen, replacement prompt, status');
    } finally {
        await browser.close();
    }
})().catch(e => { console.error(e); process.exitCode = 1; });
