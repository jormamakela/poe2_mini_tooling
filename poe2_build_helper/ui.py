"""Plain-terminal table rendering and the interactive keybind loop
(idea.MD §6). Line-based REPL — no curses, no full-screen TUI.
"""

from __future__ import annotations

import shutil
import sys
from typing import Callable, List, Optional

from .actions import add_build, remove_build
from .discovery import BuildEntry, LibraryTarget, scan_builds

Prompt = Callable[[str], str]
Echo = Callable[[str], None]
Warn = Callable[[str], None]

BUILD_COLUMN_CAP = 40  # cosmetic cap on the Build column width


def _default_warn(message: str) -> None:
    print(message, file=sys.stderr)


def render_library_paths(
    targets: List[LibraryTarget],
    *,
    echo: Optional[Echo] = None,
) -> None:
    """List every discovered library target root before the table (§6).

    Numbered like the §7.2 target list so add-flow selections line up with
    what the user just saw.
    """
    if echo is None:
        echo = print
    if not targets:
        return
    echo("Library targets:")
    for target in targets:
        echo(f"  {target.index}) {target.root}")
    echo("")


def render_table(
    targets: List[LibraryTarget],
    builds: List[BuildEntry],
    *,
    echo: Optional[Echo] = None,
    width: Optional[int] = None,
) -> None:
    """Render the header + ID/Build/Path table (§6.2).

    Path display truncation is cosmetic only; the data model keeps full
    paths. Truncation uses the terminal width when not given.
    """
    # Resolve at call time so monkeypatched builtins are picked up.
    if echo is None:
        echo = print
    if width is None:
        width = shutil.get_terminal_size().columns

    echo(f"PoE2 Build Helper — {len(targets)} library target(s), {len(builds)} build(s)")
    echo("")

    id_width = max(2, len(str(len(builds))) if builds else 2)
    build_width = max(len("Build"), max((len(b.name) for b in builds), default=0))
    build_width = min(build_width, BUILD_COLUMN_CAP)

    # Fixed 2-space gutter between the three columns.
    path_width = width - id_width - build_width - 4
    if path_width < 10:
        path_width = 10

    echo(f"{'ID':>{id_width}}  {'Build':<{build_width}}  Path")

    if not builds:
        echo("(no builds found)")
        return

    for entry in builds:
        name = entry.name
        if len(name) > build_width:
            name = name[: build_width - 1] + "…"
        path = str(entry.path)
        if len(path) > path_width:
            path = path[: path_width - 1] + "…"
        echo(f"{entry.id:>{id_width}}  {name:<{build_width}}  {path}")


def run_interactive(
    targets: List[LibraryTarget],
    *,
    prompt: Optional[Prompt] = None,
    echo: Optional[Echo] = None,
    warn: Optional[Warn] = None,
) -> int:
    """Main keybind loop (§6.1, §7). Returns the process exit code.

    Rescans after every mutation so the table is never stale. Empty
    targets → informative message, exit 0 (§6.2).
    """
    # Resolve at call time so monkeypatched builtins are picked up.
    prompt = prompt if prompt is not None else input
    echo = echo if echo is not None else print
    warn = warn if warn is not None else _default_warn

    if not targets:
        echo("No Steam libraries with PoE2 compatdata/2694490 found. Is PoE2 installed?")
        return 0

    # Show what was discovered before the first table — startup feedback
    # that discovery worked (§6). Printed once, not on every redraw.
    render_library_paths(targets, echo=echo)

    while True:
        builds = scan_builds(targets)
        render_table(targets, builds, echo=echo)

        try:
            raw = prompt("[a]dd  [r]emove  [q]uit > ")
        except (KeyboardInterrupt, EOFError):
            # Ctrl-C / Ctrl-D quit cleanly with code 0 (§7.4).
            return 0

        command = raw.strip().lower()

        if command == "q":
            return 0

        if command == "":
            continue  # redraw

        if command == "a":
            try:
                source = prompt("Path to .build file to add (c to cancel): ")
            except (KeyboardInterrupt, EOFError):
                return 0
            source = source.strip()
            # Strip one layer of surrounding quotes pasted by users (§7.1).
            if len(source) >= 2 and source[0] == source[-1] and source[0] in ("'", '"'):
                source = source[1:-1]
            if source and source.lower() != "c":
                add_build(source, targets, prompt=prompt, echo=echo, warn=warn)
            # Loop continues: rescan + redraw.

        elif command == "r":
            remove_build(builds, targets, prompt=prompt, echo=echo, warn=warn)
            # Loop continues: rescan + redraw.

        else:
            echo("Unknown command. a/r/q.")