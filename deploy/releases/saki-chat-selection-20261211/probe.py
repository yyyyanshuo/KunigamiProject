from pathlib import Path
import subprocess
import urllib.request
from html.parser import HTMLParser

root = Path('/var/www/sakiglobal')
chat = (root / 'templates/chat.html').read_text()
for marker in ('#toggleSelectBtn[aria-pressed="true"]::before', 'aria-pressed="false" onclick="toggleSelectionMode()"', "setAttribute('aria-pressed', String(isSelectionMode))"):
    assert marker in chat, marker

toggle = chat.split('    // 1. 切换模式', 1)[1].split('    // --- 监听点击', 1)[0]
subprocess.run(['node', '-e', """
const assert = require('node:assert/strict');
let isSelectionMode = false, lastCheckedIndex = null, pressed = 'false';
const selectionBar = {style:{}}, exportResultModal = {style:{}};
const document = {
    body:{classList:{toggle:(name,on)=>assert.equal(on,isSelectionMode)}},
    getElementById:(id)=>{assert.equal(id,'toggleSelectBtn');return {
        setAttribute:(name,value)=>{assert.equal(name,'aria-pressed');pressed=value}
    }},
    querySelectorAll:()=>[]
};
function updateSelectCount() {}
""" + toggle + """
toggleSelectionMode();
assert.equal(pressed,'true');
assert.equal(selectionBar.style.display,'flex');
toggleSelectionMode();
assert.equal(pressed,'false');
assert.equal(selectionBar.style.display,'none');
"""], check=True)

class Guide(HTMLParser):
    language = ''
    def handle_starttag(self, tag, attrs):
        if tag == 'html':
            self.language = dict(attrs).get('lang')

for lang, phrase in [('zh-CN', '按钮保持高亮'), ('ja', 'ボタンが点灯'), ('en', 'button stays highlighted')]:
    req = urllib.request.Request('https://hellosaki.com/guide?check=selection-20261211-'+lang, headers={'Accept-Language': lang})
    with urllib.request.urlopen(req, timeout=15) as response:
        html = response.read().decode()
    guide = Guide()
    guide.feed(html)
    assert guide.language == lang and phrase in html.split('id="chat-records"', 1)[1].split('</section>', 1)[0], lang
print('PASS installed chat template and three public guides')
