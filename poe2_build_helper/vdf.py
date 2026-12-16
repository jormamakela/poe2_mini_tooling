"""VDF parsing for Steam's libraryfolders.vdf.

Targeted, line-based extraction of ``"path"`` values only — this is NOT a
general-purpose VDF parser (idea.MD §3.2).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List


class VdfError(Exception):
    """Raised when the VDF file cannot be read."""


def _unescape(value: str) -> str:
    """Apply VDF backslash unescaping: ``\\\\`` -> ``\\``.

    Only ``\\`` pairs are unescaped; ``\\ `` (backslash-space) is not a
    Steam convention inside VDF values (idea.MD §3.1).
    """
    return value.replace("\\\\", "\\")


def parse_library_paths(vdf_path: Path) -> List[str]:
    """Extract every library root path from a libraryfolders.vdf file.

    Args:
        vdf_path: Path to ``libraryfolders.vdf``.

    Returns:
        Deduplicated library root paths, in file order (may be empty).

    Raises:
        VdfError: if the file is unreadable.
    """
    vdf_path = Path(vdf_path)
    try:
        text = vdf_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise VdfError(f"Cannot read VDF file {vdf_path}: {exc}") from exc

    results: List[str] = []
    seen = set()

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line.startswith('"'):
            continue

        # Split key from value on the first whitespace run; the value may
        # contain spaces, so take the whole remainder of the line.
        parts = re.split(r"\s+", line, maxsplit=1)
        if not parts or parts[0] != '"path"':
            continue

        if len(parts) < 2:
            continue  # key without a value — nothing to extract

        value = parts[1].strip()
        # Remove exactly one leading and one trailing double quote if present.
        if value.startswith('"'):
            value = value[1:]
        if value.endswith('"'):
            value = value[:-1]
        value = _unescape(value)

        if value and value not in seen:
            seen.add(value)
            results.append(value)

    return results