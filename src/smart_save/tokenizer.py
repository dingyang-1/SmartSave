from __future__ import annotations

import re
import unicodedata
from pathlib import Path

_INVALID = re.compile(r"[\\/:\x00]")
_GENERIC = (
    re.compile(r"^(img|dsc|scan)[_-]?\d*$", re.IGNORECASE),
    re.compile(r"^screenshot([_-].*)?$", re.IGNORECASE),
    re.compile(r"^(新建|未命名|新建文档|文档)([_-]?\d+)?"),
    re.compile(r"^document(?:[_ -]?\d+)?$", re.IGNORECASE),
    re.compile(r"^\d+$"),
    re.compile(r"^[0-9a-f]{8}-[0-9a-f-]{27,}$", re.IGNORECASE),
)
_WEAK = {"final", "copy", "document", "notes", "untitled", "new", "file"}


def normalize_filename(name: str) -> str:
    return unicodedata.normalize("NFKC", name).strip()


def is_safe_filename(name: str) -> bool:
    value = normalize_filename(name)
    if not value or value in {".", ".."} or "\x00" in value:
        return False
    if any(char in value for char in "\\/:"):
        return False
    value = Path(value).name
    stem = Path(value).stem.upper()
    return stem not in {"CON", "PRN", "AUX", "NUL"} and not re.match(r"^(COM[1-9]|LPT[1-9])$", stem)


def is_generic_name(name: str) -> bool:
    stem = Path(normalize_filename(name)).stem.casefold()
    return not stem or any(pattern.fullmatch(stem) for pattern in _GENERIC)


def tokenize(name: str) -> tuple[str, ...]:
    value = Path(normalize_filename(name)).stem
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    value = re.sub(r"[_\-.()\[\]]+", " ", value)
    value = value.casefold()
    raw = re.findall(r"[A-Za-z0-9\u3400-\u9fff]+", value, flags=re.UNICODE)
    result: list[str] = []
    for token in raw:
        if token.isdecimal() or re.fullmatch(r"q[1-4]|v\d+", token, re.IGNORECASE) or token in _WEAK:
            continue
        result.append(token)
        if any("\u3400" <= char <= "\u9fff" for char in token) and len(token) > 1:
            result.extend(token[i : i + 2] for i in range(len(token) - 1))
    return tuple(dict.fromkeys(result))


def extension(name: str) -> str:
    return Path(normalize_filename(name)).suffix.casefold().lstrip(".")
