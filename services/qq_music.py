"""QQ 音乐分享识别、歌词抓取与 AI 上下文注入。

用户在聊天中粘贴 QQ 音乐分享文案（``歌手《歌名》https://c6.y.qq.com/... @QQ音乐``）
时，消息入库会被重写为 ``[MUSIC_SHARE:{json}]`` 结构化标签（纯标签，不带原文案），
前端把标签渲染为专属分享卡片，后端在入库时触发歌词预取，并在构建 prompt 时把
歌词注入 AI 上下文。

歌词抓取分两层：

- T1：纯 HTTP。跟随短链重定向拿到 songmid，再调 QQ 网页端歌词接口。
- T2：浏览器兜底。通过 web_agent 单槽队列下发 ``extract_lyrics`` 任务，
  由 Playwright 打开页面、展开歌词后抽取文本，结果写入收件目录后回收入缓存。

新分享在取得歌词后发送；历史消息仍可按已有缓存生成上下文。
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from urllib.parse import urlsplit

import requests

from core.runtime import DATA_ROOT

# ---------- 识别与标签 ----------

# 整条消息即一条 QQ 音乐分享：歌手《歌名》短链 @QQ音乐
QQ_SHARE_RE = re.compile(
    r"^\s*(?P<head>[^《》\n]*?)《(?P<title>[^《》\n]+)》\s*"
    r"(?P<url>https://c6\.y\.qq\.com/base/fcgi-bin/u\?__=\S+?)\s*"
    r"@QQ音乐\s*$"
)

MUSIC_SHARE_TAG_RE = re.compile(
    r"^\[MUSIC_SHARE:(?P<json>\{[\s\S]*\})\]\s*(?P<rest>[\s\S]*)$"
)

# 混排消息中就地找标签（非贪心到第一个 “}]”；JSON 值不含 “}” 场景足够）
MUSIC_SHARE_TAG_ANYWHERE_RE = re.compile(r"\[MUSIC_SHARE:(?P<json>\{[\s\S]*?\})\]")

# 分享文案尾锚：歌名 + 短链 + @QQ音乐（短链内部含 “/”，绝不能按分隔符切段）。
# @QQ音乐 后必须是分段边界（/、换行或消息结尾），否则只是普通文字里提到分享格式。
QQ_SHARE_TAIL_RE = re.compile(
    r"《(?P<title>[^《》\n]+)》\s*(?P<url>https://c6\.y\.qq\.com/base/fcgi-bin/u\?__=\S+?)\s*"
    r"@QQ音乐(?=/|\n|$)"
)


def _find_raw_share_spans(text: str) -> list:
    """找出原文分享在混排消息中的区间 [(start, end, info)]。

    尾部用 ``《歌名》短链@QQ音乐`` 锚定；头部取最近的 “/”、换行之后到歌名前的部分。
    歌手段内的斜杠不拆段：向左拼回 “AC/DC” 这类纯西文艺人片段（QQ 多歌手文案
    用“、”连接，天然不受影响）。
    """
    spans = []
    for match in QQ_SHARE_TAIL_RE.finditer(text):
        boundary = max(text.rfind("/", 0, match.start()), text.rfind("\n", 0, match.start()))
        start = boundary + 1
        # 向左跨 “/西文艺人片段” 拼回含斜杠的歌手名
        while start >= 2 and text[start - 1] == "/":
            prev_boundary = max(text.rfind("/", 0, start - 1), text.rfind("\n", 0, start - 1))
            fragment = text[prev_boundary + 1:start - 1]
            if not re.fullmatch(r"[A-Za-z0-9.&+'\-]{1,20}", fragment):
                break
            start = prev_boundary + 1
        artist = text[start:match.start()].strip()
        if "《" in artist or "》" in artist:
            continue
        spans.append((start, match.end(), {
            "artist": artist,
            "title": match.group("title").strip(),
            "url": match.group("url").strip(),
            "source": "qq",
        }))
    return spans

# QQ 音乐落地页 URL 中的 songmid（14 位字母数字）
SONGMID_RE = re.compile(r"(?:songDetail/|songmid=|songmid%3D)([0-9A-Za-z]{14})")

QQ_LYRIC_API = "https://c.y.qq.com/lyric/fcgi-bin/fcg_query_lyric_new.fcg"
QQ_LYRIC_REFERER = "https://y.qq.com/portal/player.html"

HTTP_TIMEOUT = 6
LYRIC_CHAR_BUDGET = 1200
BROWSER_RESULT_CHAR_BUDGET = 8000
SEND_LYRIC_WAIT_SECONDS = 30
FAILED_RETRY_SECONDS = 24 * 3600

_inflight: dict[str, threading.Event] = {}
_inflight_lock = threading.Lock()

_inbox_dir = os.path.join(DATA_ROOT, "music_lyrics", "inbox")


def parse_qq_music_share(content: str) -> dict | None:
    """从纯文本分享文案解析出歌手、歌名与短链。"""
    match = QQ_SHARE_RE.match(str(content or "").strip())
    if not match:
        return None
    artist = match.group("head").strip()
    # 分享文案前面有时带「推荐歌曲」「分享了」之类的引导语，保留原样交给展示层。
    return {
        "artist": artist,
        "title": match.group("title").strip(),
        "url": match.group("url").strip(),
        "source": "qq",
    }


def build_music_share_tag(info: dict) -> str:
    payload = {
        "a": str(info.get("artist") or ""),
        "t": str(info.get("title") or ""),
        "u": str(info.get("url") or ""),
        "s": str(info.get("source") or "qq"),
    }
    if info.get("lyric"):
        # Keep message directives and bubble delimiters inside an opaque JSON field.
        payload["l64"] = base64.urlsafe_b64encode(info["lyric"].encode("utf-8")).decode("ascii")
    return "[MUSIC_SHARE:%s]" % json.dumps(payload, ensure_ascii=False)


def _tag_lyric(payload):
    value = payload.get("l64")
    if not isinstance(value, str) or len(value) > BROWSER_RESULT_CHAR_BUDGET * 6:
        return ""
    try:
        return base64.b64decode(value, altchars=b"-_", validate=True).decode("utf-8")[:BROWSER_RESULT_CHAR_BUDGET]
    except (ValueError, UnicodeError):
        return ""


def without_music_lyrics(content):
    """Compare delivery retries independently of the server's lyric snapshot."""
    def remove_snapshot(match):
        try:
            payload = json.loads(match.group("json"))
        except ValueError:
            return match.group()
        if "l64" not in payload:
            return match.group()
        del payload["l64"]
        return "[MUSIC_SHARE:%s]" % json.dumps(payload, ensure_ascii=False)
    return MUSIC_SHARE_TAG_ANYWHERE_RE.sub(remove_snapshot, content)


