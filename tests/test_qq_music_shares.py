"""QQ 音乐分享识别、歌词抓取与 AI 上下文注入的离线测试。

全部使用合成数据与 mock，不访问真实 QQ 音乐接口。
"""

import json

import pytest

import services.qq_music as qq_music


SAMPLE_SHARE = "NINE PERCENT《离不开》https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87 @QQ音乐"


@pytest.fixture()
def isolated_root(tmp_path, monkeypatch):
    root = tmp_path / "saki-data"
    root.mkdir()
    monkeypatch.setattr(qq_music, "DATA_ROOT", str(root))
    monkeypatch.setattr(qq_music, "_inbox_dir", str(root / "music_lyrics" / "inbox"))
    return root


# ---------- 识别 ----------

def test_parse_qq_music_share_basic():
    info = qq_music.parse_qq_music_share(SAMPLE_SHARE)
    assert info == {
        "artist": "NINE PERCENT",
        "title": "离不开",
        "url": "https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87",
        "source": "qq",
    }


def test_parse_qq_music_share_no_artist():
    info = qq_music.parse_qq_music_share("《离不开》https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87 @QQ音乐")
    assert info["artist"] == ""
    assert info["title"] == "离不开"


@pytest.mark.parametrize("text", [
    "NINE PERCENT《离不开》https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87",  # 缺少 @QQ音乐
    "NINE PERCENT《离不开》https://example.com/u?__=X36qQVeKqV87 @QQ音乐",       # 非 QQ 短链
    "看看这首 NINE PERCENT《离不开》https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87 @QQ音乐 怎么样",  # 前后有多余文字
    "NINE PERCENT《A》《B》https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87 @QQ音乐",  # 多个书名号
    "",
])
def test_parse_qq_music_share_rejects(text):
    assert qq_music.parse_qq_music_share(text) is None


# ---------- 标签重写与解析 ----------

def test_rewrite_to_tag_only():
    rewritten = qq_music.rewrite_music_share(SAMPLE_SHARE)
    assert rewritten.startswith("[MUSIC_SHARE:")
    assert rewritten.endswith("}]")  # 纯标签，不带尾随原文案

    info = qq_music.parse_music_share_tag(rewritten)
    assert info is not None
    assert info["artist"] == "NINE PERCENT"
    assert info["title"] == "离不开"
    assert info["url"].startswith("https://c6.y.qq.com/")
    assert info["rest"] == ""


MIXED_SUFFIX = "NINE PERCENT《Good Things》https://c6.y.qq.com/base/fcgi-bin/u?__=AyGAdnMtqBDR @QQ音乐/おはよう！"


def test_rewrite_mixed_text_before():
    rewritten = qq_music.rewrite_music_share(
        "C'est magnifique !/Roselia《Sanctuary (圣域)》https://c6.y.qq.com/base/fcgi-bin/u?__=U7TNtDSTqAzF @QQ音乐")
    assert rewritten.startswith("C'est magnifique !/[MUSIC_SHARE:")
    infos = qq_music.iter_music_shares(rewritten)
    assert len(infos) == 1
    assert infos[0]["artist"] == "Roselia"
    assert infos[0]["title"] == "Sanctuary (圣域)"


def test_rewrite_mixed_text_after():
    rewritten = qq_music.rewrite_music_share(MIXED_SUFFIX)
    assert rewritten.startswith("[MUSIC_SHARE:")
    assert rewritten.endswith("}]/おはよう！")
    assert rewritten.count("[MUSIC_SHARE:") == 1
    assert "@QQ音乐" not in rewritten  # @尾巴不再残留，避免群聊误识别成 @成员


def test_rewrite_mixed_newline_separator():
    rewritten = qq_music.rewrite_music_share("听听这首\n" + SAMPLE_SHARE + "\n怎么样")
    parts = rewritten.split("\n")
    assert parts[0] == "听听这首"
    assert parts[1].startswith("[MUSIC_SHARE:")
    assert parts[2] == "怎么样"


def test_rewrite_mixed_multi_artists_uses_dunhao():
    """QQ 多歌手文案用“、”连接（如《明天会更好》），“/”是气泡分隔。"""
    artists = "、".join(["蔡琴", "苏芮", "甄妮", "黄莺莺", "齐秦"])
    rewritten = qq_music.rewrite_music_share(
        artists + "《明天会更好》https://c6.y.qq.com/base/fcgi-bin/u?__=jIGxk4UKquxX @QQ音乐/おはよう！")
    infos = qq_music.iter_music_shares(rewritten)
    assert len(infos) == 1
    assert infos[0]["artist"] == artists  # 歌手名完整保留


