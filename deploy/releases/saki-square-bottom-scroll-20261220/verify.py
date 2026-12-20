import time
import urllib.error
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


ts = str(time.time_ns())
with urllib.request.urlopen(f"https://hellosaki.com/login?check={ts}", timeout=20) as resp:
    assert resp.status == 200, resp.status
print("GET /login OK (200)")

opener = urllib.request.build_opener(NoRedirect)
try:
    with opener.open(f"https://hellosaki.com/square?check={ts}", timeout=20) as resp:
        html = resp.read().decode("utf-8")
        assert resp.status == 200, resp.status
        assert "height: 100dvh;" in html
        assert "calc(96px + env(safe-area-inset-bottom, 0px))" in html
        print("GET /square OK (200, updated CSS present)")
except urllib.error.HTTPError as err:
    location = err.headers.get("Location", "")
    assert err.code in (301, 302, 303, 307, 308) and "/login" in location, (err.code, location)
    print(f"GET /square redirected to {location} ({err.code}, requires login)")

for lang in ("zh-CN", "ja", "en"):
    req = urllib.request.Request(
        f"https://hellosaki.com/guide?check={time.time_ns()}",
        headers={"Accept-Language": lang},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        assert resp.status == 200, (lang, resp.status)
        html = resp.read().decode("utf-8")
    assert f'lang="{lang}"' in html, lang
    assert 'id="square"' in html and 'href="#square"' in html, lang
    print(f"{lang} guide #square OK (200)")