def parse_music_share_tag(content: str) -> dict | None:
    """解析 ``[MUSIC_SHARE:{json}]`` 标签。

    新消息只存标签本体；2026-11-19 首个批次标签后带原文案（rest 字段），两种都能解析。
    """
    match = MUSIC_SHARE_TAG_RE.match(str(content or "").strip())
    if not match:
        return None
    try:
        payload = json.loads(match.group("json"))
    except ValueError:
        return None
    if not isinstance(payload, dict) or not str(payload.get("u") or ""):
        return None
    return {
        "artist": str(payload.get("a") or ""),
        "title": str(payload.get("t") or ""),
        "url": str(payload.get("u") or ""),
        "source": str(payload.get("s") or "qq"),
        "rest": match.group("rest").strip(),
    }


def rewrite_music_share(content: str, *, user_id=None) -> str:
    """消息入库前调用：命中 QQ 分享文案则重写为标签。

    纯分享消息整条替换为纯标签；与其他文字混排时就地替换分享段
    （``歌手《歌名》短链@QQ音乐``），其余文字原样保留。
    """
    text = str(content or "")
    spans = _find_raw_share_spans(text) if "@QQ音乐" in text else []
    if not spans and (user_id is None or "[MUSIC_SHARE:" not in text):
        return content
    out = []
    cursor = 0
    for start, end, info in spans:
        out.append(text[cursor:start])
        out.append(build_music_share_tag(info))
        cursor = end
    out.append(text[cursor:])
    rewritten = "".join(out)
    if user_id is None:
        return rewritten
    deadline = time.monotonic() + SEND_LYRIC_WAIT_SECONDS
    lyrics = {}

    def attach(match):
        info = parse_music_share_tag(match.group())
        if not info:
            return match.group()
        payload = json.loads(match.group("json"))
        if _tag_lyric(payload).strip():
            return match.group()
        url = info["url"]
        if url not in lyrics:
            if time.monotonic() >= deadline:
                raise MusicLyricsUnavailable()
            prefetch_lyric(url, info["artist"], info["title"], user_id, retry_failed=True)
            while True:
                collect_lyric_inbox()
                cached = get_share(url) or {}
                if cached.get("status") == "ok" and (cached.get("lyric") or "").strip():
                    lyrics[url] = cached["lyric"]
                    break
                with _inflight_lock:
                    fetching = url in _inflight
                remaining = deadline - time.monotonic()
                if remaining <= 0 or (not fetching and cached.get("status") != "pending"):
                    raise MusicLyricsUnavailable()
                time.sleep(min(0.5, remaining))
        return build_music_share_tag({**info, "lyric": lyrics[url]})

    return MUSIC_SHARE_TAG_ANYWHERE_RE.sub(attach, rewritten)


