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
    const request = () => new Promise((resolve, reject) => pending.push({resolve, reject}));
    const [upload, submit] = Function('document', 'fetch', 'fetchWithAuthGuard', 'SakiI18n', 'alert', 'charId',
      handler(uploadName) + '\n' + handler(saveName) + '\nreturn [' + uploadName + ',' + saveName + ']'
    )(document, request, request, {t: s => s}, () => {}, 'demo');

    for (const outcome of ['network', 'failure', 'success']) {
      const done = upload(input);
      assert.equal(save.disabled, true);
      assert.equal(input.disabled, true);
      assert.equal(save.textContent, '上传中...');
      await upload(input);
      await submit('user');
      assert.equal(pending.length, 1);
      const req = pending.shift();
      if (outcome === 'network') req.reject(new Error('offline'));
      else req.resolve({ok: outcome === 'success', json: async () => ({status: outcome, url: 'new'})});
      await done;
      assert.equal(save.disabled, false);
      assert.equal(input.disabled, false);
      assert.equal(save.textContent, 'Save');
      const expected = outcome === 'success' ? 'new' : 'old';
      assert.equal(nodes[imageId].src, expected);
      if (page === 'memory') assert.equal(document.getElementById('view-avatar').src, expected);
      else assert.equal(nodes['avatar-upload-status'].textContent, '');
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
