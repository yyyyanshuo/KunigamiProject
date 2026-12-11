"""Annual report statistics computed from one account's own stored data.

The scheduler recomputes every account nightly and stores the result under
``users/<uid>/annual_report/<year>.json``; web requests only read that file
(and compute once when it does not exist yet). Everything here is read-only
over the account's chat databases, call records, moments and milestones.
See docs/changes/CHG-20261211-003-annual-report.md.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from core.config import USERS_DB, USERS_ROOT
from core.json_storage import atomic_write_json
from core.message_tags import canonicalize_message_tags
from core.time_utils import (
    BEIJING_TZ,
    beijing_now,
    get_character_timezone,
    get_user_timezone,
    get_zone,
    parse_beijing_timestamp,
)
from services.image_tags import iter_image_tags
from services.voice_messages import parse_voice_message_tag

REPORT_VERSION = 1
DEFAULT_AVATAR = "/static/default_avatar.png"
DEFAULT_GROUP_AVATAR = "/static/default_group.png"

# Night = 23:00-04:59, morning = 06:00-09:59, in the account's own timezone.
NIGHT_HOURS = frozenset({23, 0, 1, 2, 3, 4})
MORNING_HOURS = frozenset({6, 7, 8, 9})
REUNION_MIN_GAP_DAYS = 14
AWARD_MIN_MESSAGES = 10
WORDY_MIN_REPLIES = 30
# Bound nightly tokenization time per account; larger inputs are sampled evenly.
KEYWORD_CHAR_LIMITS = {"zh": 300_000, "ja": 80_000, "en": 200_000}

_TRANSFER_RE = re.compile(
    r"\[(?P<kind>转账|已领取转账|已退回转账|TRANSFER|TRANSFER_ACCEPTED|TRANSFER_RETURNED):(?P<body>[^\]\r\n]+)\]"
)
_RETURNED_KINDS = {"已退回转账", "TRANSFER_RETURNED"}
_AMOUNT_RE = re.compile(r"([^0-9]*?)((?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,2})?)([^0-9]*)")
_TICKLE_RE = re.compile(r"\[tickle(?:_([A-Za-z0-9_-]+))?\]")
# Stored as [STICKER]official:<pack>:<file> or [STICKER]user:<file>; "/" ends the bubble.
_STICKER_RE = re.compile(r"\[STICKER\]([^\[\]/\n]+)")
_MUSIC_RE = re.compile(r"\[MUSIC_SHARE:\{.*?\}\]", re.DOTALL)
_TAG_RE = re.compile(r"\[[^\[\]\n]{0,64}\](?:\([^()\n]*\))*")
_URL_RE = re.compile(r"https?://\S+")
_KANA_RE = re.compile(r"[぀-ゟ゠-ヿ]")
_HAN_RE = re.compile(r"[一-鿿]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]{2,}")
_PHRASE_STRIP = " \t\r\n。．.!！?？~～…,，、;；:：\"'“”‘’()（）"
_ONLY_SYMBOLS_RE = re.compile(r"^[\W\d_]+$")

_ZH_STOP = set(
    "时候 东西 事情 感觉 问题 时间 现在 今天 明天 昨天 晚上 早上 中午 下午 一下 这样 那样 什么 怎么 "
    "没有 不是 就是 还是 可以 知道 觉得 我们 你们 他们 她们 自己 一个 一点 有点 真的 哈哈 哈哈哈 "
    "嗯嗯 好的 东东 地方 样子 意思 时间段 部分 方面 情况 人家 那边 这边 这里 那里 一会 一会儿".split()
)
_ZH_PARTICLES = set("吧呢啊呀嘛哦啦哈")
_JA_STOP = set(
    "こと もの ところ ため よう それ これ あれ どれ ここ そこ あそこ 今日 明日 昨日 さん ちゃん くん "
    "様 方 時 中 後 前 感じ 気 人 自分 私 僕 俺 あなた 君 みんな 本当 ほんと".split()
)
_EN_STOP = set(
    "the and you that have for not with this but your are was what all just can like will about "
    "get too out how now its it's i'm don't dont can't cant yes yeah okay one also really very "
    "more some from they them then there their when what's that's which who would could should "
    "been were has had did does doing going gonna know think want much good well here see"
    .split()
)


# ----------------------------------------------------------------- settings

def report_year() -> int:
    try:
        return int(os.getenv("ANNUAL_REPORT_YEAR", "2026"))
    except ValueError:
        return 2026


def _window_time(name: str, default: str) -> datetime:
    value = datetime.fromisoformat(os.getenv(name, default))
    return value if value.tzinfo else value.replace(tzinfo=BEIJING_TZ)


def entry_visible(now: datetime | None = None) -> bool:
    """Whether the floating entry is shown site-wide (Beijing-time window)."""
    year = report_year()
    start = _window_time("ANNUAL_REPORT_ENTRY_START", f"{year}-12-01T00:00:00+08:00")
    end = _window_time("ANNUAL_REPORT_ENTRY_END", f"{year + 1}-02-01T00:00:00+08:00")
    current = beijing_now(now)
    return start <= current < end


def preview_user_ids() -> list[int]:
    """Accounts computed as soon as the task process starts, so they can check the
    report before everyone else's is ready that night. Default: account 1."""
    ids = []
    for part in os.getenv("ANNUAL_REPORT_PREVIEW_USERS", "1").split(","):
        part = part.strip()
        if part.isascii() and part.isdigit() and int(part) > 0 and int(part) not in ids:
            ids.append(int(part))
    return ids


