import hashlib,json,urllib.request,time,re
from pathlib import Path
d=Path(__file__).parent
m=json.loads((d/'manifest.json').read_text())
def get(path,lang='en'):
 req=urllib.request.Request('https://hellosaki.com/'+path+'?check='+str(time.time_ns()),headers={'Accept-Language':lang})
 with urllib.request.urlopen(req,timeout=30) as r:
  assert r.status==200
  return r.read()
for lang,words in [('zh-CN',['长按','PNG','分享']),('ja',['長押し','PNG','共有']),('en',['phone-width PNG','Share','holding'])]:
 html=get('guide',lang).decode()
 section=html.split('id="chat-records"')[1].split('</section>')[0]
 assert f'lang="{lang}"' in html and 'href="#chat-records"' in html and all(w in section for w in words),lang
 print(lang,'guide OK')
for name in ['static/chat-png.js','static/vendor/html2canvas-1.4.1.min.js']:
 assert hashlib.sha256(get(name)).hexdigest()==m[name]['after'],name
 print(name,'public SHA256 OK')
