"""Tests for add/remove actions (idea.MD §9 cases 17–28)."""

from pathlib import Path

import pytest

from conftest import make_library
from poe2_build_helper.actions import (
    normalize_user_path,
    validate_build_source,
    add_build,
    remove_build,
)
from poe2_build_helper.discovery import discover_library_targets, scan_builds, BUILDPLANNER_RELPATH


# ---------------------------------------------------------------------------
# Case 17: Valid copy, size preserved, original untouched.
# ---------------------------------------------------------------------------

def test_add_valid_copy(tmp_path: Path):
    """Valid .build copy succeeds; destination has same size; original remains."""
    source_file = tmp_path / "mybuild.build"
    source_file.write_text("test build content")

    lib_root = make_library(tmp_path, "lib1", with_compat=True)
    targets = discover_library_targets([str(lib_root)])
    buildplanner = lib_root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH

    echo_lines = []
    warn_lines = []
    prompt_fn = lambda _: "1"

    result = add_build(
        str(source_file),
        targets,
        prompt=prompt_fn,
        echo=echo_lines.append,
        warn=warn_lines.append,
    )

    assert result is True
    assert warn_lines == []
    assert any("Added mybuild.build" in line for line in echo_lines)
    assert buildplanner.exists()
    dest = buildplanner / "mybuild.build"
    assert dest.exists()
    assert dest.stat().st_size == source_file.stat().st_size
    assert source_file.exists()  # original untouched


# ---------------------------------------------------------------------------
# Case 18: BuildPlanner absent → chain auto-created, "created" note printed.
# ---------------------------------------------------------------------------

def test_add_creates_buildplanner_chain(tmp_path: Path):
    """Target has compatdata but no BuildPlanner → add auto-creates full chain."""
    source_file = tmp_path / "new.build"
    source_file.write_text("x")

    # Create library with compatdata but NO BuildPlanner.
    lib_root = make_library(tmp_path, "lib1", with_compat=False)
    compat = lib_root / "steamapps" / "compatdata" / "2694490"
    compat.mkdir(parents=True)

    targets = discover_library_targets([str(lib_root)])
    assert len(targets) == 1
    assert targets[0].buildplanner_exists is False

    buildplanner = targets[0].buildplanner
    assert not buildplanner.exists()

    echo_lines = []
    result = add_build(
        str(source_file),
        targets,
        prompt=lambda _: "1",
        echo=echo_lines.append,
        warn=lambda _: None,
    )

    assert result is True
    assert buildplanner.exists()
    assert (buildplanner / "new.build").exists()
    assert any("BuildPlanner folder did not exist — created" in line for line in echo_lines)


# ---------------------------------------------------------------------------
# Case 19: Source missing → error, nothing written.
# ---------------------------------------------------------------------------

def test_add_source_missing(tmp_path: Path):
    """Non-existent source path → error, no file written."""
    lib_root = make_library(tmp_path, "lib1", with_compat=True)
    targets = discover_library_targets([str(lib_root)])
    buildplanner = lib_root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH

    warn_lines = []
    result = add_build(
        "/tmp/does_not_exist_xyz.build",
        targets,
        prompt=lambda _: "1",
        echo=lambda _: None,
        warn=warn_lines.append,
    )

    assert result is False
    assert any("File not found" in line for line in warn_lines)
    assert not (buildplanner / "does_not_exist_xyz.build").exists()


# ---------------------------------------------------------------------------
# Case 20: Wrong extension (.build.txt, .json) → rejected.
# ---------------------------------------------------------------------------

def test_add_wrong_extension(tmp_path: Path):
    """Source with .txt or .json extension → rejected."""
    bad_source = tmp_path / "test.txt"
    bad_source.write_text("x")

    lib_root = make_library(tmp_path, "lib1", with_compat=True)
    targets = discover_library_targets([str(lib_root)])
    buildplanner = lib_root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH

    warn_lines = []
    result = add_build(
        str(bad_source),
        targets,
        prompt=lambda _: "1",
        echo=lambda _: None,
        warn=warn_lines.append,
    )

    assert result is False
    assert any("File does not end in .build" in line for line in warn_lines)
    assert not (buildplanner / "test.txt").exists()


