// Retry only a missing file. A lost response might already represent a saved avatar.
async function sendAvatar(url, file) {
    async function post(body, headers) {
        const res = await fetchWithAuthGuard(url, {method: 'POST', body, headers});
        return {res, result: await res.json()};
    }

    const form = new FormData();
    form.append('file', file, 'avatar');
    const first = await post(form);
    if (first.res.status !== 400 || first.result.code !== 'avatar_missing') return first;

    const bytes = await file.arrayBuffer().catch(() => null);
    if (!bytes || !bytes.byteLength || bytes.byteLength !== file.size) {
        return {res: first.res, result: {error: SakiI18n.t('无法读取头像，请换用 PNG 或 JPEG 图片。')}};
    }
    return post(bytes, {'Content-Type': 'application/octet-stream'});
}
