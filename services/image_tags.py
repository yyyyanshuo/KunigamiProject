"""Helpers for Kunigami's ``[图片](path)(description)`` message tags.

Both fields use balanced parentheses.  A slash inside a complete image tag is
data, not a chat-bubble separator.
"""

from dataclasses import dataclass
import json
import re
from typing import Iterator, Optional


IMAGE_TAG_PREFIX = "[IMAGE]"
IMAGE_TAG_PREFIXES = (IMAGE_TAG_PREFIX, "[图片]", "[画像]")
_VOICE_PREFIX = re.compile(r"\[(voice|voice_message|voice_call)\]", re.I)
_TRANSFER_OR_VIDEO = re.compile(
    r"\[(?:TRANSFER(?:_ACCEPT(?:ED)?|_RETURN(?:ED)?)?|VIDEO|转账|领取转账|退回转账|已领取转账|已退回转账|视频|ビデオ)(?:[:：（(][^\]\r\n]+)?\]"
)
_STANDALONE = re.compile(
    r"\[(?:VIDEO_CALL|视频通话|ビデオ通話|Video Call|READ_RECEIPT|已读不回|既読スルー|Read Receipt"
    r"|UNANSWERED|未回复|未返信|Unanswered|tickle(?:_user)?|recall)\]"
)
_PAYLOAD_TAG = re.compile(r"\[(STICKER|Sticker|表情|絵文字|MUSIC|Music|音乐|音楽|FILE|File|文件|ファイル|LINK|Link|链接|リンク)\]")
_STICKER_PATH = re.compile(r"(?:official:[^:/\[\]\r\n]+:|user::?)[^/\[\]\r\n]+?\.(?:png|jpe?g|gif|webp)", re.I)
_FILE_NAME = re.compile(r"[^/\[\]\r\n]+?\.[a-z0-9]{1,10}(?![a-z0-9.])", re.I | re.ASCII)
_URL = re.compile(r"https?://[^\s<>\[\]]+", re.I)
_HTML_TAG = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(?:\s+[^<>]*?)?\s*/?>")
_OPAQUE_BLOCK = re.compile(r"\[(HTML|FORUM|CHATLOG|THOUGHTS)(?::[^\]\r\n]*)?\][\s\S]*?\[/\1\]", re.I)
_IMAGE_DIRECTIVE = re.compile(r"[\[【](?:GENERATE_IMAGE|SEARCH_IMG)[^\]】]*[\]】]", re.I)
_MUSIC_SHARE_PREFIX = "[MUSIC_SHARE:"
_JSON = json.JSONDecoder()


@dataclass(frozen=True)
class ImageTag:
    start: int
    end: int
    path: str
    description: str
    raw: str


