const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

for (const [page, uploadName, saveName, imageId, inputId] of [
  ['profile', 'uploadUserAvatar', 'saveConfig', 'user-avatar-img', 'user-avatar-input'],
  ['memory', 'uploadAvatar', 'saveCharProfile', 'edit-avatar-preview', 'avatar-upload-input'],
]) {
  test(page + ' serializes avatar uploads and profile saves', async () => {
    const html = fs.readFileSync(path.join(__dirname, '../templates', page + '.html'), 'utf8');
    function handler(name) {
      const start = html.indexOf('async function ' + name + '(');
      const indent = html.slice(html.lastIndexOf('\n', start) + 1, start);
      return html.slice(start, html.indexOf('\n' + indent + '}', start)) + '\n}';
    }
    const save = {textContent: 'Save'};
    const nodes = {};
    const document = {
      querySelector: () => save,
      getElementById: id => nodes[id] ??= {value: '', style: {}, src: 'old'},
    };
    const input = document.getElementById(inputId);
    input.files = [new Blob(['image'])];
    const pending = [];
    const request = (url, opts) => new Promise((resolve, reject) => pending.push({resolve, reject, opts}));
    const [upload, submit] = Function('document', 'fetch', 'fetchWithAuthGuard', 'SakiI18n', 'alert', 'charId',
      fs.readFileSync(path.join(__dirname, '../static/avatar-upload.js'), 'utf8') + '\n' + handler(uploadName) + '\n' + handler(saveName) + '\nreturn [' + uploadName + ',' + saveName + ']'
    )(document, request, request, {t: s => s}, () => {}, 'demo');

    for (const outcome of ['network', 'failure', 'success']) {
      const done = upload(input);
      assert.equal(save.disabled, true);
      assert.equal(input.disabled, true);
      assert.equal(save.textContent, '上传中...');
      await upload(input);
      await submit('user');
      await new Promise(resolve => setImmediate(resolve));
      assert.equal(pending.length, 1);
      const req = pending.shift();
      assert(req.opts.body instanceof FormData);
      assert.equal(await req.opts.body.get('file').text(), 'image');
      if (outcome === 'network') req.reject(new Error('offline'));
      else req.resolve({status: outcome === 'success' ? 200 : 400, ok: outcome === 'success', json: async () => ({status: outcome, url: 'new'})});
      await done;
      assert.equal(save.disabled, false);
      assert.equal(input.disabled, false);
      assert.equal(save.textContent, 'Save');
      const expected = outcome === 'success' ? 'new' : 'old';
      assert.equal(nodes[imageId].src, expected);
      if (page === 'memory') assert.equal(document.getElementById('view-avatar').src, expected);
      else assert.equal(nodes['avatar-upload-status'].textContent, '');
    }
    for (const retryOK of [false, true]) {
      const done = upload(input);
      const missing = {status: 400, ok: false, json: async () => ({code: 'avatar_missing'})};
      pending.shift().resolve(missing);
      await new Promise(resolve => setImmediate(resolve));
      assert.equal(save.disabled, true);
      await submit('user');
      await upload(input);
      assert.equal(pending.length, 1);
      const retry = pending.shift();
      assert.equal(retry.opts.headers['Content-Type'], 'application/octet-stream');
      assert.equal(Buffer.from(retry.opts.body).toString(), 'image');
      retry.resolve(retryOK ? {ok: true, json: async () => ({status: 'success', url: 'retry'})} : missing);
      await done;
      assert.equal(pending.length, 0);
      assert.equal(nodes[imageId].src, retryOK ? 'retry' : 'new');
      assert.equal(save.disabled, false);
    }
    const saving = submit('user');
    assert.equal(input.disabled, true);
    await upload(input);
    assert.equal(pending.length, 1);
    pending.shift().resolve({json: async () => ({status: 'error'})});
    await saving;
    assert.equal(input.disabled, false);
  });
}