def test_rewrite_artist_with_slash_kept_whole():
    """歌手段内的斜杠不拆段：“AC/DC” 应拼回完整歌手名。"""
    text = "AC/DC《Back In Black》https://c6.y.qq.com/base/fcgi-bin/u?__=AygToken12345 @QQ音乐"
    infos = qq_music.iter_music_shares(text)
    assert len(infos) == 1
    assert infos[0]["artist"] == "AC/DC"
    rewritten = qq_music.rewrite_music_share(text)
    assert '"a": "AC/DC"' in rewritten


def test_rewrite_slash_in_user_text_not_joined_into_artist():
    """用户文字段里的斜杠照常是气泡边界，不会被拼进歌手名。"""
    text = "C'est magnifique !/Roselia《Sanctuary (圣域)》https://c6.y.qq.com/base/fcgi-bin/u?__=U7TNtDSTqAzF @QQ音乐"
    infos = qq_music.iter_music_shares(text)
    assert len(infos) == 1
    assert infos[0]["artist"] == "Roselia"


def test_rewrite_already_rewritten_is_idempotent():
    tag = qq_music.build_music_share_tag(
        {"artist": "NINE PERCENT", "title": "离不开",
         "url": "https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87", "source": "qq"})
    assert qq_music.rewrite_music_share(tag) == tag
    assert qq_music.rewrite_music_share("hi/" + tag) == "hi/" + tag


def test_rewrite_leaves_non_share_mentions_untouched():
    # 单段内前后有多余文字：不是独立分享段，保持原样
    text = "看看这首 NINE PERCENT《离不开》https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87 @QQ音乐 怎么样"
    assert qq_music.rewrite_music_share(text) == text


def test_rewrite_leaves_other_content_unchanged():
    assert qq_music.rewrite_music_share("你好呀") == "你好呀"
    assert qq_music.rewrite_music_share("") == ""


def test_extract_music_share_from_raw_text():
    info = qq_music.extract_music_share(SAMPLE_SHARE)
    assert info is not None
    assert info["artist"] == "NINE PERCENT"
    assert info["title"] == "离不开"
    assert info["url"].startswith("https://c6.y.qq.com/")
    assert info["rest"] == ""


def test_extract_music_share_legacy_tag():
    """旧版标签消息（2026-11-19 当天入库）仍能识别。"""
    legacy = ('[MUSIC_SHARE:{"a": "NINE PERCENT", "t": "离不开", '
              '"u": "https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87", "s": "qq"}]'
              'NINE PERCENT《离不开》https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87 @QQ音乐')
    info = qq_music.extract_music_share(legacy)
    assert info is not None
    assert info["title"] == "离不开"
    assert info["rest"].endswith("@QQ音乐")


def test_extract_music_share_not_a_share():
    assert qq_music.extract_music_share("你好呀") is None
    assert qq_music.extract_music_share("") is None
    # 消息中段混排链接不算分享
    assert qq_music.extract_music_share("看看这首 " + SAMPLE_SHARE + " 怎么样") is None


def test_parse_music_share_tag_malformed_json_falls_back():
    assert qq_music.parse_music_share_tag("[MUSIC_SHARE:{not json}]x") is None
    assert qq_music.parse_music_share_tag("[MUSIC_SHARE:{}]x") is None
    assert qq_music.parse_music_share_tag("普通文本") is None


# ---------- LRC 剥离 ----------

def test_strip_lrc_timeline():
    lrc = "[ti:离不开]\n[ar:NINE PERCENT]\n[00:01.00]第一行\n[00:05.50]\n[00:06.00]第二行\n\n\n[00:10.00]重复"
    assert qq_music.strip_lrc_timeline(lrc) == "第一行\n第二行\n重复"


def test_strip_lrc_timeline_translation_kept():
    lrc = "[00:01.00]你好\n[00:01.00]hello\n[00:03.00]世界\n[00:03.00]world"
    assert qq_music.strip_lrc_timeline(lrc) == "你好\nhello\n世界\nworld"


