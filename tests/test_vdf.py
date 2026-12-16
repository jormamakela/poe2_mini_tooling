"""Tests for VDF parsing (idea.MD §9)."""

from pathlib import Path

import pytest
from conftest import write_vdf

from poe2_build_helper.vdf import VdfError, parse_library_paths


def test_vdf_with_three_libraries(tmp_path: Path):
    """VDF with 3 libraries → returns exactly the 3 root paths, in file order."""
    vdf_path = write_vdf(tmp_path, "/home/u/.local/share/Steam", "/mnt/GameStore", "/home/u/SteamLib")
    paths = parse_library_paths(vdf_path)
    assert paths == ["/home/u/.local/share/Steam", "/mnt/GameStore", "/home/u/SteamLib"]


def test_vdf_escaped_backslashes(tmp_path: Path):
    """VDF value with escaped backslashes → unescaped."""
    vdf = tmp_path / "lib.vdf"
    vdf.write_text('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"D:\\\\SteamLibrary"\n\t}\n}\n')
    paths = parse_library_paths(vdf)
    assert paths == ["D:\\SteamLibrary"]


def test_vdf_path_with_spaces(tmp_path: Path):
    """VDF with a path containing spaces → returned verbatim."""
    vdf_path = write_vdf(tmp_path, "/home/user/My Steam Library", "/mnt/GameStore/Steam")
    paths = parse_library_paths(vdf_path)
    assert paths == ["/home/user/My Steam Library", "/mnt/GameStore/Steam"]


def test_vdf_missing_file(tmp_path: Path):
    """Missing VDF file → raises VdfError."""
    with pytest.raises(VdfError):
        parse_library_paths(tmp_path / "nonexistent.vdf")


def test_vdf_zero_paths(tmp_path: Path):
    """VDF with zero "path" lines → empty list, no exception."""
    vdf = tmp_path / "empty.vdf"
    vdf.write_text('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"label"\t\t"Steam"\n\t}\n}\n')
    paths = parse_library_paths(vdf)
    assert paths == []


def test_vdf_duplicate_paths(tmp_path: Path):
    """Duplicate "path" values → deduplicated, order preserved."""
    vdf_path = write_vdf(tmp_path, "/lib1", "/lib2", "/lib1", "/lib3", "/lib2")
    paths = parse_library_paths(vdf_path)
    assert paths == ["/lib1", "/lib2", "/lib3"]


def test_vdf_garbage_and_non_path_keys(tmp_path: Path):
    """Garbage/blank lines and "label"/"apps" lines are ignored."""
    vdf = tmp_path / "messy.vdf"
    vdf.write_text(
        '"libraryfolders"\n'
        "{\n"
        '\t"0"\n'
        "\t{\n"
        '\t\t"path"\t\t"/lib1"\n'
        '\t\t"label"\t\t"GameStore"\n'
        '\t\t"apps"\n'
        "\t\t{\n"
        '\t\t\t"2694490"\t\t"12345"\n'
        "\t\t}\n"
        "\t}\n"
        "\n"
        "\t garbage line\n"
        "\t"
        '}\n'
    )
    paths = parse_library_paths(vdf)
    assert paths == ["/lib1"]