# ---------------------------------------------------------------------------
# Case 21: Source is a directory named x.build → rejected.
# ---------------------------------------------------------------------------

def test_add_source_is_directory(tmp_path: Path):
    """Directory named x.build → rejected (not a file)."""
    bad_source = tmp_path / "x.build"
    bad_source.mkdir()

    lib_root = make_library(tmp_path, "lib1", with_compat=True)
    targets = discover_library_targets([str(lib_root)])

    warn_lines = []
    result = add_build(
        str(bad_source),
        targets,
        prompt=lambda _: "1",
        echo=lambda _: None,
        warn=warn_lines.append,
    )

    assert result is False
    assert any("Not a file" in line for line in warn_lines)


# ---------------------------------------------------------------------------
# Case 22: Destination exists + n → unchanged; y → overwritten.
# ---------------------------------------------------------------------------

def test_add_overwrite_no(tmp_path: Path):
    """Destination already exists, user answers 'n' → no overwrite."""
    source = tmp_path / "build.build"
    source.write_text("new content")

    lib_root = make_library(tmp_path, "lib1", with_compat=True, builds=["build.build"])
    buildplanner = lib_root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH
    dest = buildplanner / "build.build"
    dest.write_text("original content")

    targets = discover_library_targets([str(lib_root)])

    def prompt_fn(msg: str) -> str:
        if "Overwrite" in msg:
            return "n"
        return "1"

    result = add_build(
        str(source),
        targets,
        prompt=prompt_fn,
        echo=lambda _: None,
        warn=lambda _: None,
    )

    assert result is False
    assert dest.read_text() == "original content"


def test_add_overwrite_yes(tmp_path: Path):
    """Destination exists, user answers 'y' → overwritten."""
    source = tmp_path / "build.build"
    source.write_text("new content")

    lib_root = make_library(tmp_path, "lib1", with_compat=True, builds=["build.build"])
    buildplanner = lib_root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH
    dest = buildplanner / "build.build"
    dest.write_text("original content")

    targets = discover_library_targets([str(lib_root)])

    def prompt_fn(msg: str) -> str:
        if "Overwrite" in msg:
            return "y"
        return "1"

    result = add_build(
        str(source),
        targets,
        prompt=prompt_fn,
        echo=lambda _: None,
        warn=lambda _: None,
    )

    assert result is True
    assert dest.read_text() == "new content"


# ---------------------------------------------------------------------------
# Case 23: Source identical to destination → "Already present", no copy.
# ---------------------------------------------------------------------------

def test_add_already_present(tmp_path: Path):
    """Source path == destination path → no copy, message printed."""
    lib_root = make_library(tmp_path, "lib1", with_compat=True, builds=["existing.build"])
    buildplanner = lib_root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH
    existing = buildplanner / "existing.build"
    existing.write_text("content")

    targets = discover_library_targets([str(lib_root)])

    echo_lines = []
    # Source is the same as the destination.
    result = add_build(
        str(existing),
        targets,
        prompt=lambda _: "1",
        echo=echo_lines.append,
        warn=lambda _: None,
    )

    assert result is False
    assert any("Already present" in line for line in echo_lines)


# ---------------------------------------------------------------------------
# Case 24: Path with spaces works end-to-end.
# ---------------------------------------------------------------------------

def test_add_path_with_spaces(tmp_path: Path):
    """Source path with spaces → works end-to-end."""
    source = tmp_path / "my builds" / "cool build.build"
    source.parent.mkdir(parents=True)
    source.write_text("x")

    lib_root = make_library(tmp_path, "lib with spaces", with_compat=True)
    targets = discover_library_targets([str(lib_root)])
    buildplanner = lib_root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH

    result = add_build(
        str(source),
        targets,
        prompt=lambda _: "1",
        echo=lambda _: None,
        warn=lambda _: None,
    )

    assert result is True
    assert (buildplanner / "cool build.build").exists()


