from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path


def canonical(path: Path) -> Path:
    return path.expanduser().resolve(strict=False)


def is_within(root: Path, candidate: Path) -> bool:
    try:
        canonical(candidate).relative_to(canonical(root))
        return True
    except ValueError:
        return False


def has_reparse_point(path: Path) -> bool:
    try:
        return path.is_symlink() or bool(getattr(path.stat(), "st_file_attributes", 0) & 0x400)
    except OSError:
        return True


def safe_directory(root: Path, relative: str) -> Path:
    if not relative or relative in {".", ".."} or any(part in {"", ".", ".."} for part in Path(relative).parts):
        raise ValueError("unsafe relative directory")
    if Path(relative).is_absolute() or any(char in relative for char in "\x00\r\n"):
        raise ValueError("unsafe relative directory")
    candidate = canonical(root / relative)
    if not is_within(root, candidate):
        raise ValueError("directory escapes grant")
    return candidate


def validate_grant(root: Path) -> Path:
    root = canonical(root)
    if not root.exists() or not root.is_dir() or has_reparse_point(root):
        raise ValueError("grant must be a real directory")
    return root


def iter_safe_directories(root: Path, limit: int = 20_000) -> Iterable[Path]:
    root = validate_grant(root)
    stack = [root]
    seen = 0
    while stack and seen < limit:
        current = stack.pop()
        yield current
        seen += 1
        try:
            entries = list(current.iterdir())
        except OSError:
            continue
        for child in entries:
            if child.name.startswith(".") or child.name.lower() in {"appdata", "node_modules", "$recycle.bin"}:
                continue
            try:
                if child.is_dir() and not has_reparse_point(child) and is_within(root, child):
                    stack.append(child)
            except OSError:
                continue
