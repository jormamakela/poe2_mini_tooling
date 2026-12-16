"""Tests for UI rendering (idea.MD §6): library path listing + table."""

from pathlib import Path

from conftest import make_library
from poe2_build_helper.discovery import discover_library_targets
from poe2_build_helper.ui import render_library_paths, render_table, run_interactive


# ---------------------------------------------------------------------------
# render_library_paths: numbered list of discovered library roots.
# ---------------------------------------------------------------------------

def test_render_library_paths_lists_numbered_roots(tmp_path: Path):
    """Every discovered target root is printed, numbered in discovery order."""
    root_a = make_library(tmp_path, "lib_a", with_compat=True, builds=("Spark.build",))
    root_b = make_library(tmp_path, "lib_b", with_compat=True)
    targets = discover_library_targets([str(root_a), str(root_b)])

    lines: list[str] = []
    render_library_paths(targets, echo=lines.append)

    assert lines[0] == "Library targets:"
    assert f"  1) {root_a}" in lines
    assert f"  2) {root_b}" in lines
    # Index order matches discovery order.
    assert lines.index(f"  1) {root_a}") < lines.index(f"  2) {root_b}")


def test_render_library_paths_empty_targets_prints_nothing():
    """No targets → no output at all (the empty-state message is run_interactive's job)."""
    lines: list[str] = []
    render_library_paths([], echo=lines.append)
    assert lines == []


# ---------------------------------------------------------------------------
# run_interactive: paths are listed before the table.
# ---------------------------------------------------------------------------

def test_run_interactive_lists_paths_before_table(tmp_path: Path):
    """Startup output order: library paths first, then the table."""
    root = make_library(tmp_path, "lib1", with_compat=True, builds=("CritSpark.build",))
    targets = discover_library_targets([str(root)])

    lines: list[str] = []
    # First prompt is the main menu → quit immediately.
    code = run_interactive(targets, prompt=lambda _: "q", echo=lines.append)

    assert code == 0
    path_line = next(i for i, l in enumerate(lines) if l == f"  1) {root}")
    header_line = next(
        i for i, l in enumerate(lines) if l.rstrip().endswith("Path") and "ID" in l and "Build" in l
    )
    assert path_line < header_line
    assert f"  1) {root}" in lines  # full path, untruncated


def test_run_interactive_no_targets_skips_path_listing(tmp_path: Path):
    """Empty discovery → informative message only, no path section."""
    lines: list[str] = []
    code = run_interactive([], prompt=lambda _: "q", echo=lines.append)

    assert code == 0
    assert lines == ["No Steam libraries with PoE2 compatdata/2694490 found. Is PoE2 installed?"]


# ---------------------------------------------------------------------------
# render_table: unchanged behavior sanity check.
# ---------------------------------------------------------------------------

def test_render_table_header_and_rows(tmp_path: Path):
    """Table still renders header + one row per build with the build name."""
    root = make_library(tmp_path, "lib1", with_compat=True, builds=("Totem.build",))
    targets = discover_library_targets([str(root)])
    from poe2_build_helper.discovery import scan_builds

    builds = scan_builds(targets)
    lines: list[str] = []
    render_table(targets, builds, echo=lines.append, width=200)

    assert lines[0] == "PoE2 Build Helper — 1 library target(s), 1 build(s)"
    assert any("Totem.build" in l for l in lines)
    assert any(str(root) in l for l in lines)