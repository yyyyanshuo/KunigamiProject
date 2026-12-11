from pathlib import Path
import subprocess
import urllib.request

test = Path(__file__).with_name('speech-test.cjs')
subprocess.run(['node', str(test.resolve())], check=True, timeout=20)
source = Path('templates/call.html').read_text()
assert 'call-speech.js?v=20261211-sound-only-turns' in source and 'text:turn.text' in source
with urllib.request.urlopen('https://hellosaki.com/static/call-speech.js?v=20261211-sound-only-turns', timeout=15) as response:
    assert '!hasAudioEvent(result.text)' in response.read().decode()
for lang, marker in [('zh-CN','点「发送」'), ('en','tap Send'), ('ja','録音時間の上限')]:
    req = urllib.request.Request('https://hellosaki.com/guide?release=call-sound-only-20261211-'+lang,headers={'Accept-Language':lang})
    with urllib.request.urlopen(req,timeout=15) as response:
        html = response.read().decode()
    assert f'lang="{lang}"' in html[:200] and marker in html.split('id="calls"',1)[1].split('</section>',1)[0]
    print('PASS public guide', lang)

