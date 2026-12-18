import hashlib,json,urllib.request,time,re
from pathlib import Path
d=Path(__file__).parent
m=json.loads((d/'manifest.json').read_text())
def get(path,lang='en'):
 req=urllib.request.Request('https://hellosaki.com/'+path+'?check='+str(time.time_ns()),headers={'Accept-Language':lang})
 with urllib.request.urlopen(req,timeout=30) as r:
  assert r.status==200
  return r.read()
for lang,word in [('zh-CN','消息只保存一次'),('ja','返信も一巡だけ'),('en','at most one round of replies')]:
 html=get('guide',lang).decode()
 section=html.split('id="chat"')[1].split('</section>')[0]
 assert f'lang="{lang}"' in html and 'href="#chat"' in html and word in section,lang
 print(lang,'guide OK')
