"""Add / remove build flows (idea.MD §7).

Both flows are parameter-only functions: targets and build entries are
passed in, and user interaction happens through injectable ``prompt`` /
``echo`` / ``warn`` callables so tests never depend on globals or the
real stdin/stdout. Nothing here reads defaults.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Callable, List, Optional

from .discovery import BUILD_EXTENSION, BuildEntry, LibraryTarget

Prompt = Callable[[str], str]
Echo = Callable[[str], None]
Warn = Callable[[str], None]


def _default_warn(message: str) -> None:
    print(message, file=sys.stderr)


def _resolve(prompt, echo, warn):
    """Resolve callables at CALL time so monkeypatched builtins.input /
    print are picked up (a def-time default would capture the originals)."""
    return (
        prompt if prompt is not None else input,
        echo if echo is not None else print,
        warn if warn is not None else _default_warn,
    )


def normalize_user_path(raw: str) -> Path:
    """§7.1: strip whitespace, strip one layer of surrounding quotes,
    expand ``~``. No ``\\ `` escaping — Python paths carry spaces raw."""
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    return Path(value).expanduser()


def validate_build_source(path: Path) -> Optional[str]:
    """Validate a user-entered source path in the §7.2 order, failing
    fast with the exact spec messages. Returns ``None`` when valid."""
    if not path.exists():
        return f"File not found: {path}"
    if not path.is_file():
        return f"Not a file: {path}"
    if not path.name.lower().endswith(BUILD_EXTENSION):
        return "File does not end in .build"
    return None


def _is_within_buildplanner(path: Path, targets: List[LibraryTarget]) -> bool:
    """§7.3 safety gate: the resolved path must sit inside one of the
    current targets' BuildPlanner directories."""
    resolved = path.resolve()
    for target in targets:
        try:
            resolved.relative_to(target.buildplanner.resolve())
            return True
        except ValueError:
            continue
    return False


def add_build(
    source_raw: str,
    targets: List[LibraryTarget],
    *,
    prompt: Optional[Prompt] = None,
    echo: Optional[Echo] = None,
    warn: Optional[Warn] = None,
) -> bool:
    """Full interactive add flow (§7.2). Returns True if a copy was made.

    ``source_raw`` is the already-entered source path; the target
    selection and overwrite confirmation happen through ``prompt``.
    """
    prompt, echo, warn = _resolve(prompt, echo, warn)

    if not targets:
        warn("No library targets available.")
        return False

    source = normalize_user_path(source_raw)

    # Step 2: validate existence / regular file / extension, in order.
    error = validate_build_source(source)
    if error is not None:
        warn(error)
        return False

    # Step 3: pick a target from the numbered list.
    echo("Which library target?")
    for target in targets:
        note = ""
        if not target.buildplanner_exists:
            note = "  (BuildPlanner not created yet — will be created on add)"
        echo(f"  {target.index}) {target.root}{note}")

    selection = prompt("Target number (c to cancel): ").strip()
    if selection == "" or selection.lower() == "c":
        return False
    try:
        choice = int(selection)
    except ValueError:
        warn("Invalid selection")
        return False
    target = next((t for t in targets if t.index == choice), None)
    if target is None:
        warn("Invalid selection")
        return False

    # Step 4: destination keeps the original filename.
    dest = target.buildplanner / source.name

    # Step 5: already present?
    try:
        if source.resolve() == dest.resolve():
            echo("Already present in that target.")
            return False
    except OSError as exc:
        warn(f"Cannot compare paths: {exc}")
        return False

    # Step 6: overwrite confirmation.
    if dest.exists():
        answer = prompt(f"Overwrite {dest}? [y/N]: ").strip()
        if answer not in ("y", "Y"):
            return False

    # Step 7: auto-create the BuildPlanner chain if needed (§4.1).
    try:
        created = not target.buildplanner_exists
        target.buildplanner.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        warn(f"Failed to create {target.buildplanner}: {exc}")
        return False
    if created:
        echo(f"BuildPlanner folder did not exist — created: {target.buildplanner}")

    # Step 8: copy.
    try:
        shutil.copy2(source, dest)
    except OSError as exc:
        warn(f"Copy failed: {exc}")
        return False

    # Step 9: verify.
    try:
        ok = dest.exists() and dest.stat().st_size == source.stat().st_size
    except OSError:
        ok = False
    if ok:
        echo(f"Added {source.name} -> target #{target.index}")
        return True
    warn("Copy failed")
    return False


def remove_build(
    builds: List[BuildEntry],
    targets: List[LibraryTarget],
    *,
    prompt: Optional[Prompt] = None,
    echo: Optional[Echo] = None,
    warn: Optional[Warn] = None,
) -> bool:
    """Full interactive remove flow (§7.3). Returns True if a file was
    deleted."""
    prompt, echo, warn = _resolve(prompt, echo, warn)

    # Step 1.
    if not builds:
        echo("No builds to remove.")
        return False

    # Step 2.
    selection = prompt("ID of build to remove (c to cancel): ").strip()
    if selection == "" or selection.lower() == "c":
        return False

    # Step 3: map ID -> entry; out of range / non-integer -> Invalid ID.
    try:
        build_id = int(selection)
    except ValueError:
        warn("Invalid ID")
        return False
    entry = next((b for b in builds if b.id == build_id), None)
    if entry is None:
        warn("Invalid ID")
        return False

    # Step 4: safety gate — only a .build inside a discovered BuildPlanner.
    if not entry.path.name.lower().endswith(BUILD_EXTENSION) or not _is_within_buildplanner(
        entry.path, targets
    ):
        warn("Refusing: path outside BuildPlanner")
        return False

    target = next((t for t in targets if t.index == entry.target_index), None)
    root_label = target.root if target else "<unknown target>"

    # Step 5: confirmation.
    answer = prompt(f"Remove {entry.name} from {root_label}? [y/N]: ").strip()
    if answer not in ("y", "Y"):
        return False

    # Step 6: delete.
    try:
        entry.path.unlink()
    except OSError as exc:
        warn(f"Remove failed: {exc}")
        return False

    # Step 7.
    echo(f"Removed {entry.name}.")
    return True