def test_maybe_base64_decode():
    import base64
    encoded = base64.b64encode("[00:01.00]歌词".encode("utf-8")).decode("ascii")
    decoded = qq_music._maybe_base64_decode(encoded)
    assert "歌词" in decoded
    # 明文输入原样返回
    assert qq_music._maybe_base64_decode("[00:01.00]歌词") == "[00:01.00]歌词"


# ---------- T1 HTTP 抓取 ----------

class _FakeResponse:
    def __init__(self, url="", history=(), payload=None):
        self.url = url
        self.history = history
        self._payload = payload

    def json(self):
        return self._payload

    def close(self):
        pass


def test_resolve_songmid_from_redirect(isolated_root, monkeypatch):
    final = _FakeResponse(url="https://y.qq.com/n/ryqq/songDetail/0039MnYb0qxYhV")
    monkeypatch.setattr(qq_music.requests, "get", lambda *a, **kw: final)
    assert qq_music.resolve_songmid("https://c6.y.qq.com/base/fcgi-bin/u?__=abc") == "0039MnYb0qxYhV"


def test_resolve_songmid_from_history(isolated_root, monkeypatch):
    hop = _FakeResponse(url="https://i.y.qq.com/v8/playsong.html?songmid=004QK3K60anL4V")
    final = _FakeResponse(url="https://y.qq.com/n/ryqq/songDetail/004QK3K60anL4V", history=(hop,))
    monkeypatch.setattr(qq_music.requests, "get", lambda *a, **kw: final)
    assert qq_music.resolve_songmid("https://c6.y.qq.com/base/fcgi-bin/u?__=abc") == "004QK3K60anL4V"


def test_resolve_songmid_not_found(isolated_root, monkeypatch):
    final = _FakeResponse(url="https://y.qq.com/n/ryqq/albumDetail/0001")
    monkeypatch.setattr(qq_music.requests, "get", lambda *a, **kw: final)
    with pytest.raises(ValueError):
        qq_music.resolve_songmid("https://c6.y.qq.com/base/fcgi-bin/u?__=abc")


def test_fetch_lyric_http_ok(isolated_root, monkeypatch):
    def fake_get(url, params=None, headers=None, timeout=None):
        assert headers["Referer"] == "https://y.qq.com/portal/player.html"
        assert params["songmid"] == "0039MnYb0qxYhV"
        assert params["nobase64"] == "1"
        return _FakeResponse(payload={"retcode": 0, "lyric": "[00:01.00]第一行\n[00:03.00]第二行"})
    monkeypatch.setattr(qq_music.requests, "get", fake_get)
    assert qq_music.fetch_lyric_http("0039MnYb0qxYhV") == "第一行\n第二行"


def test_fetch_lyric_http_api_error(isolated_root, monkeypatch):
    monkeypatch.setattr(qq_music.requests, "get",
                        lambda *a, **kw: _FakeResponse(payload={"retcode": -1310}))
    with pytest.raises(ValueError):
        qq_music.fetch_lyric_http("0039MnYb0qxYhV")


def test_fetch_lyric_http_base64_payload(isolated_root, monkeypatch):
    import base64
    encoded = base64.b64encode("[00:01.00]base64歌词".encode("utf-8")).decode("ascii")
    monkeypatch.setattr(qq_music.requests, "get",
                        lambda *a, **kw: _FakeResponse(payload={"retcode": 0, "lyric": encoded}))
    assert qq_music.fetch_lyric_http("0039MnYb0qxYhV") == "base64歌词"


# ---------- 预取编排 ----------

URL = "https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87"


def test_prefetch_t1_success(isolated_root, monkeypatch):
    monkeypatch.setattr(qq_music, "resolve_songmid", lambda url: "0039MnYb0qxYhV")
    monkeypatch.setattr(qq_music, "fetch_lyric_http", lambda mid: "第一行\n第二行")
    monkeypatch.setattr(qq_music, "enqueue_browser_extraction",
                        _boom("T1 成功不应触发浏览器兜底"))
    qq_music.prefetch_lyric(URL, "NINE PERCENT", "离不开", user_id=1)
    cached = qq_music.get_share(URL)
    assert cached["status"] == "ok"
    assert cached["songmid"] == "0039MnYb0qxYhV"
    assert cached["lyric"] == "第一行\n第二行"


def _boom(message):
    def _raise(*args, **kwargs):
        raise RuntimeError(message)
    return _raise


