import json
from functools import lru_cache
from pathlib import Path

from django.conf import settings


def parse_words(raw: object) -> list[str]:
    """Accept either ``{"words": [...]}`` or a bare list. Dedupes, lower-cases."""
    items = raw.get("words", []) if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise ValueError("Word file must contain a list of words.")
    seen: dict[str, None] = {}
    for item in items:
        if isinstance(item, str) and item.strip():
            seen[" ".join(item.strip().lower().split())] = None
    return list(seen)


@lru_cache(maxsize=1)
def load_words() -> list[str]:
    path = Path(settings.WORDS_FILE)
    with path.open(encoding="utf-8") as fh:
        words = parse_words(json.load(fh))
    if len(words) < 3:
        raise ValueError(f"{path} must contain at least 3 words.")
    return words
