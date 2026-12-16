"""Shared test fixtures (idea.MD §9).

All tests use tmp_path fixtures — no real Steam paths are touched.
"""

from __future__ import annotations

from pathlib import Path
from typing import Tuple


def make_library(tmp_path: Path, name: str, *, with_steamapps=True, with_compat=True, builds=()) -> Path:
    """Create a fake Steam library under tmp_path.

    Builds the tree:
        tmp_path/name/steamapps[/compatdata/2694490/pfx/.../BuildPlanner]
        (and touch each filename in `builds` inside BuildPlanner)

    Returns the library root path.
    """
    root = tmp_path / name
    if not with_steamapps:
        root.mkdir(parents=True, exist_ok=True)
        return root

    steamapps = root / "steamapps"
    steamapps.mkdir(parents=True, exist_ok=True)

    if with_compat:
        compat = steamapps / "compatdata" / "2694490"
        compat.mkdir(parents=True, exist_ok=True)

        # Build the full BuildPlanner chain (§2 exact spelling).
        buildplanner = (
            compat
            / "pfx"
            / "drive_c"
            / "users"
            / "steamuser"
            / "Documents"
            / "My Games"
            / "Path of Exile 2"
            / "BuildPlanner"
        )
        buildplanner.mkdir(parents=True, exist_ok=True)

        for fname in builds:
            (buildplanner / fname).touch()

    return root


def write_vdf(tmp_path: Path, *roots: str) -> Path:
    """Write a realistic libraryfolders.vdf with the given root paths.

    Returns the VDF file path.
    """
    vdf = tmp_path / "libraryfolders.vdf"
    lines = ['"libraryfolders"', '{']
    for idx, root in enumerate(roots):
        lines.append(f'\t"{idx}"')
        lines.append("\t{")
        lines.append(f'\t\t"path"\t\t"{root}"')
        lines.append('\t\t"label"\t\t""')
        lines.append('\t\t"apps"')
        lines.append("\t\t{")
        lines.append('\t\t\t"2694490"\t\t"154324659966"')
        lines.append("\t\t}")
        lines.append("\t}")
    lines.append("}")
    vdf.write_text("\n".join(lines), encoding="utf-8")
    return vdf