def test_prefetch_t1_fail_t2_queued(isolated_root, monkeypatch):
    monkeypatch.setattr(qq_music, "resolve_songmid", _boom("should not resolve"))
    monkeypatch.setattr(qq_music, "enqueue_browser_extraction", lambda url, uid: True)
    qq_music.prefetch_lyric(URL, user_id=1)
    cached = qq_music.get_share(URL)
    assert cached["status"] == "pending"


def test_prefetch_t1_fail_t2_unavailable_marks_failed(isolated_root, monkeypatch):
    monkeypatch.setattr(qq_music, "resolve_songmid", _boom("should not resolve"))
    monkeypatch.setattr(qq_music, "enqueue_browser_extraction", lambda url, uid: False)
    qq_music.prefetch_lyric(URL, user_id=1)
    assert qq_music.get_share(URL)["status"] == "failed"


def test_prefetch_cached_ok_short_circuits(isolated_root, monkeypatch):
    qq_music.save_share(URL, status="ok", lyric="已有歌词")
    monkeypatch.setattr(qq_music, "resolve_songmid", _boom("should not refetch"))
    qq_music.prefetch_lyric(URL, user_id=1)
    assert qq_music.get_share(URL)["lyric"] == "已有歌词"


def test_prefetch_recent_failed_not_retried(isolated_root, monkeypatch):
    qq_music.save_share(URL, status="failed")
    monkeypatch.setattr(qq_music, "resolve_songmid", _boom("should not retry"))
    monkeypatch.setattr(qq_music, "enqueue_browser_extraction", _boom("should not retry"))
    qq_music.prefetch_lyric(URL, user_id=1)
    assert qq_music.get_share(URL)["status"] == "failed"


# ---------- 收件回收 ----------

def test_collect_lyric_inbox(isolated_root):
    inbox = isolated_root / "music_lyrics" / "inbox"
    inbox.mkdir(parents=True)
    ok_payload = {"job_id": "a" * 32, "share_url": URL, "songmid": "0039MnYb0qxYhV",
                  "lyric": "第一行\n第二行\n第三行\n第四行", "status": "ok"}
    (inbox / ("a" * 32 + ".json")).write_text(json.dumps(ok_payload, ensure_ascii=False), encoding="utf-8")
    (inbox / ("b" * 32 + ".json")).write_text("{bad json", encoding="utf-8")

    assert qq_music.collect_lyric_inbox() == 1
    cached = qq_music.get_share(URL)
    assert cached["status"] == "ok"
    assert cached["lyric"] == "第一行\n第二行\n第三行\n第四行"
    # 文件已清理（含坏文件）
    assert list(inbox.iterdir()) == []


def test_collect_inbox_does_not_overwrite_ok(isolated_root):
    qq_music.save_share(URL, status="ok", lyric="原始歌词")
    inbox = isolated_root / "music_lyrics" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / ("c" * 32 + ".json")).write_text(json.dumps(
        {"job_id": "c" * 32, "share_url": URL, "lyric": "新歌词", "status": "ok"},
        ensure_ascii=False), encoding="utf-8")
    qq_music.collect_lyric_inbox()
    assert qq_music.get_share(URL)["lyric"] == "原始歌词"


# ---------- AI 上下文注入 ----------

def test_music_share_for_ai_not_a_share(isolated_root):
    assert qq_music.music_share_for_ai("你好") == "你好"
    assert qq_music.music_share_for_ai("") == ""


SHARE_URL = "https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87"


def test_music_share_for_ai_with_lyric(isolated_root):
    qq_music.save_share(SHARE_URL, status="ok",
                        artist="NINE PERCENT", title="离不开",
                        lyric="第一行\n第二行")
    expanded = qq_music.music_share_for_ai(SAMPLE_SHARE)
    assert "[分享歌曲] NINE PERCENT《离不开》(QQ音乐)" in expanded
    assert "第一行\n第二行" in expanded
    assert "不必逐句回应" in expanded


def test_music_share_for_ai_truncates_long_lyric(isolated_root):
    long_lyric = "字" * 5000
    qq_music.save_share(SHARE_URL, status="ok", lyric=long_lyric)
    expanded = qq_music.music_share_for_ai(SAMPLE_SHARE)
    assert "歌词已截断" in expanded
    lyric_part = expanded.split("：\n", 1)[1]
    assert len(lyric_part) <= qq_music.LYRIC_CHAR_BUDGET + len("\n……（歌词已截断）")


