from pathlib import Path
import subprocess
import urllib.request

test = Path(__file__).with_name('speech-test.cjs')
subprocess.run(['node', str(test.resolve())], check=True, timeout=20)
source = Path('templates/call.html').read_text()
assert 'call-speech.js?v=20261211-audio-events' in source and 'text:turn.text' in source
with urllib.request.urlopen('https://hellosaki.com/static/call-speech.js?v=20261211-audio-events', timeout=15) as response:
    assert 'text: result.text.trim()' in response.read().decode()
for lang, marker in [('zh-CN','只有环境声时'), ('en','Background sound alone'), ('ja','環境音だけ')]:
    req = urllib.request.Request('https://hellosaki.com/guide?release=call-audio-events-20261211-'+lang,headers={'Accept-Language':lang})
    with urllib.request.urlopen(req,timeout=15) as response:
        html = response.read().decode()
    assert f'lang="{lang}"' in html[:200] and marker in html.split('id="calls"',1)[1].split('</section>',1)[0]
    print('PASS public guide', lang)
