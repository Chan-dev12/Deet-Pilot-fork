"""HTTP helpers shared by the v1 routers."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal
from urllib.parse import quote

_UNSAFE_ASCII = re.compile(r'[^A-Za-z0-9 !#$&+,.;=@^_`{}~()\[\]-]')


def _ascii_fallback(filename: str) -> str:
    """A plain-ASCII stand-in for clients that ignore ``filename*``: accents are stripped
    ("é" -> "e") and anything else outside the safe set becomes "_"."""
    decomposed = unicodedata.normalize("NFKD", filename)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _UNSAFE_ASCII.sub("_", stripped).strip() or "download"


def content_disposition(kind: Literal["attachment", "inline"], filename: str) -> str:
    """A Content-Disposition value that is valid for any file name (RFC 6266 / RFC 5987).

    HTTP header values must be Latin-1, so a name such as "P–101.xlsx" (en dash) cannot go in
    ``filename="..."`` as is. The header carries an ASCII fallback plus the exact UTF-8 name in
    ``filename*``, which browsers prefer."""
    name = filename.replace("\\", "/").split("/")[-1] or "download"
    fallback = _ascii_fallback(name)
    value = f'{kind}; filename="{fallback}"'
    if fallback != name:
        value += f"; filename*=UTF-8''{quote(name, safe='')}"
    return value
