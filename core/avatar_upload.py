"""Shared decoding for profile and character avatars."""
import io

from flask import jsonify, request
from PIL import Image, ImageOps


def read_avatar():
    """Return (image, error response). Only missing bytes permit a second POST."""
    if request.mimetype == "application/octet-stream":
        stream = io.BytesIO(request.get_data(cache=False))
    else:
        part = request.files.get("file")
        stream = part.stream if part is not None else None

    if stream is None or not stream.read(1):
        return None, (jsonify(code="avatar_missing", error="未收到头像图片，请重新选择后上传。"), 400)
    stream.seek(0)
    try:
        with Image.open(stream) as source:
            mode = "RGBA" if source.mode in ("RGBA", "LA", "P") else "RGB"
            return ImageOps.exif_transpose(source).convert(mode), None
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None, (jsonify(code="avatar_invalid", error="无法读取头像，请换用 PNG 或 JPEG 图片。"), 400)