class MusicLyricsUnavailable(Exception):
    """A new share cannot be delivered until it contains lyrics."""


def extract_music_share(content: str) -> dict | None:
    """统一识别一条消息是否 QQ 音乐分享（标签优先，原文正则兜底）。"""
    info = parse_music_share_tag(content)
    if info:
        return info
    raw = parse_qq_music_share(content)
    if raw:
        raw["rest"] = ""
    return raw


def iter_music_shares(content: str) -> list:
    """找出消息里的所有 QQ 音乐分享（混排也行），用于预取歌词。

    标签可出现在消息任意位置；原文分享按尾锚 + 分隔符边界识别。
    同一链接去重，保持出现顺序。
    """
    text = str(content or "")
    infos = []
    seen = set()

    def _add(payload):
        url = str(payload.get("u") or payload.get("url") or "")
        if url and url not in seen:
            seen.add(url)
            infos.append({
                "artist": str(payload.get("a") or payload.get("artist") or ""),
                "title": str(payload.get("t") or payload.get("title") or ""),
                "url": url,
                "source": str(payload.get("s") or payload.get("source") or "qq"),
            })

    for match in MUSIC_SHARE_TAG_ANYWHERE_RE.finditer(text):
        try:
            payload = json.loads(match.group("json"))
        except ValueError:
            continue
        if isinstance(payload, dict):
            _add(payload)
    for _, _, info in _find_raw_share_spans(text):
        _add(info)
    return infos


# ---------- 缓存 ----------

def _db_path() -> str:
    return os.path.join(DATA_ROOT, "music_shares.sqlite")


def _connect() -> sqlite3.Connection:
    os.makedirs(DATA_ROOT, exist_ok=True)
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS music_shares (
            share_url TEXT PRIMARY KEY,
            songmid TEXT,
            artist TEXT,
            title TEXT,
            lyric TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            fetched_at REAL
        )
        """
    )
    conn.commit()
    return conn


def get_share(share_url: str) -> dict | None:
    try:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM music_shares WHERE share_url = ?", (str(share_url or ""),)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def save_share(share_url: str, *, status: str, songmid: str = "", artist: str = "",
               title: str = "", lyric: str = "") -> None:
    try:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO music_shares (share_url, songmid, artist, title, lyric, status, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(share_url) DO UPDATE SET
                    songmid = excluded.songmid,
                    artist = excluded.artist,
                    title = excluded.title,
                    lyric = excluded.lyric,
                    status = excluded.status,
                    fetched_at = excluded.fetched_at
                """,
                (str(share_url or ""), songmid, artist, title, lyric, status, time.time()),
            )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error:
        pass


# ---------- T1：纯 HTTP 抓取 ----------

