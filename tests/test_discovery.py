"""Tests for library discovery and build scanning (idea.MD §9)."""

from pathlib import Path

from conftest import make_library, write_vdf

from poe2_build_helper.discovery import (
    discover_library_targets,
    scan_builds,
    BUILDPLANNER_RELPATH,
)


def _targets(tmp_path: Path, *roots):
    vdf = write_vdf(tmp_path, *roots)
    from poe2_build_helper.vdf import parse_library_paths

    return parse_library_paths(vdf)


def test_library_with_compat_included(tmp_path: Path):
    """Library with steamapps/compatdata/2694490 → included, correct buildplanner path."""
    root = make_library(tmp_path, "lib1", with_compat=True)
    targets = discover_library_targets([str(root)])
    assert len(targets) == 1
    t = targets[0]
    assert t.root == root
    assert t.compatdata == root / "steamapps" / "compatdata" / "2694490"
    assert t.buildplanner == t.compatdata / BUILDPLANNER_RELPATH
    assert t.buildplanner_exists is True
    assert t.index == 1


def test_library_without_steamapps_excluded(tmp_path: Path):
    """Library without steamapps → excluded."""
    root = make_library(tmp_path, "lib1", with_steamapps=False)
    targets = discover_library_targets([str(root)])
    assert targets == []


def test_library_without_compat_excluded(tmp_path: Path):
    """Library with steamapps but no compatdata → excluded."""
    root = make_library(tmp_path, "lib1", with_steamapps=True, with_compat=False)
    targets = discover_library_targets([str(root)])
    assert targets == []


def test_compat_as_file_excluded(tmp_path: Path):
    """compatdata/2694490 present but as a file → excluded."""
    root = tmp_path / "lib1"
    compatdata = root / "steamapps" / "compatdata"
    compatdata.mkdir(parents=True)
    # Make 2694490 a file, not a directory.
    (compatdata / "2694490").write_text("not a dir")

    targets = discover_library_targets([str(root)])
    assert targets == []


def test_nonexistent_root_excluded(tmp_path: Path):
    """Nonexistent library root → excluded, no crash."""
    targets = discover_library_targets([str(tmp_path / "does_not_exist")])
    assert targets == []


def test_target_order_and_index(tmp_path: Path):
    """Target list order matches input order; index fields are 1-based sequential."""
    r1 = make_library(tmp_path, "lib1", with_compat=True)
    r2 = make_library(tmp_path, "lib2", with_steamapps=False)  # excluded
    r3 = make_library(tmp_path, "lib3", with_compat=True)

    targets = discover_library_targets([str(r1), str(r2), str(r3)])
    assert len(targets) == 2
    assert [t.root for t in targets] == [r1, r3]
    assert [t.index for t in targets] == [1, 2]


def test_scan_top_level_case_insensitive_nonrecursive(tmp_path: Path):
    """BuildPlanner with mixed files → only top-level .build (case-insensitive)."""
    root = make_library(tmp_path, "lib1", with_compat=True)
    # Add files of various types.
    bp = root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH
    (bp / "A.build").write_text("x")
    (bp / "b.BUILD").write_text("x")
    (bp / "notes.txt").write_text("x")
    subdir = bp / "subdir"
    subdir.mkdir()
    (subdir / "c.build").write_text("x")

    targets = discover_library_targets([str(root)])
    entries = scan_builds(targets)
    names = {e.name for e in entries}
    assert names == {"A.build", "b.BUILD"}


def test_scan_missing_buildplanner(tmp_path: Path):
    """BuildPlanner dir missing → target still valid, buildplanner_exists False, zero entries."""
    root = make_library(tmp_path, "lib1", with_steamapps=True, with_compat=False)
    # Manually create compatdata/2694490 but NOT the BuildPlanner chain.
    compat = root / "steamapps" / "compatdata" / "2694490"
    compat.mkdir(parents=True)

    targets = discover_library_targets([str(root)])
    assert len(targets) == 1
    assert targets[0].buildplanner_exists is False

    entries = scan_builds(targets)
    assert entries == []
    # Scan must not create folders.
    assert not targets[0].buildplanner.exists()


def test_scan_ids_sequential_across_targets(tmp_path: Path):
    """Table ids sequential across multiple targets; ordering per §5."""
    r1 = make_library(tmp_path, "lib1", with_compat=True)
    r2 = make_library(tmp_path, "lib2", with_compat=True)

    bp1 = r1 / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH
    bp2 = r2 / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH
    (bp1 / "b.build").write_text("x")
    (bp1 / "a.build").write_text("x")
    (bp2 / "z.build").write_text("x")

    targets = discover_library_targets([str(r1), str(r2)])
    entries = scan_builds(targets)

    # Per-target sorted case-insensitively by filename.
    assert [e.name for e in entries] == ["a.build", "b.build", "z.build"]
    assert [e.id for e in entries] == [1, 2, 3]
    # target_index reflects which target.
    assert entries[0].target_index == targets[0].index
    assert entries[2].target_index == targets[1].index