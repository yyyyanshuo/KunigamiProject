"""Deployment setting for the read-only long-term memory archive."""

import os
from datetime import date


def long_memory_frozen_since():
    value = os.getenv("SAKI_LONG_MEMORY_FROZEN_SINCE", "").strip()
    if not value:
        return None
    try:
        parsed = date.fromisoformat(value).isoformat()
    except ValueError:
        return None
    return parsed if parsed == value else None