def resolve_songmid(share_url: str) -> str:
    """跟随 QQ 音乐短链重定向，从落地 URL 提取 songmid。"""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        )
    }
    response = requests.get(
        str(share_url or ""), headers=headers, timeout=HTTP_TIMEOUT,
        allow_redirects=True, stream=True,
    )
    response.close()
    candidates = [response.url]
    if response.history:
        candidates = [step.url for step in response.history] + candidates
    for url in candidates:
        match = SONGMID_RE.search(url or "")
        if match:
            return match.group(1)
    raise ValueError("songmid_not_found")


def strip_lrc_timeline(lyric: str) -> str:
    """去掉 LRC 时间轴与元信息标签，压缩空行。"""
    text = str(lyric or "")
    text = re.sub(r"\[[a-zA-Z]+:[^\]]*\]", "", text)  # [ti:] [ar:] [offset:] 等
    text = re.sub(r"\[\d{1,2}:\d{1,2}(?:[.:]\d{1,3})?\]", "", text)  # [00:12.34]
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    # 翻译行（逐行对译）保留——对 AI 上下文无害；只去掉完全重复的空节拍。
    return "\n".join(lines)


def _maybe_base64_decode(value: str) -> str:
    text = str(value or "").strip()
    if not text or "[" in text or "\n" in text:
        return value
    try:
        decoded = base64.b64decode(text).decode("utf-8", "replace")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return value
    return decoded if decoded.strip() else value


def fetch_lyric_http(songmid: str) -> str:
    """调 QQ 网页端歌词接口（需 Referer 伪装来源）。"""
    headers = {"Referer": QQ_LYRIC_REFERER}
    params = {"songmid": songmid, "format": "json", "nobase64": "1"}
    response = requests.get(QQ_LYRIC_API, params=params, headers=headers,
                            timeout=HTTP_TIMEOUT)
    payload = response.json()
    if int(payload.get("retcode", -1)) != 0:
        raise ValueError("qq_lyric_api_error:%s" % payload.get("retcode"))
    lyric = _maybe_base64_decode(str(payload.get("lyric") or ""))
    lyric = strip_lrc_timeline(lyric)
    if not lyric:
        raise ValueError("empty_lyric")
    return lyric[:BROWSER_RESULT_CHAR_BUDGET]


# ---------- T2：浏览器兜底（web_agent 单槽队列） ----------

def enqueue_browser_extraction(share_url: str, user_id) -> bool:
    """尝试把抽取任务塞进 agent 队列；worker 未运行或槽位被占时返回 False。"""
    try:
        from core.web_agent import enqueue
        job_id = enqueue(
            DATA_ROOT,
            user_id=int(user_id),
            char_id="system",
            url=str(share_url or ""),
            cookie="",
            ui_language="zh-CN",
            output_language="zh-CN",
            task="extract_lyrics",
        )
        return bool(job_id)
    except Exception:
        return False


def collect_lyric_inbox() -> int:
    """回收浏览器抽取结果：导入缓存库并清理收件文件。返回导入条数。"""
    imported = 0
    if not os.path.isdir(_inbox_dir):
        return 0
    for name in os.listdir(_inbox_dir):
        if not name.endswith(".json"):
            continue
        path = os.path.join(_inbox_dir, name)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            share_url = str(payload.get("share_url") or "")
            status = "ok" if str(payload.get("status") or "") == "ok" else "failed"
            if share_url:
                existing = get_share(share_url)
                if existing and existing.get("status") == "ok":
                    pass  # 已有成功结果，不覆盖
                else:
                    save_share(
                        share_url,
                        status=status,
                        songmid=str(payload.get("songmid") or ""),
                        lyric=strip_lrc_timeline(str(payload.get("lyric") or ""))[:BROWSER_RESULT_CHAR_BUDGET]
                        if status == "ok" else "",
                    )
                    imported += 1
        except (OSError, ValueError):
            pass
        try:
            os.unlink(path)
        except OSError:
            pass
    return imported


# ---------- 预取编排 ----------

