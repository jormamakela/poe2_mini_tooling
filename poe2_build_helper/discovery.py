"""Library target discovery and .build file scanning.

A *library target* is a Steam library root whose
``<root>/steamapps/compatdata/2694490`` exists as a directory
(idea.MD §4). The filesystem is the only source of truth — the VDF
``apps`` block is never consulted.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List

# --- Fixed constants (idea.MD §2 — do not change) -------------------------

POE2_APPID = "2694490"
STEAMAPPS_DIRNAME = "steamapps"
COMPATDATA_DIRNAME = "compatdata"
BUILDPLANNER_RELPATH = (
    "pfx/drive_c/users/steamuser/Documents/My Games/Path of Exile 2/BuildPlanner"
)
BUILD_EXTENSION = ".build"


@dataclass(frozen=True)
class LibraryTarget:
    """A Steam library that has a PoE2 Proton compat prefix."""

    index: int                 # 1-based display number, order of discovery
    root: Path                 # library root, e.g. /mnt/GameStore
    compatdata: Path           # <root>/steamapps/compatdata/2694490
    buildplanner: Path         # <compatdata>/pfx/.../BuildPlanner
    buildplanner_exists: bool  # buildplanner.is_dir() at discovery time


@dataclass(frozen=True)
class BuildEntry:
    """One .build file found in a target's BuildPlanner directory."""

    id: int             # 1-based row number across ALL targets
    name: str           # filename, e.g. "CritSpark.build"
    path: Path          # full path to the .build file
    target_index: int   # which LibraryTarget.index it came from


def _warn(message: str) -> None:
    print(message, file=sys.stderr)


def discover_library_targets(library_paths: Iterable[str]) -> List[LibraryTarget]:
    """Build the libraryTarget list from parsed VDF library roots.

    Rules (idea.MD §4):
      * ``compatdata/2694490`` must exist as a *directory* — the only
        validity criterion.
      * Missing root / missing steamapps / file-instead-of-dir → skipped
        (with a stderr warning where the spec calls for one).
      * A missing BuildPlanner folder does NOT invalidate a target; it is
        recorded via ``buildplanner_exists`` and handled in the add flow.
      * Order and 1-based indices follow the VDF order.
    """
    targets: List[LibraryTarget] = []
    for raw_path in library_paths:
        root = Path(raw_path)
        if not root.exists():
            _warn(f"Warning: library root does not exist (stale VDF entry): {root}")
            continue

        steamapps = root / STEAMAPPS_DIRNAME
        if not steamapps.is_dir():
            # Normal for empty libraries — skip silently (idea.MD §4).
            continue

        compat = steamapps / COMPATDATA_DIRNAME / POE2_APPID
        if compat.exists() and not compat.is_dir():
            _warn(f"Warning: {compat} exists but is not a directory — skipping")
            continue
        if not compat.is_dir():
            continue

        buildplanner = compat / BUILDPLANNER_RELPATH
        targets.append(
            LibraryTarget(
                index=len(targets) + 1,
                root=root,
                compatdata=compat,
                buildplanner=buildplanner,
                buildplanner_exists=buildplanner.is_dir(),
            )
        )
    return targets


def scan_builds(targets: List[LibraryTarget]) -> List[BuildEntry]:
    """Scan each target's BuildPlanner dir for top-level ``.build`` files.

    Non-recursive, case-insensitive extension match; directories,
    symlinks-to-directories and other extensions are ignored. Scan errors
    never crash — they warn on stderr and continue (idea.MD §5).

    Scanning must NOT create folders: a missing BuildPlanner simply
    yields zero entries for that target.
    """
    entries: List[BuildEntry] = []
    next_id = 1

    for target in targets:
        try:
            children = list(target.buildplanner.iterdir())
        except OSError as exc:
            if not target.buildplanner_exists:
                # Missing BuildPlanner is the expected §4.1 state — zero entries.
                continue
            _warn(f"Warning: cannot scan {target.buildplanner}: {exc}")
            continue

        files = []
        for child in children:
            try:
                if not child.is_file():
                    continue
            except OSError:
                continue
            if not child.name.lower().endswith(BUILD_EXTENSION):
                continue
            files.append(child)

        files.sort(key=lambda p: p.name.lower())

        for path in files:
            entries.append(
                BuildEntry(
                    id=next_id,
                    name=path.name,
                    path=path,
                    target_index=target.index,
                )
            )
            next_id += 1

    return entries