def test_music_share_for_ai_fact_only_when_failed(isolated_root):
    qq_music.save_share(SHARE_URL, status="failed")
    expanded = qq_music.music_share_for_ai(SAMPLE_SHARE)
    assert expanded == "[分享歌曲] NINE PERCENT《离不开》(QQ音乐)"


def test_music_share_for_ai_fact_only_when_pending(isolated_root):
    expanded = qq_music.music_share_for_ai(SAMPLE_SHARE)  # 从未抓取过
    assert expanded == "[分享歌曲] NINE PERCENT《离不开》(QQ音乐)"


def test_music_share_for_ai_legacy_tag_message(isolated_root):
    """当天已入库的标签消息同样能注入歌词。"""
    legacy = ('[MUSIC_SHARE:{"a": "NINE PERCENT", "t": "离不开", '
              '"u": "https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87", "s": "qq"}]')
    qq_music.save_share(SHARE_URL, status="ok", lyric="第一行\n第二行")
    expanded = qq_music.music_share_for_ai(legacy)
    assert "第一行\n第二行" in expanded


def test_music_share_for_ai_mixed_raw_segments(isolated_root):
    """分享与普通文字混排（“/”分隔）时，分享段就地展开，周围文字保留。"""
    qq_music.save_share(SHARE_URL, status="ok",
                        artist="NINE PERCENT", title="离不开",
                        lyric="第一行\n第二行")
    expanded = qq_music.music_share_for_ai("听听这首/" + SAMPLE_SHARE + "/不错吧")
    assert expanded.startswith("听听这首/[分享歌曲] NINE PERCENT《离不开》(QQ音乐)")
    assert "第一行\n第二行" in expanded
    assert expanded.endswith("不错吧")


def test_music_share_for_ai_mixed_tag_inline(isolated_root):
    """混排消息中的标签就地展开，前后文字原样保留。"""
    tag = qq_music.build_music_share_tag(
        {"artist": "NINE PERCENT", "title": "离不开", "url": SHARE_URL, "source": "qq"})
    qq_music.save_share(SHARE_URL, status="ok", lyric="第一行\n第二行")
    expanded = qq_music.music_share_for_ai("早上好！" + tag + "听听看")
    assert expanded.startswith("早上好！[分享歌曲] NINE PERCENT《离不开》(QQ音乐)")
    assert "第一行\n第二行" in expanded
    assert expanded.endswith("听听看")
    assert "[MUSIC_SHARE:" not in expanded


def test_music_share_for_ai_multiple_shares(isolated_root):
    """一条消息里两处分享分别展开。"""
    other_url = "https://c6.y.qq.com/base/fcgi-bin/u?__=OtherToken1234"
    tag = qq_music.build_music_share_tag(
        {"artist": "NINE PERCENT", "title": "离不开", "url": SHARE_URL, "source": "qq"})
    qq_music.save_share(SHARE_URL, status="ok", lyric="第一行\n第二行")
    qq_music.save_share(other_url, status="failed")
    expanded = qq_music.music_share_for_ai(tag + "/" + SAMPLE_SHARE.replace(
        "X36qQVeKqV87", "OtherToken1234"))
    assert expanded.count("[分享歌曲]") == 2
    assert "第一行\n第二行" in expanded
    assert "[分享歌曲] NINE PERCENT《离不开》(QQ音乐)" in expanded


def test_music_share_for_ai_leaves_text_with_bookquotes(isolated_root):
    """单段内混排（无分隔符）不是分享，保持原样不注入。"""
    text = "看看这首 NINE PERCENT《离不开》https://c6.y.qq.com/base/fcgi-bin/u?__=X36qQVeKqV87 @QQ音乐 怎么样"
    assert qq_music.music_share_for_ai(text) == text


# ---------- 混排识别与预取 ----------

def test_iter_music_shares_mixed_and_dedup(isolated_root):
    tag = qq_music.build_music_share_tag(
        {"artist": "NINE PERCENT", "title": "离不开", "url": SHARE_URL, "source": "qq"})
    infos = qq_music.iter_music_shares("你好/" + tag + "/" + SAMPLE_SHARE)
    assert len(infos) == 1  # 同一链接去重
    assert infos[0]["url"] == SHARE_URL


def test_iter_music_shares_raw_only(isolated_root):
    infos = qq_music.iter_music_shares(MIXED_SUFFIX)
    assert len(infos) == 1
    assert infos[0]["title"] == "Good Things"