# ---------------------------------------------------------------------------
# Case 25: Valid ID + y → deleted, table refreshed.
# ---------------------------------------------------------------------------

def test_remove_valid_confirmed(tmp_path: Path):
    """Build entry selected, user confirms → file deleted."""
    lib_root = make_library(tmp_path, "lib1", with_compat=True, builds=["remove_me.build"])
    buildplanner = lib_root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH
    target_file = buildplanner / "remove_me.build"

    targets = discover_library_targets([str(lib_root)])
    entries = scan_builds(targets)
    assert len(entries) == 1
    assert entries[0].name == "remove_me.build"

    def prompt_fn(msg: str) -> str:
        if "Remove" in msg and "[y/N]" in msg:
            return "y"
        return "1"  # select the first build

    echo_lines = []
    result = remove_build(
        entries,
        targets,
        prompt=prompt_fn,
        echo=echo_lines.append,
        warn=lambda _: None,
    )

    assert result is True
    assert not target_file.exists()
    assert any("Removed remove_me.build" in line for line in echo_lines)


# ---------------------------------------------------------------------------
# Case 26: Valid ID + n → nothing deleted.
# ---------------------------------------------------------------------------

def test_remove_valid_declined(tmp_path: Path):
    """Build selected, user declines → file remains."""
    lib_root = make_library(tmp_path, "lib1", with_compat=True, builds=["keep_me.build"])
    buildplanner = lib_root / "steamapps" / "compatdata" / "2694490" / BUILDPLANNER_RELPATH
    target_file = buildplanner / "keep_me.build"

    targets = discover_library_targets([str(lib_root)])
    entries = scan_builds(targets)

    def prompt_fn(msg: str) -> str:
        if "Remove" in msg and "[y/N]" in msg:
            return "n"
        return "1"

    result = remove_build(
        entries,
        targets,
        prompt=prompt_fn,
        echo=lambda _: None,
        warn=lambda _: None,
    )

    assert result is False
    assert target_file.exists()


# ---------------------------------------------------------------------------
# Case 27: Out-of-range / non-integer ID → error.
# ---------------------------------------------------------------------------

def test_remove_invalid_id(tmp_path: Path):
    """Non-integer or out-of-range ID → error message."""
    lib_root = make_library(tmp_path, "lib1", with_compat=True, builds=["a.build"])
    targets = discover_library_targets([str(lib_root)])
    entries = scan_builds(targets)

    warn_lines = []
    # Non-integer.
    result = remove_build(
        entries,
        targets,
        prompt=lambda _: "not_an_int",
        echo=lambda _: None,
        warn=warn_lines.append,
    )
    assert result is False
    assert any("Invalid ID" in line for line in warn_lines)

    # Out-of-range.
    warn_lines.clear()
    result = remove_build(
        entries,
        targets,
        prompt=lambda _: "999",
        echo=lambda _: None,
        warn=warn_lines.append,
    )
    assert result is False
    assert any("Invalid ID" in line for line in warn_lines)


# ---------------------------------------------------------------------------
# Case 28: Tampered path outside BuildPlanner → refused.
# ---------------------------------------------------------------------------

def test_remove_outside_buildplanner(tmp_path: Path):
    """Entry path pointing outside BuildPlanner → refused."""
    from poe2_build_helper.discovery import BuildEntry

    lib_root = make_library(tmp_path, "lib1", with_compat=True)
    targets = discover_library_targets([str(lib_root)])

    # Craft an entry whose path is OUTSIDE BuildPlanner.
    bad_entry = BuildEntry(
        id=1,
        name="evil.build",
        path=tmp_path / "evil.build",  # outside BuildPlanner
        target_index=1,
    )

    warn_lines = []
    result = remove_build(
        [bad_entry],
        targets,
        prompt=lambda _: "1",
        echo=lambda _: None,
        warn=warn_lines.append,
    )

    assert result is False
    assert any("Refusing: path outside BuildPlanner" in line for line in warn_lines)