"""Ephemeral browser observations. Never pass page data to history retrieval."""
import base64
import binascii
import re
from io import BytesIO

from PIL import Image


def image_block(encoded):
    if not isinstance(encoded, str) or not 0 < len(encoded) <= 682668:
        return None
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > 512000:
            return None
        with Image.open(BytesIO(raw), formats=['JPEG']) as image:
            if image.width > 1280 or image.height > 800:
                return None
            image.load()
    except (ValueError, OSError, binascii.Error, Image.DecompressionBombError):
        return None
    return {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + encoded}}


def observe(messages, data, mode, model, send):
    """Only retry rejected image requests. No action or conversation write on retry."""
    text = data['message']
    known_text = re.search(r'(?:^|/)(?:deepseek-(?:chat|reasoner|v3|r1)|gpt-3\.5|text-only)', model or '', re.I)
    disabled = mode == 'text' or bool(known_text)
    image = None if disabled else image_block(data.get('screenshot'))
    current = messages[-1]
    if image:
        current['content'] = [{'type': 'text', 'text': text}, image]
        reply = send(messages)
        if getattr(reply, 'status_code', 0) not in (400, 413, 415, 422):
            return reply, False
        disabled = True
    hint = 'No image available. Do not claim visual observations.'
    if disabled or data.get('attempted'):
        hint += ' Do not request screenshots this step.'
    if disabled:
        text = '\n'.join(line for line in text.splitlines() if '[SCREENSHOT]' not in line)
    current['content'] = text + '\n' + hint
    return send(messages), disabled


def conversation_text(reply):
    # Keep questions and prose. Do not persist agent tags, URLs typed into
    # controls, reflected snapshots or commands from other Saki tools.
    reply = re.sub(r'\[WEB_(?:CRUISE|SNAPSHOT|HISTORY)\b.*', '', reply, flags=re.I | re.S)
    reply = re.sub(r'data:image/[^;]+;base64,\S+', '', reply, flags=re.I)
    from core.message_tags import canonicalize_message_tags
    reply = canonicalize_message_tags(reply)
    reply = re.sub(r'\[ASK:\s*([^\]]+)\]', r' / [ASK:\1]', reply, flags=re.I)
    reply = re.sub(r'/\s*/\s*(?=\[ASK:)', '/ ', reply)
    reply = re.sub(r'\[(?:CLICK_REF|CLICK|TYPE|GOTO):.*', '', reply, flags=re.I | re.S)
    reply = re.sub(r'\[(?:BACK|FINISH|WAIT|SCREENSHOT)\]', '', reply, flags=re.I)
    return re.sub(r'\[/?(?!(?:STICKER\]|ASK:))[A-Z_]+(?:[: ][^\]]*)?\]', '', reply).strip(' \n\r\t/')