def _parse_parenthesized(text: str, start: int):
    if start >= len(text) or text[start] != "(":
        return None
    depth = 1
    value_start = start + 1
    index = value_start
    while index < len(text):
        char = text[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[value_start:index], index + 1
        index += 1
    return None


def parse_image_tag_at(text: str, start: int = 0) -> Optional[ImageTag]:
    """Parse one complete image tag beginning exactly at *start*."""
    prefix = next((p for p in IMAGE_TAG_PREFIXES if text.startswith(p, start)), None)
    if prefix is None:
        return None
    cursor = start + len(prefix)
    path_group = _parse_parenthesized(text, cursor)
    if not path_group:
        return None
    path, cursor = path_group
    description_group = _parse_parenthesized(text, cursor)
    if not description_group:
        return None
    description, end = description_group
    return ImageTag(start, end, path, description, text[start:end])


def iter_image_tags(text: str) -> Iterator[ImageTag]:
    """Yield complete image tags while leaving malformed text untouched."""
    source = str(text or "")
    cursor = 0
    while cursor < len(source):
        starts = [source.find(p, cursor) for p in IMAGE_TAG_PREFIXES]
        start = min((n for n in starts if n >= 0), default=-1)
        if start < 0:
            return
        tag = parse_image_tag_at(source, start)
        if tag:
            yield tag
            cursor = tag.end
        else:
            cursor = start + 1


def _special_message_end(source, start, sticker_descriptions):
    image = parse_image_tag_at(source, start)
    if image:
        return image.end
    voice = _VOICE_PREFIX.match(source, start)
    if voice:
        field = _parse_parenthesized(source, voice.end())
        if field and voice[1].lower() != "voice_call":
            field = _parse_parenthesized(source, field[1])
        return field[1] if field else None
    if source.startswith(_MUSIC_SHARE_PREFIX, start):
        try:
            payload, end = _JSON.raw_decode(source, start + len(_MUSIC_SHARE_PREFIX))
        except ValueError:
            return None
        return end + 1 if isinstance(payload, dict) and source.startswith("]", end) else None
    bounded = _TRANSFER_OR_VIDEO.match(source, start) or _STANDALONE.match(source, start)
    if bounded:
        return bounded.end()
    tag = _PAYLOAD_TAG.match(source, start)
    if not tag:
        return None
    payload = tag.end()
    while payload < len(source) and source[payload] in " \t":
        payload += 1
    if tag[1] in ("STICKER", "Sticker", "表情", "絵文字"):
        path = _STICKER_PATH.match(source, payload)
        if path:
            return path.end()
        for description in sticker_descriptions:
            if source.startswith(description, payload):
                return payload + len(description)
    if tag[1] in ("FILE", "File", "文件", "ファイル"):
        filename = _FILE_NAME.match(source, payload)
        if filename:
            end = filename.end()
            field = _parse_parenthesized(source, end)
            if field:
                return field[1]
            full_width = re.match(r"（[^）\r\n]*）", source[end:])
            return end + len(full_width[0]) if full_width else end
    # Free-form names without a closing delimiter can end at punctuation,
    # a newline, the next tag, or an explicit separator. URLs are kept whole.
    end = payload
    while end < len(source) and source[end] not in "/[\r\n，。！？；!?":
        url = _URL.match(source, end)
        end = url.end() if url else end + 1
    return end if source[payload:end].strip() else None


def split_message_bubbles(text: str, *, sticker_descriptions=()) -> list[str]:
    """Split at explicit slashes and complete special-message boundaries."""
    source = str(text or "")
    descriptions = sorted(filter(None, sticker_descriptions), key=len, reverse=True)
    parts = []
    part_start = 0
    cursor = 0
    while cursor < len(source):
        opaque = (_OPAQUE_BLOCK.match(source, cursor) or _IMAGE_DIRECTIVE.match(source, cursor)
                  or _HTML_TAG.match(source, cursor) or _URL.match(source, cursor))
        if opaque:
            cursor = opaque.end()
            continue
        special_end = _special_message_end(source, cursor, descriptions) if source[cursor] == "[" else None
        if special_end or source[cursor] == "/":
            part = source[part_start:cursor].strip()
            if part:
                parts.append(part)
            if special_end:
                parts.append(source[cursor:special_end].strip())
            cursor = part_start = special_end or cursor + 1
        else:
            cursor += 1
    part = source[part_start:].strip()
    if part:
        parts.append(part)
    return parts


def join_message_bubbles(parts):
    # A separator immediately after a URL would look like a URL path slash.
    return "/".join(part + " " if index < len(parts) - 1 and any(
        match.end() == len(part) for match in _URL.finditer(part)
    ) else part for index, part in enumerate(parts))


def strip_image_tags(text: str) -> str:
    """Remove complete image tags using balanced-parenthesis parsing."""
    source = str(text or "")
    chunks = []
    cursor = 0
    for tag in iter_image_tags(source):
        chunks.append(source[cursor:tag.start])
        cursor = tag.end
    chunks.append(source[cursor:])
    return "".join(chunks)


def normalize_vision_prompt(value):
    """Validate optional instructions for this image's recognition request."""
    if value is None:
        return ""
    if not isinstance(value, str) or len(value.strip()) > 2000:
        raise ValueError("总结要求不得超过2000字")
    return value.strip()


def normalize_image_description(value: str, max_length: Optional[int] = 4000) -> str:
    """Keep paired parentheses and neutralize only unmatched delimiters."""
    description = str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not description:
        raise ValueError("图片描述不能为空")
    if max_length is not None and len(description) > max_length:
        raise ValueError(f"图片描述不得超过{max_length}字")

    stack = []
    paired = set()
    for index, char in enumerate(description):
        if char == "(":
            stack.append(index)
        elif char == ")" and stack:
            opening = stack.pop()
            paired.add(opening)
            paired.add(index)

    chars = list(description)
    for index, char in enumerate(chars):
        if index in paired:
            continue
        if char == "(":
            chars[index] = "（"
        elif char == ")":
            chars[index] = "）"
    return "".join(chars)


def build_image_tag(path: str, description: str) -> str:
    """Build a parseable image tag without rewriting balanced parentheses."""
    return f"{IMAGE_TAG_PREFIX}({str(path or '').strip()})({normalize_image_description(description, max_length=None)})"


def protect_image_tags(text: str, placeholder_prefix: str = "__IMG_"):
    """Replace tags with placeholders and return ``(text, raw_tags)``."""
    source = str(text or "")
    tags = list(iter_image_tags(source))
    if not tags:
        return source, []
    chunks = []
    cursor = 0
    raw_tags = []
    for index, tag in enumerate(tags):
        chunks.append(source[cursor:tag.start])
        chunks.append(f"{placeholder_prefix}{index}__")
        raw_tags.append(tag.raw)
        cursor = tag.end
    chunks.append(source[cursor:])
    return "".join(chunks), raw_tags