def prefetch_lyric(share_url: str, artist: str = "", title: str = "",
                   user_id=None, *, retry_failed=False) -> None:
    """T1 抓取，失败时排队 T2。任何异常都被吞掉，绝不影响聊天流程。"""
    share_url = str(share_url or "").strip()
    if not re.fullmatch(r"https://c6\.y\.qq\.com/base/fcgi-bin/u\?__=[A-Za-z0-9_-]+", share_url):
        return
    with _inflight_lock:
        existing = _inflight.get(share_url)
        if existing is None:
            _inflight[share_url] = threading.Event()
    if existing is not None:
        existing.wait(HTTP_TIMEOUT)
        return
    try:
        collect_lyric_inbox()
        cached = get_share(share_url)
        if cached and cached.get("status") == "ok" and (cached.get("lyric") or "").strip():
            return
        if (cached and cached.get("status") in ("failed", "pending")
                and cached.get("fetched_at")
                and (cached["status"] == "pending" or not retry_failed)
                and time.time() - float(cached["fetched_at"]) < (90 if retry_failed else FAILED_RETRY_SECONDS)):
            return
        try:
            songmid = resolve_songmid(share_url)
            lyric = fetch_lyric_http(songmid)
            save_share(share_url, status="ok", songmid=songmid,
                       artist=artist, title=title, lyric=lyric)
            return
        except Exception:
            pass  # T1 失败，尝试浏览器兜底
        if user_id:
            save_share(share_url, status="pending", artist=artist, title=title)
            if enqueue_browser_extraction(share_url, user_id):
                return
        save_share(share_url, status="failed", artist=artist, title=title)
    except Exception:
        pass
    finally:
        with _inflight_lock:
            _inflight.pop(share_url).set()


# ---------- AI 上下文注入 ----------

def _expand_share_for_ai(info: dict) -> str:
    """把一处分享展开为 AI 上下文：歌曲事实 +（缓存命中时的）歌词。"""
    collect_lyric_inbox()
    cached = get_share(info["url"]) or {}
    artist = cached.get("artist") or info["artist"]
    title = cached.get("title") or info["title"]
    head = "[分享歌曲] %s《%s》(QQ音乐)" % (artist, title)
    lyric = info.get("lyric") or (cached.get("lyric") if cached.get("status") == "ok" else "")
    if lyric:
        if len(lyric) > LYRIC_CHAR_BUDGET:
            lyric = lyric[:LYRIC_CHAR_BUDGET].rstrip() + "\n……（歌词已截断）"
        return ("%s\n该歌曲歌词如下（可能不完整，仅作上下文，"
                "不必逐句回应，也不必主动复述）：\n%s") % (head, lyric)
    return head


def _expand_tag_match(match: "re.Match") -> str:
    try:
        payload = json.loads(match.group("json"))
    except ValueError:
        return match.group(0)
    if not isinstance(payload, dict) or not str(payload.get("u") or ""):
        return match.group(0)
    return _expand_share_for_ai({
        "lyric": _tag_lyric(payload),
        "artist": str(payload.get("a") or ""),
        "title": str(payload.get("t") or ""),
        "url": str(payload.get("u") or ""),
        "source": str(payload.get("s") or "qq"),
    })


def _expand_raw_segments(text: str) -> str:
    """把混排消息中的原文分享段就地展开，其余文字原样保留。"""
    if "《" not in text or "@QQ音乐" not in text:
        return text
    spans = _find_raw_share_spans(text)
    if not spans:
        return text
    out = []
    cursor = 0
    for start, end, info in spans:
        out.append(text[cursor:start])
        out.append(_expand_share_for_ai(info))
        cursor = end
    out.append(text[cursor:])
    return "".join(out)


def music_share_for_ai(content: str) -> str:
    """把消息中的 QQ 音乐分享展开为带歌词的 AI 上下文。

    支持与其他文字混排：分享段落（原文或标签）就地替换为展开内容，
    周围文字原样保留。与 ``voice_message_for_ai`` 同一模式：
    不是分享消息时原样返回。歌词缺失/失败时只注入歌曲事实。
    """
    text = str(content or "")
    if not text:
        return text
    expanded = _expand_raw_segments(text)
    if "[MUSIC_SHARE:" not in expanded:
        return expanded
    return MUSIC_SHARE_TAG_ANYWHERE_RE.sub(_expand_tag_match, expanded)