_ready: dict[str, tuple[int, int, bool]] = {}  # cache file -> (mtime, size, usable); checked on every page


def report_ready(user_id: int, year: int | None = None) -> bool:
    """Whether this account's report has been computed and can be shown as is."""
    year = int(year or report_year())
    path = cache_path(user_id, year)
    try:
        info = os.stat(path)
    except OSError:
        return False
    seen = _ready.get(path)
    if seen and seen[:2] == (info.st_mtime_ns, info.st_size):
        return seen[2]
    usable = load_report(user_id, year) is not None
    _ready[path] = (info.st_mtime_ns, info.st_size, usable)
    return usable


def entry_ready(user_id, now: datetime | None = None) -> bool:
    """The floating entry: inside the window, and only once this account's report exists.
    Nobody's first visit has to be computed by the web worker, and an account whose
    report failed to compute is not sent to a page that cannot load."""
    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        return False
    return user_id > 0 and entry_visible(now) and report_ready(user_id)


def final_after(year: int) -> datetime:
    # The year has ended in every timezone (UTC-12) by Jan 1 12:00 UTC.
    return datetime(year + 1, 1, 1, 12, 0, tzinfo=timezone.utc)


# --------------------------------------------------------------- file access

def _user_dir(user_id: int) -> str:
    return os.path.join(USERS_ROOT, str(int(user_id)))


def cache_path(user_id: int, year: int) -> str:
    return os.path.join(_user_dir(user_id), "annual_report", f"{int(year)}.json")


def _read_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            value = json.load(handle)
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def _table_exists(conn, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone() is not None


def _connect_readonly(path: str):
    # Plain paths keep the local audit hook's data-root check meaningful;
    # query_only makes any accidental write fail instead of touching user data.
    conn = sqlite3.connect(path, timeout=10)
    conn.execute("PRAGMA query_only = ON")
    return closing(conn)


def _owned_chat_databases(user_id: int):
    """(kind, id, info, db_path) for the account's own characters and groups."""
    from werkzeug.exceptions import NotFound
    from core.user_resources import iter_owned_chat_databases

    found = []
    try:
        for kind, resource_id, info, db_path in iter_owned_chat_databases(user_id):
            found.append((kind, resource_id, info if isinstance(info, dict) else {}, str(db_path)))
    except NotFound:
        # A rejected path (e.g. a symlink) stops the walk; report what was verified.
        pass
    return found


# ------------------------------------------------------------------ helpers

class _Clock:
    """Convert stored Beijing timestamps to the account's timezone."""

    def __init__(self, zone, year: int):
        self.zone = zone
        self.year = year
        self.same = getattr(zone, "key", "") == "Asia/Shanghai"
        # Stored strings are Beijing time; pad the SQL window for timezone offsets.
        self.sql_low = f"{year - 1}-12-30"
        self.sql_high = f"{year + 1}-01-03"

    def local(self, value) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.strip())
        except ValueError:
            parsed = parse_beijing_timestamp(value)
            if parsed is None:
                return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=BEIJING_TZ)
        return parsed if (self.same and parsed.tzinfo is BEIJING_TZ) else parsed.astimezone(self.zone)

    def in_year(self, value) -> datetime | None:
        local = self.local(value)
        return local if local is not None and local.year == self.year else None


def _yield():
    # Cooperative pause so a gevent web worker can serve others between files.
    time.sleep(0)


def _clean_text(content: str) -> str:
    """User-visible words only: drops tags, stickers, images, music and URLs."""
    voice = parse_voice_message_tag(content)
    if voice:
        return voice["transcript"]
    text = content
    try:
        tags = list(iter_image_tags(text))
    except Exception:
        tags = []
    for tag in reversed(tags):
        text = text[:tag.start] + " " + text[tag.end:]
    text = _MUSIC_RE.sub(" ", text)
    text = _STICKER_RE.sub(" ", text)
    text = _URL_RE.sub(" ", text)
    text = _TAG_RE.sub(" ", text)
    return text


def _bubbles(text: str):
    for part in re.split(r"[/／\n]", text):
        part = part.strip()
        if part:
            yield part