def test_iter_music_shares_none(isolated_root):
    assert qq_music.iter_music_shares("你好") == []
    assert qq_music.iter_music_shares("") == []


def test_wait_for_browser_lyrics_before_return(isolated_root, monkeypatch):
    monkeypatch.setattr(qq_music, "resolve_songmid", _boom("offline"))
    monkeypatch.setattr(qq_music, "enqueue_browser_extraction", lambda *args: True)
    def complete_job(_seconds):
        qq_music.save_share(SHARE_URL, status="ok", lyric="稍后取得的歌词")
    monkeypatch.setattr(qq_music.time, "sleep", complete_job)
    saved = qq_music.rewrite_music_share("来听！/" + SAMPLE_SHARE, user_id=1)
    qq_music.save_share(SHARE_URL, status="failed")
    assert "稍后取得的歌词" in qq_music.music_share_for_ai(saved)


def test_first_send_keeps_snapshot_for_prompt_and_retry(isolated_root, monkeypatch):
    lyric = "合成/歌词}]\n另一行"
    monkeypatch.setattr(qq_music, "resolve_songmid", lambda url: "0039MnYb0qxYhV")
    monkeypatch.setattr(qq_music, "fetch_lyric_http", lambda mid: lyric)
    original = "听这首！/" + SAMPLE_SHARE
    saved = qq_music.rewrite_music_share(original, user_id=1)
    qq_music.save_share(SHARE_URL, status="failed")
    assert lyric in qq_music.music_share_for_ai(saved)
    assert qq_music.without_music_lyrics(saved) == qq_music.rewrite_music_share(original)


def test_export_late_cached_lyrics(isolated_root, accounts_client):
    endpoint = "/api/music/lyrics"
    assert accounts_client.post(endpoint, json={"urls": [SHARE_URL]}).json == {}
    qq_music.save_share(SHARE_URL, status="ok", lyric="合成歌词")
    assert accounts_client.post(endpoint, json={"urls": [SHARE_URL]}).json == {SHARE_URL: "合成歌词"}
    assert accounts_client.post(endpoint, json=[]).status_code == 400


def test_send_then_retry_with_newly_available_lyrics(isolated_root, accounts_client, monkeypatch):
    monkeypatch.setattr(qq_music, "resolve_songmid", _boom("offline"))
    monkeypatch.setattr(qq_music, "enqueue_browser_extraction", lambda *args: False)
    import app as application
    from core import user_resources, utils
    monkeypatch.setattr(utils, "USERS_ROOT", application.USERS_ROOT)
    monkeypatch.setattr(user_resources, "USERS_ROOT", application.USERS_ROOT)
    assert accounts_client.post("/api/characters/add", json={"id": "music_test", "name": "Music"}).status_code == 200
    data = {"message": SAMPLE_SHARE, "request_id": "music-test-retry-123"}
    assert accounts_client.post("/api/characters/add", json={"id": "music_two", "name": "Two"}).status_code == 200
    assert accounts_client.post("/api/groups/add", json={"id": "music_group", "name": "Group",
                                                         "members": ["music_test", "music_two"]}).status_code == 200
    paths = ["/api/music_test", "/api/group/music_group"]
    for path in paths:
        history = accounts_client.get(path + "/history")
        assert history.status_code == 200, (path, history.json)
        before = history.json["messages"]
        for action in ("/messages", "/chat"):
            failure = accounts_client.post(path + action, json=data)
            assert failure.status_code == 422 and failure.json["error"] == "music_lyrics_unavailable"
        assert accounts_client.get(path + "/history").json["messages"] == before

    monkeypatch.setattr(qq_music, "resolve_songmid", lambda url: "0039MnYb0qxYhV")
    monkeypatch.setattr(qq_music, "fetch_lyric_http", lambda mid: "合成歌词")
    for path in paths:
        delivered = accounts_client.post(path + "/messages", json=data)
        assert delivered.status_code == 201
        last = accounts_client.get(path + "/history").json["messages"][-1]
        assert "合成歌词" in qq_music.music_share_for_ai(last["raw_content"])
        if path == paths[0]:
            qq_music.save_share(SHARE_URL, status="failed")
            retry = accounts_client.post(path + "/messages", json=data)
            assert retry.status_code == 201 and delivered.json["user_id"] == retry.json["user_id"]
            assert accounts_client.post(path + "/messages", json={**data, "message": "另一条"}).status_code == 409
