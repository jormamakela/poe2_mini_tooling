"""CLI entry point (idea.MD §8).

``python -m poe2_build_helper.cli`` or the ``poe2_build_helper`` console
script. Exit codes: 0 = success (including "nothing found"), 1 = fatal.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .discovery import LibraryTarget, discover_library_targets
from .ui import run_interactive
from .vdf import VdfError, parse_library_paths

# Default VDF locations, in resolution order (§2 / §8).
_VDF_CANDIDATES = (
    "~/.local/share/Steam/steamapps/libraryfolders.vdf",
    "~/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/libraryfolders.vdf",
)


def resolve_default_vdf() -> Optional[Path]:
    """First existing default libraryfolders.vdf location, or None."""
    for candidate in _VDF_CANDIDATES:
        path = Path(candidate).expanduser()
        if path.is_file():
            return path
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="poe2_build_helper",
        description=(
            "CLI/TUI helper for Path of Exile 2 .build files under Proton. "
            "Discovers Steam library targets and lists .build files; add/remove "
            "actions are performed only after explicit confirmation."
        ),
    )
    parser.add_argument(
        "--paths-only",
        action="store_true",
        help="print each valid library target root path (one per line) and exit",
    )
    parser.add_argument(
        "--vdf",
        type=Path,
        default=None,
        metavar="PATH",
        help="override the libraryfolders.vdf location (default: Steam/Flatpak paths)",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Revert to the standard CLI/TUI mode. If omitted, launches the Flet GUI.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        # --vdf overrides the default resolution; only main() touches
        # defaults, every logic function takes explicit parameters (§8).
        vdf_path = args.vdf
        if vdf_path is None:
            vdf_path = resolve_default_vdf()
            if vdf_path is None:
                print(
                    "libraryfolders.vdf not found — pass --vdf PATH "
                    "(looked in: " + ", ".join(_VDF_CANDIDATES) + ")",
                    file=sys.stderr,
                )
                return 1

        library_paths = parse_library_paths(vdf_path)
        libraryTarget: List[LibraryTarget] = discover_library_targets(library_paths)

        if args.paths_only:
            for target in libraryTarget:
                print(target.root)
            return 0

        if args.cli:
            return run_interactive(libraryTarget)

        # Default mode: Flet GUI (roadmap §1.1). Lazy import keeps
        # --cli / --paths-only fast and headless-friendly.
        from .ui_flet import launch

        launch(targets=libraryTarget, vdf_path=str(vdf_path))
        return 0

    except VdfError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    except Exception as exc:  # noqa: BLE001 — tracebacks must never escape (§8)
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())