def _parse_amount(raw: str):
    amount = re.sub(r"\s+", "", raw or "")
    match = _AMOUNT_RE.fullmatch(amount)
    if not match:
        return None
    try:
        value = Decimal(match[2])
    except InvalidOperation:
        return None
    if value <= 0:
        return None
    currency = (match[1] + match[3]).replace("￥", "¥")
    if currency.isascii():
        currency = currency.upper()
    return currency, value


def _decimal_text(value: Decimal) -> str:
    text = format(value.quantize(Decimal("0.01")), "f")
    return text[:-3] if text.endswith(".00") else text


def _excerpt(text: str, limit: int = 60) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"


# ----------------------------------------------------------------- keywords

def _keywords_zh(items: list[str]) -> Counter:
    counts = Counter()
    text = "\n".join(items)
    if not text:
        return counts
    try:
        import jieba.posseg as pseg
    except Exception:
        return counts
    # HMM discovery of unseen words is ~90% of the cost; dictionary words suffice for topics.
    for word, flag in pseg.cut(text, HMM=False):
        word = word.strip()
        if len(word) > 2 and word[-1] in _ZH_PARTICLES:
            word = word[:-1]  # 电影吧 -> 电影
        # Nouns plus verbal nouns (比赛, 训练), which name the topics people talk about.
        if ((flag or "").startswith("n") or flag == "vn") and 2 <= len(word) <= 8 and word not in _ZH_STOP and not word.isdigit():
            counts[word] += 1
    return counts


def _keywords_ja(items: list[str]) -> Counter:
    counts = Counter()
    if not items:
        return counts
    try:
        from janome.tokenizer import Tokenizer
        tokenizer = Tokenizer()
    except Exception:
        return counts
    # One bubble at a time: janome chunks long input and can split words at the seams.
    for item in items:
        for token in tokenizer.tokenize(item):
            pos = str(token.part_of_speech).split(",")
            if pos[0] != "名詞" or (len(pos) > 1 and pos[1] in {"非自立", "代名詞", "数", "接尾"}):
                continue
            word = token.surface.strip()
            if 2 <= len(word) <= 12 and word not in _JA_STOP and not word.isdigit():
                counts[word] += 1
    return counts


def _keywords_en(items: list[str]) -> Counter:
    counts = Counter()
    for word in _LATIN_WORD_RE.findall("\n".join(items)):
        word = word.lower().strip("'’-")
        if len(word) >= 3 and word not in _EN_STOP:
            counts[word] += 1
    return counts


