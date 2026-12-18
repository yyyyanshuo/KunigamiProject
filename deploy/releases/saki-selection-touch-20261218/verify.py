import hashlib,json,urllib.request,time,re
from pathlib import Path
d=Path(__file__).parent
m=json.loads((d/'manifest.json').read_text())
def get(path,lang='en'):
 req=urllib.request.Request('https://hellosaki.com/'+path+('' if '?' in path else '?check='+str(time.time_ns())),headers={'Accept-Language':lang})
 with urllib.request.urlopen(req,timeout=30) as r:
  assert r.status==200
  return r.read()
for lang,words in [('zh-CN',['手指可以轻微移动','先退出多选']),('ja',['指が少し動いても','複数選択を終了']),('en',['Slight finger movement','Exit selection mode'])]:
 html=get('guide',lang).decode()
 section=html.split('id="chat-records"')[1].split('</section>')[0]
 assert f'lang="{lang}"' in html and 'href="#chat-records"' in html and all(w in section for w in words),lang
 print(lang,'guide OK')
for name in ['static/chat-batch.js']:
 assert hashlib.sha256(get(name+'?v=20261218-touch')).hexdigest()==m[name]['after'],name
 print(name,'public SHA256 OK')