def _keyword_summary(bubbles: list[str]) -> dict:
    groups = {"zh": [], "ja": [], "en": []}
    for bubble in bubbles:
        if _KANA_RE.search(bubble):
            groups["ja"].append(bubble)
        elif _HAN_RE.search(bubble):
            groups["zh"].append(bubble)
        elif _LATIN_WORD_RE.search(bubble):
            groups["en"].append(bubble)
    counts = Counter()
    for language, items in groups.items():
        limit = KEYWORD_CHAR_LIMITS[language]
        total = sum(len(item) for item in items)
        stride = max(1, -(-total // limit)) if total > limit else 1
        counts.update({"zh": _keywords_zh, "ja": _keywords_ja, "en": _keywords_en}[language](items[::stride]))
        _yield()
    return {
        "keywords": [{"word": w, "count": c} for w, c in counts.most_common(15)],
        "languages": {k: sum(len(i) for i in v) for k, v in groups.items()},
    }


# ------------------------------------------------------------------ report

def _char_ref(char_id: str, catalog: dict) -> dict:
    info = catalog.get(char_id) if isinstance(catalog.get(char_id), dict) else {}
    name = str(info.get("remark") or info.get("name") or char_id)
    return {"id": char_id, "name": name, "avatar": info.get("avatar") or DEFAULT_AVATAR}


def _account_basics(user_id: int):
    settings = _read_json(os.path.join(_user_dir(user_id), "configs", "user_settings.json"), {})
    display, joined = None, None
    try:
        with closing(sqlite3.connect(USERS_DB, timeout=10)) as conn:
            row = conn.execute("SELECT display_name, created_at FROM users WHERE id = ?", (int(user_id),)).fetchone()
        if row:
            display, joined = row
    except sqlite3.Error:
        pass
    name = str(settings.get("current_user_name") or display or "").strip()
    return settings, name, joined


def build_report(user_id: int, year: int | None = None, *, now: datetime | None = None,
                 include_keywords: bool = True) -> dict:
    year = int(year or report_year())
    user_id = int(user_id)
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    settings, user_name, joined_raw = _account_basics(user_id)
    zone_name = get_user_timezone(settings)
    zone = get_zone(zone_name)
    clock = _Clock(zone, year)
    now_local = now_utc.astimezone(zone)
    year_start = date(year, 1, 1)
    year_end = date(year, 12, 31)
    through = min(now_local.date(), year_end)

    catalog = _read_json(os.path.join(_user_dir(user_id), "configs", "characters.json"), {})
    groups_catalog = _read_json(os.path.join(_user_dir(user_id), "configs", "groups.json"), {})

    private_counts = Counter()
    private_user_counts = Counter()
    private_days = defaultdict(set)
    month_totals = Counter()
    month_private = defaultdict(Counter)
    night_counts = Counter()
    morning_counts = Counter()
    reply_length = Counter()
    reply_count = Counter()
    day_totals = Counter()
    day_private = defaultdict(Counter)
    user_hours = [0] * 24
    user_days = set()
    user_chars = 0
    user_message_count = 0
    first_user = None  # (local dt, kind, id, content)
    latest_night = None  # (sort key, local dt, kind, id)
    first_ever = {}
    group_stats = {}
    group_speakers = Counter()
    group_pairs = Counter()
    group_user_messages = 0
    transfers_sent = defaultdict(lambda: [Decimal(0), 0])
    transfers_received = defaultdict(lambda: defaultdict(lambda: [Decimal(0), 0]))
    largest_received = {}
    tickled_by = Counter()
    user_tickled = Counter()
    self_tickles = 0
    stickers = Counter()
    images_sent = 0
    voice_sent = 0
    phrases = Counter()
    keyword_bubbles = []
    milestone_counts = Counter()

    def track_transfer(content, role, sender_id, local):
        for match in _TRANSFER_RE.finditer(content):
            if match["kind"] in _RETURNED_KINDS:
                continue
            parsed = _parse_amount(match["body"].split("|", 1)[0])
            if not parsed:
                continue
            currency, value = parsed
            if role == "user":
                slot = transfers_sent[currency]
            else:
                slot = transfers_received[sender_id][currency]
                best = largest_received.get(currency)
                if best is None or value > best[0]:
                    largest_received[currency] = (value, sender_id, local.date().isoformat())
            slot[0] += value
            slot[1] += 1

    def track_user_row(content, local, kind, target_id):
        nonlocal user_chars, user_message_count, first_user, latest_night, images_sent, voice_sent
        user_message_count += 1
        user_hours[local.hour] += 1
        user_days.add(local.date())
        if first_user is None or local < first_user[0]:
            first_user = (local, kind, target_id, content)
        key = ((local.hour - 5) % 24) * 60 + local.minute
        if latest_night is None or key > latest_night[0]:
            latest_night = (key, local, kind, target_id)
        if parse_voice_message_tag(content):
            voice_sent += 1
        if "[IMAGE]" in content or "[图片]" in content or "[画像]" in content:
            images_sent += 1
        stickers.update(path.strip() for path in _STICKER_RE.findall(content) if path.strip())
        cleaned = _clean_text(content)
        user_chars += len(re.sub(r"\s+", "", cleaned))
        for bubble in _bubbles(cleaned):
            keyword_bubbles.append(bubble)
            phrase = bubble.strip(_PHRASE_STRIP)
            if 1 <= len(phrase) <= 16 and not _ONLY_SYMBOLS_RE.match(phrase):
                phrases[phrase] += 1

    for kind, resource_id, info, db_path in _owned_chat_databases(user_id):
        if not os.path.isfile(db_path):
            continue
        try:
            with _connect_readonly(db_path) as conn:
                if not _table_exists(conn, "messages"):
                    continue
                rows = conn.execute(
                    "SELECT role, content, timestamp FROM messages "
                    "WHERE timestamp >= ? AND timestamp < ? ORDER BY id",
                    (clock.sql_low, clock.sql_high),
                ).fetchall()
                if kind == "chat":
                    first = conn.execute(
                        "SELECT MIN(timestamp) FROM messages WHERE role IN ('user', 'assistant')"
                    ).fetchone()[0]
                    first_ever[resource_id] = clock.local(first) if first else None
                    if _table_exists(conn, "milestones"):
                        for (day_text,) in conn.execute("SELECT day FROM milestones"):
                            if str(day_text).startswith(f"{year}-"):
                                milestone_counts[resource_id] += 1
        except sqlite3.Error:
            continue

        if kind == "chat":
            for role, content, stamp in rows:
                if role not in ("user", "assistant") or not isinstance(content, str):
                    continue
                local = clock.in_year(stamp)
                if local is None:
                    continue
                content = canonicalize_message_tags(content)
                day = local.date()
                private_counts[resource_id] += 1
                private_days[resource_id].add(day)
                month_totals[local.month] += 1
                month_private[local.month][resource_id] += 1
                day_totals[day] += 1
                day_private[day][resource_id] += 1
                if local.hour in NIGHT_HOURS:
                    night_counts[resource_id] += 1
                if local.hour in MORNING_HOURS:
                    morning_counts[resource_id] += 1
                track_transfer(content, role, resource_id, local)
                for target in _TICKLE_RE.findall(content):
                    if role == "user":
                        if target in ("", "assistant"):
                            user_tickled[resource_id] += 1
                        elif target in ("self", "user"):
                            self_tickles += 1
                    elif target == "user":
                        tickled_by[resource_id] += 1
                if role == "user":
                    private_user_counts[resource_id] += 1
                    track_user_row(content, local, "chat", resource_id)
                else:
                    reply_length[resource_id] += len(re.sub(r"\s+", "", _clean_text(content)))
                    reply_count[resource_id] += 1
        else:
            stats = {"messages": 0, "user_messages": 0}
            previous = None
            for role, content, stamp in rows:
                if not role or role == "system" or not isinstance(content, str):
                    previous = None
                    continue
                local = clock.in_year(stamp)
                if local is None:
                    continue
                content = canonicalize_message_tags(content)
                stats["messages"] += 1
                month_totals[local.month] += 1
                day_totals[local.date()] += 1
                track_transfer(content, role, role, local)
                for target in _TICKLE_RE.findall(content):
                    if role == "user":
                        if target in ("self", "user"):
                            self_tickles += 1
                        elif target:
                            user_tickled[target] += 1
                    elif target == "user":
                        tickled_by[role] += 1
                if role == "user":
                    stats["user_messages"] += 1
                    group_user_messages += 1
                    track_user_row(content, local, "group", resource_id)
                else:
                    group_speakers[role] += 1
                    if previous and previous != "user" and previous != role:
                        group_pairs[tuple(sorted((previous, role)))] += 1
                previous = role
            if stats["messages"]:
                group_stats[resource_id] = stats
        _yield()

    private_total = sum(private_counts.values())
    group_total = sum(s["messages"] for s in group_stats.values())
    all_total = private_total + group_total

    def ref(char_id):
        return _char_ref(char_id, catalog)

    top_characters = [
        {**ref(cid), "messages": count, "user_messages": private_user_counts[cid],
         "share": round(count / private_total, 4) if private_total else 0,
         "days": len(private_days[cid])}
        for cid, count in private_counts.most_common(5)
    ]

    months = []
    previous_top, changes = None, 0
    for month in range(1, 13):
        top = month_private[month].most_common(1)
        entry = {"month": month, "messages": month_totals[month], "top": None}
        if top:
            entry["top"] = {**ref(top[0][0]), "messages": top[0][1]}
            if previous_top is not None and previous_top != top[0][0]:
                changes += 1
            previous_top = top[0][0]
        months.append(entry)

    calendar = []
    cursor = year_start
    while cursor <= year_end:
        calendar.append(day_totals.get(cursor, 0))
        cursor += timedelta(days=1)
    busiest = None
    if day_totals:
        best_day, best_count = max(day_totals.items(), key=lambda item: (item[1], -item[0].toordinal()))
        top = day_private[best_day].most_common(1)
        busiest = {"date": best_day.isoformat(), "messages": best_count,
                   "top": {**ref(top[0][0]), "messages": top[0][1]} if top else None}

    streak = {"days": 0, "start": None, "end": None}
    run_start, run_len, prev_day = None, 0, None
    for day in sorted(user_days):
        if prev_day is not None and day - prev_day == timedelta(days=1):
            run_len += 1
        else:
            run_start, run_len = day, 1
        if run_len > streak["days"]:
            streak = {"days": run_len, "start": run_start.isoformat(), "end": day.isoformat()}
        prev_day = day

    def target_ref(kind, target_id):
        if kind == "chat":
            return {"kind": "chat", **ref(target_id)}
        info = groups_catalog.get(target_id) if isinstance(groups_catalog.get(target_id), dict) else {}
        return {"kind": "group", "id": target_id, "name": str(info.get("name") or target_id),
                "avatar": info.get("avatar") or DEFAULT_GROUP_AVATAR}

    first_message = None
    if first_user:
        local, kind, target_id, content = first_user
        cleaned = _excerpt(_clean_text(content), 40)
        first_message = {"date": local.date().isoformat(), "time": local.strftime("%H:%M"),
                         "target": target_ref(kind, target_id), "excerpt": cleaned or None}

    latest = None
    if latest_night:
        _, local, kind, target_id = latest_night
        latest = {"date": local.date().isoformat(), "time": local.strftime("%H:%M"),
                  "target": target_ref(kind, target_id)}

    met = set(private_counts) | {cid for cid in group_speakers if cid in catalog}
    new_this_year = sorted(
        cid for cid, first in first_ever.items()
        if first is not None and first.year == year and private_counts[cid]
    )
    first_meet = None
    if new_this_year:
        cid = min(new_this_year, key=lambda c: first_ever[c])
        first_meet = {**ref(cid), "date": first_ever[cid].date().isoformat()}

    awards = []
    if private_days:
        cid = max(private_days, key=lambda c: (len(private_days[c]), private_counts[c]))
        if len(private_days[cid]) >= 3:
            awards.append({"key": "days_together", **ref(cid), "value": len(private_days[cid])})
    reunion = None
    for cid, days in private_days.items():
        ordered = sorted(days)
        for before, after in zip(ordered, ordered[1:]):
            gap = (after - before).days
            if gap >= REUNION_MIN_GAP_DAYS and (reunion is None or gap > reunion[0]):
                reunion = (gap, cid, before, after)
    if reunion:
        gap, cid, before, after = reunion
        awards.append({"key": "reunion", **ref(cid), "value": gap,
                       "from": before.isoformat(), "to": after.isoformat()})
    for key, counter in (("night_owl", night_counts), ("morning", morning_counts)):
        if counter:
            cid, value = counter.most_common(1)[0]
            if value >= AWARD_MIN_MESSAGES:
                awards.append({"key": key, **ref(cid), "value": value})
    wordy = [(reply_length[c] / reply_count[c], c) for c in reply_count if reply_count[c] >= WORDY_MIN_REPLIES]
    if wordy:
        average, cid = max(wordy)
        awards.append({"key": "wordy", **ref(cid), "value": round(average, 1)})

    groups = None
    if group_stats:
        gid, stats = max(group_stats.items(), key=lambda item: item[1]["messages"])
        info = groups_catalog.get(gid) if isinstance(groups_catalog.get(gid), dict) else {}
        pair = group_pairs.most_common(1)
        chatter = group_speakers.most_common(1)
        groups = {
            "active_groups": len(group_stats),
            "messages": group_total,
            "user_messages": group_user_messages,
            "top_group": {"id": gid, "name": str(info.get("name") or gid),
                          "avatar": info.get("avatar") or DEFAULT_GROUP_AVATAR, **stats},
            "chatterbox": {**ref(chatter[0][0]), "messages": chatter[0][1]} if chatter else None,
            "best_pair": {"members": [ref(pair[0][0][0]), ref(pair[0][0][1])], "exchanges": pair[0][1]}
            if pair else None,
        }

    calls = _call_stats(user_id, clock, ref)
    moments = _moment_stats(user_id, clock, ref)

    received_rows = []
    for sender, per_currency in transfers_received.items():
        count = sum(slot[1] for slot in per_currency.values())
        received_rows.append((count, sender, per_currency))
    received_rows.sort(key=lambda row: (-row[0], row[1]))
    received_totals = defaultdict(lambda: [Decimal(0), 0])
    for _, _, per_currency in received_rows:
        for currency, (amount, count) in per_currency.items():
            received_totals[currency][0] += amount
            received_totals[currency][1] += count

    def currency_rows(mapping):
        return [{"currency": currency, "amount": _decimal_text(amount), "count": count}
                for currency, (amount, count) in sorted(mapping.items(), key=lambda item: -item[1][1])]

    transfers = None
    if received_rows or transfers_sent:
        generous = None
        if received_rows:
            count, sender, per_currency = received_rows[0]
            generous = {**ref(sender), "count": count, "totals": currency_rows(per_currency)}
        transfers = {
            "most_generous": generous,
            "received": [
                {**row, "largest": {"amount": _decimal_text(largest_received[row["currency"]][0]),
                                    "from": ref(largest_received[row["currency"]][1]),
                                    "date": largest_received[row["currency"]][2]}}
                for row in currency_rows(received_totals)
            ],
            "sent": currency_rows(transfers_sent),
        }

    top_sticker = stickers.most_common(1)
    top_phrases = [{"text": text, "count": count} for text, count in phrases.most_common(3) if count >= 3]
    words = {
        "phrases": top_phrases,
        "sticker": {"path": top_sticker[0][0], "count": top_sticker[0][1]} if top_sticker else None,
        "keywords": None,
        "user_characters": user_chars,
    }
    if include_keywords:
        words.update(_keyword_summary(keyword_bubbles))

    joined = None
    if joined_raw:
        joined_dt = parse_beijing_timestamp(str(joined_raw)[:19])
        if joined_dt is not None:
            joined_day = joined_dt.astimezone(zone).date()
            joined = {"date": joined_day.isoformat(),
                      "days": max(1, (through - joined_day).days + 1) if joined_day <= through else 0}

    milestones_total = sum(milestone_counts.values())
    report = {
        "meta": {
            "version": REPORT_VERSION,
            "year": year,
            "generated_at": now_utc.isoformat(timespec="seconds"),
            "data_through": now_local.isoformat(timespec="minutes") if now_local.year == year else f"{year}-12-31T23:59",
            "timezone": zone_name,
            "final": now_utc >= final_after(year),
            "keywords_ready": include_keywords,
        },
        "user": {"name": user_name or None, "joined": joined},
        "overview": {
            "messages": all_total,
            "user_messages": user_message_count,
            "private_messages": private_total,
            "group_messages": group_total,
            "characters_met": len(met),
            "characters_new": len(new_this_year),
            "active_days": len(user_days),
            "longest_streak": streak,
            "first_message": first_message,
            "first_meet": first_meet,
        },
        "top_characters": top_characters,
        "months": {"items": months, "champion_changes": changes},
        "awards": awards,
        "time": {
            "user_hours": user_hours,
            "peak_hour": max(range(24), key=lambda h: user_hours[h]) if user_message_count else None,
            "calendar": calendar,
            "busiest_day": busiest,
            "latest_night": latest,
        },
        "words": words,
        "transfers": transfers,
        "interactions": {
            "calls": calls,
            "voice_messages_sent": voice_sent,
            "images_sent": images_sent,
            "tickled_by": {**ref(tickled_by.most_common(1)[0][0]), "count": tickled_by.most_common(1)[0][1]}
            if tickled_by else None,
            "user_tickled": {**ref(user_tickled.most_common(1)[0][0]), "count": user_tickled.most_common(1)[0][1]}
            if user_tickled else None,
            "tickles_received": sum(tickled_by.values()),
            "tickles_sent": sum(user_tickled.values()),
            "self_tickles": self_tickles,
        },
        "groups": groups,
        "moments": moments,
        "milestones": {"total": milestones_total,
                       "top": {**ref(milestone_counts.most_common(1)[0][0]),
                               "count": milestone_counts.most_common(1)[0][1]} if milestone_counts else None},
    }
    report["persona"] = _persona(report, catalog)
    return report


def _call_stats(user_id: int, clock: _Clock, ref) -> dict | None:
    path = os.path.join(_user_dir(user_id), "voice_calls", "calls.db")
    if not os.path.isfile(path):
        return None
    try:
        with _connect_readonly(path) as conn:
            if not _table_exists(conn, "voice_calls"):
                return None
            rows = conn.execute(
                "SELECT char_id, initiator, created_at, answered_at, ended_at FROM voice_calls"
            ).fetchall()
    except sqlite3.Error:
        return None
    total = connected = seconds_total = by_user = 0
    per_char = defaultdict(lambda: [0, 0])
    longest = None
    for char_id, initiator, created, answered, ended in rows:
        local = clock.in_year(created)
        if local is None:
            continue
        total += 1
        by_user += initiator == "user"
        start, finish = clock.local(answered), clock.local(ended)
        if start is None:
            continue
        connected += 1
        seconds = max(0, int((finish - start).total_seconds())) if finish else 0
        seconds_total += seconds
        per_char[char_id][0] += 1
        per_char[char_id][1] += seconds
        if longest is None or seconds > longest[0]:
            longest = (seconds, char_id, local.date().isoformat())
    if not total:
        return None
    top = max(per_char.items(), key=lambda item: (item[1][0], item[1][1])) if per_char else None
    return {
        "total": total,
        "connected": connected,
        "seconds": seconds_total,
        "user_initiated": by_user,
        "character_initiated": total - by_user,
        "top": {**ref(top[0]), "count": top[1][0], "seconds": top[1][1]} if top else None,
        "longest": {**ref(longest[1]), "seconds": longest[0], "date": longest[2]} if longest else None,
    }


def _moment_stats(user_id: int, clock: _Clock, ref) -> dict | None:
    posts = _read_json(os.path.join(_user_dir(user_id), "configs", "moments_data.json"), [])
    user_posts = char_posts = likes_on_user = blocked = user_comments = 0
    posters, likers_of_user, commenters = Counter(), Counter(), Counter()
    popular = None
    for post in posts:
        if not isinstance(post, dict):
            continue
        local = clock.in_year(post.get("timestamp"))
        if local is None:
            continue
        author = str(post.get("char_id") or "")
        likers = [l for l in post.get("likers") or [] if isinstance(l, dict)]
        comments = [c for c in post.get("comments") or [] if isinstance(c, dict)]
        if author == "user":
            user_posts += 1
            likes_on_user += len(likers)
            likers_of_user.update(str(l.get("liker_id")) for l in likers if l.get("liker_id") not in (None, "user"))
            blocked += bool(post.get("blocked_character_ids"))
        elif author:
            char_posts += 1
            posters[author] += 1
        for comment in comments:
            commenter = comment.get("commenter_id")
            if commenter == "user":
                user_comments += 1
            elif commenter:
                commenters[str(commenter)] += 1
        score = len(likers) + len(comments)
        if score and (popular is None or score > popular[0]):
            popular = (score, author, post, local, len(likers), len(comments))
    if not (user_posts or char_posts):
        return None

    def top(counter, key="count"):
        if not counter:
            return None
        cid, count = counter.most_common(1)[0]
        return {**ref(cid), key: count}

    popular_post = None
    if popular:
        _, author, post, local, likes, comments = popular
        popular_post = {
            "author": {"id": "user", "name": None, "avatar": None} if author == "user" else ref(author),
            "excerpt": _excerpt(_clean_text(str(post.get("content") or "")), 80),
            "date": local.date().isoformat(), "likes": likes, "comments": comments,
        }
    return {
        "user_posts": user_posts,
        "character_posts": char_posts,
        "likes_on_user_posts": likes_on_user,
        "user_comments": user_comments,
        "posts_with_hidden_characters": blocked,
        "top_poster": top(posters),
        "top_liker": top(likers_of_user),
        "top_commenter": top(commenters),
        "popular_post": popular_post,
    }


def _persona(report: dict, catalog: dict) -> dict:
    """Rule-based yearly type: the rule exceeding its threshold the most wins."""
    overview = report["overview"]
    user_total = overview["user_messages"]
    hours = report["time"]["user_hours"]
    calls = report["interactions"]["calls"] or {}
    moments = report["moments"] or {}
    top = report["top_characters"][0] if report["top_characters"] else None
    zones = {get_character_timezone(info) for cid, info in catalog.items()
             if isinstance(info, dict) and any(t["id"] == cid for t in report["top_characters"])}
    scores = {
        "devoted": (top["share"] / 0.6) if top and overview["private_messages"] >= 200 else 0,
        "collector": overview["characters_met"] / 8,
        "night": (sum(hours[h] for h in NIGHT_HOURS) / user_total / 0.35) if user_total >= 100 else 0,
        "early_bird": (sum(hours[h] for h in MORNING_HOURS) / user_total / 0.3) if user_total >= 100 else 0,
        "caller": max(calls.get("connected", 0) / 10, calls.get("seconds", 0) / 7200),
        "social": (overview["group_messages"] / overview["messages"] / 0.4) if overview["messages"] >= 200 else 0,
        "moments": (moments.get("user_posts", 0) + moments.get("user_comments", 0)) / 30,
        "time_traveler": len(zones) / 3,
        "memory_keeper": report["milestones"]["total"] / 20,
    }
    qualified = sorted((k for k, v in scores.items() if v >= 1), key=lambda k: -scores[k])
    key = qualified[0] if qualified else ("everyday" if user_total else "newcomer")
    return {"key": key, "also": qualified[1:3]}


# ------------------------------------------------------------- cache & jobs

def load_report(user_id: int, year: int | None = None) -> dict | None:
    year = int(year or report_year())
    data = _read_json(cache_path(user_id, year), {})
    if data.get("meta", {}).get("version") != REPORT_VERSION:
        return None
    return data


def refresh_report(user_id: int, year: int | None = None, *, now: datetime | None = None,
                   include_keywords: bool = True) -> dict:
    report = build_report(user_id, year, now=now, include_keywords=include_keywords)
    atomic_write_json(cache_path(user_id, report["meta"]["year"]), report)
    return report


def _year_started(year: int, now_utc: datetime) -> bool:
    return now_utc >= datetime(year, 1, 1, tzinfo=timezone.utc) - timedelta(hours=14)


def _refresh_accounts(user_ids, now_utc: datetime, label: str) -> dict:
    from core.context import clear_background_user, set_background_user

    year = report_year()
    summary = {"refreshed": 0, "skipped": 0, "failed": 0}
    for user_id in user_ids:
        cached = load_report(user_id, year)
        if cached and cached["meta"].get("final"):
            summary["skipped"] += 1
            continue
        try:
            set_background_user(user_id)
            refresh_report(user_id, year, now=now_utc)
            summary["refreshed"] += 1
        except Exception as exc:  # One account must not stop the others.
            summary["failed"] += 1
            print(f"[Annual Report] user {user_id} failed: {type(exc).__name__}")
        finally:
            clear_background_user()
    print(f"[Annual Report] {label} {year}: {summary}")
    return summary


def run_nightly_refresh(*, now: datetime | None = None) -> dict:
    """Scheduler job: recompute each account; stop once a final report exists."""
    from core.context import list_all_user_ids

    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if not _year_started(report_year(), now_utc):
        return {"refreshed": 0, "skipped": 0, "failed": 0}
    return _refresh_accounts(list_all_user_ids(), now_utc, "nightly")


def run_preview_refresh(*, now: datetime | None = None) -> dict:
    """Task process start: compute the preview accounts at once (see preview_user_ids).
    Accounts that do not exist are left alone, so no folder is created for them."""
    from core.context import list_all_user_ids

    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if not _year_started(report_year(), now_utc):
        return {"refreshed": 0, "skipped": 0, "failed": 0}
    existing = set(list_all_user_ids())
    return _refresh_accounts([uid for uid in preview_user_ids() if uid in existing], now_utc, "preview")
