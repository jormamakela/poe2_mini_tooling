"""GUI shell + echo/warn mapping tests (docs/tasks/gui_implementation 2.1 & 2.3).

Headless: flet controls are plain data objects and the page is a tiny
fake that records ``update()`` calls — no Flet session is started.
"""

from __future__ import annotations

from pathlib import Path

import flet as ft

from conftest import make_library, write_vdf
from poe2_build_helper import cli
from poe2_build_helper import ui_flet
from poe2_build_helper.discovery import discover_library_targets
from poe2_build_helper.ui_flet import AlertSystem, BuildHelperApp, LogViewer
from poe2_build_helper.vdf import parse_library_paths


class FakePage:
    """Minimal stand-in for ft.Page: records update() calls, owns the
    overlay list, service registrations and shown dialogs."""

    def __init__(self) -> None:
        self.overlay: list = []
        self.services: list = []
        self.dialogs: list = []
        self.updates = 0

    def update(self) -> None:
        self.updates += 1

    def show_dialog(self, dialog) -> None:
        self.dialogs.append(dialog)

    def pop_dialog(self):
        return self.dialogs.pop() if self.dialogs else None


def _targets_with_builds(tmp_path: Path, *libs: tuple[str, tuple[str, ...]]):
    """Create fake libraries + vdf and return discovered targets."""
    roots = []
    for name, builds in libs:
        roots.append(make_library(tmp_path, name, builds=builds))
    vdf = write_vdf(tmp_path, *(str(r) for r in roots))
    return discover_library_targets(parse_library_paths(vdf))


# ---------------------------------------------------------------------------
# LogViewer — echo() mapping (task 2.3)
# ---------------------------------------------------------------------------

def test_echo_appends_to_log_and_updates_page():
    page = FakePage()
    log = LogViewer()
    log.bind(page)

    log.echo("hello")
    log.echo("world")

    assert [c.value for c in log.view.controls] == ["hello", "world"]
    assert page.updates == 2


def test_echo_caps_at_max_entries():
    log = LogViewer(max_entries=3)
    for i in range(5):
        log.echo(f"m{i}")

    assert [c.value for c in log.view.controls] == ["m2", "m3", "m4"]


def test_echo_without_page_is_safe():
    log = LogViewer()
    log.echo("x")  # must not raise
    assert len(log.view.controls) == 1


# ---------------------------------------------------------------------------
# AlertSystem — warn() mapping (task 2.3)
# ---------------------------------------------------------------------------

def test_warn_raises_snackbar_via_overlay():
    page = FakePage()
    alerts = AlertSystem()
    alerts.bind(page)

    alerts.warn("disk full")

    assert len(page.overlay) == 1
    snack = page.overlay[0]
    assert isinstance(snack, ft.SnackBar)
    assert snack.open is True
    assert page.updates >= 1


def test_warn_mirrors_into_log():
    log = LogViewer()
    alerts = AlertSystem(log=log)

    alerts.warn("bad thing")

    assert log.view.controls[-1].value == "WARNING: bad thing"


def test_warn_falls_back_to_stderr_without_page(capsys):
    AlertSystem().warn("no page here")
    assert "no page here" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Build table + refresh (task 2.1 / roadmap §2.2)
# ---------------------------------------------------------------------------

def test_build_table_rows_match_scan_results(tmp_path: Path):
    targets = _targets_with_builds(tmp_path, ("lib_a", ("Spark.build", "Crit.build")))
    app = BuildHelperApp(targets)

    rows = app.build_table.table.rows
    assert len(rows) == 2
    # Column 0 is the remove-action cell (task 3.4); data starts at 1.
    names = {r.cells[2].content.value for r in rows}
    assert names == {"Spark.build", "Crit.build"}
    # IDs are 1-based across all targets.
    ids = sorted(int(r.cells[1].content.value) for r in rows)
    assert ids == [1, 2]


def test_refresh_rescans_without_restart(tmp_path: Path):
    targets = _targets_with_builds(tmp_path, ("lib_a", ("A.build",)))
    app = BuildHelperApp(targets)
    assert len(app.builds) == 1

    # A new .build file appears on disk after the app was constructed.
    make_library(tmp_path, "lib_a", builds=("New.build",))
    app.refresh()

    assert len(app.builds) == 2
    assert app.build_count.value == "2 builds"


def test_library_dropdown_filters_builds(tmp_path: Path):
    targets = _targets_with_builds(
        tmp_path,
        ("lib_a", ("A.build",)),
        ("lib_b", ("B.build",)),
    )
    app = BuildHelperApp(targets)
    assert len(app.visible_builds()) == 2

    second = targets[1]
    app.library_dropdown.value = str(second.index)
    app._on_library_selected()

    visible = app.visible_builds()
    assert len(visible) == 1
    assert all(b.target_index == second.index for b in visible)

    app.library_dropdown.value = "all"
    assert len(app.visible_builds()) == 2


# ---------------------------------------------------------------------------
# Shell layout (task 2.1)
# ---------------------------------------------------------------------------

def _iter_controls(control):
    yield control
    for child in getattr(control, "controls", None) or []:
        yield from _iter_controls(child)
    content = getattr(control, "content", None)
    if content is not None:
        yield from _iter_controls(content)
    for action in getattr(control, "actions", None) or []:
        yield from _iter_controls(action)


def test_layout_contains_all_shell_regions():
    app = BuildHelperApp([])
    root = app.build_layout()

    assert isinstance(root, ft.Column)
    controls = list(_iter_controls(root))
    assert any(isinstance(c, ft.AppBar) for c in controls)
    assert any(isinstance(c, ft.Dropdown) for c in controls)
    assert any(isinstance(c, ft.DataTable) for c in controls)
    assert any(isinstance(c, ft.ListView) for c in controls)


def test_app_exposes_echo_warn_callables():
    app = BuildHelperApp([])
    page = FakePage()
    app.bind(page)

    app.echo("hello from echo")
    app.warn("hello from warn")

    values = [c.value for c in app.log.view.controls]
    assert "hello from echo" in values
    assert values[-1] == "WARNING: hello from warn"
    assert len(page.overlay) == 1


# ---------------------------------------------------------------------------
# Add / remove build controls (task 3.4, roadmap §3.1–§3.3)
# ---------------------------------------------------------------------------

def _dialog_action(dialog: ft.AlertDialog, label: str):
    """Find a dialog action button by its visible label."""
    for btn in dialog.actions:
        content = getattr(btn, "content", None)
        text = content if isinstance(content, str) else getattr(content, "value", "")
        if text == label:
            return btn
    raise AssertionError(f"dialog has no '{label}' action: {dialog.actions}")


def _picked(path: Path) -> ft.FilePickerFile:
    return ft.FilePickerFile(
        id=1, name=path.name, size=path.stat().st_size, path=str(path)
    )


def test_add_build_button_sits_below_build_count():
    app = BuildHelperApp([])
    root = app.build_layout()
    # Root Column → Row → sidebar Container → Column with the controls.
    sidebar_column = root.controls[1].controls[0].content
    controls = sidebar_column.controls
    idx = controls.index(app.build_count)
    assert isinstance(app.add_build_button, ft.Button)
    assert controls[idx + 1] is app.add_build_button


def test_bind_registers_file_picker_as_service():
    app = BuildHelperApp([])
    page = FakePage()
    app.bind(page)
    assert page.services == [app.file_picker]


def test_table_leading_column_has_remove_iconbuttons(tmp_path: Path):
    targets = _targets_with_builds(tmp_path, ("lib_a", ("A.build",)))
    app = BuildHelperApp(targets)
    btn = app.build_table.table.rows[0].cells[0].content
    assert isinstance(btn, ft.IconButton)
    assert btn.icon == ft.Icons.DELETE
    assert "Remove A.build" in (btn.tooltip or "")


def test_add_picked_file_into_selected_library(tmp_path: Path):
    targets = _targets_with_builds(tmp_path, ("lib_a", ()))
    app = BuildHelperApp(targets)
    app.refresh()
    app.bind(FakePage())
    app.library_dropdown.value = str(targets[0].index)

    source = tmp_path / "Downloads" / "New.build"
    source.parent.mkdir()
    source.write_text("fresh")
    app._handle_picked_files([_picked(source)])

    dest = targets[0].buildplanner / "New.build"
    assert dest.read_text() == "fresh"
    assert app.build_count.value == "1 build"
    assert any("Added New.build -> target #1" in c.value for c in app.log.view.controls)


def test_add_with_all_libraries_asks_target_via_dialog(tmp_path: Path):
    targets = _targets_with_builds(tmp_path, ("lib_a", ()), ("lib_b", ()))
    app = BuildHelperApp(targets)
    app.refresh()
    page = FakePage()
    app.bind(page)
    app.library_dropdown.value = "all"

    source = tmp_path / "New.build"
    source.write_text("fresh")
    app._handle_picked_files([_picked(source)])

    # Nothing copied yet — a target dialog is up, defaulting to the
    # first library.
    assert not (targets[0].buildplanner / "New.build").exists()
    assert len(page.dialogs) == 1
    _dialog_action(page.dialogs[0], "Add").on_click(None)

    assert (targets[0].buildplanner / "New.build").read_text() == "fresh"
    assert page.dialogs == []


def test_add_overwrite_requires_dialog_confirmation(tmp_path: Path):
    targets = _targets_with_builds(tmp_path, ("lib_a", ("A.build",)))
    app = BuildHelperApp(targets)
    app.refresh()
    page = FakePage()
    app.bind(page)
    app.library_dropdown.value = str(targets[0].index)
    dest = targets[0].buildplanner / "A.build"
    dest.write_text("old")

    source = tmp_path / "A.build"
    source.write_text("new-content")
    app._handle_picked_files([_picked(source)])

    # Overwrite dialog is up, original untouched.
    assert len(page.dialogs) == 1
    assert dest.read_text() == "old"

    # Cancel keeps the original.
    _dialog_action(page.dialogs[0], "Cancel").on_click(None)
    assert dest.read_text() == "old"
    assert page.dialogs == []

    # Picking again and confirming replaces it.
    app._handle_picked_files([_picked(source)])
    _dialog_action(page.dialogs[0], "Overwrite").on_click(None)
    assert dest.read_text() == "new-content"
    assert app.build_count.value == "1 build"


def test_remove_via_trashcan_requires_confirmation(tmp_path: Path):
    targets = _targets_with_builds(tmp_path, ("lib_a", ("A.build", "B.build")))
    app = BuildHelperApp(targets)
    app.refresh()
    page = FakePage()
    app.bind(page)

    first = app.builds[0]
    assert first.name == "A.build"
    app.build_table.table.rows[0].cells[0].content.on_click(None)

    # Confirmation dialog shown; nothing deleted yet.
    assert len(page.dialogs) == 1
    assert first.path.exists()

    _dialog_action(page.dialogs[0], "Remove").on_click(None)
    assert not first.path.exists()
    assert app.build_count.value == "1 build"
    assert any("Removed A.build." in c.value for c in app.log.view.controls)


def test_remove_cancel_keeps_file(tmp_path: Path):
    targets = _targets_with_builds(tmp_path, ("lib_a", ("A.build",)))
    app = BuildHelperApp(targets)
    app.refresh()
    page = FakePage()
    app.bind(page)

    first = app.builds[0]
    app.build_table.table.rows[0].cells[0].content.on_click(None)
    _dialog_action(page.dialogs[0], "Cancel").on_click(None)

    assert first.path.exists()
    assert app.build_count.value == "1 build"


def test_picked_file_without_path_warns():
    app = BuildHelperApp([])
    app.bind(FakePage())
    app._handle_picked_files(
        [ft.FilePickerFile(id=1, name="x.build", size=0, path=None)]
    )
    assert any("no usable path" in c.value for c in app.log.view.controls)


# ---------------------------------------------------------------------------
# CLI routing: GUI by default, TUI with --cli
# ---------------------------------------------------------------------------

def test_cli_routes_gui_vs_tui(tmp_path: Path, monkeypatch):
    root_a = make_library(tmp_path, "lib_a", builds=("A.build",))
    vdf = write_vdf(tmp_path, str(root_a))

    launched: dict = {}
    monkeypatch.setattr(ui_flet, "launch", lambda **kw: launched.update(kw))
    ran: dict = {}

    def fake_interactive(targets, **kw):
        ran["targets"] = targets
        return 0

    monkeypatch.setattr(cli, "run_interactive", fake_interactive)

    # No --cli → Flet GUI receives the discovered targets.
    assert cli.main(["--vdf", str(vdf)]) == 0
    assert launched and not ran
    assert launched["vdf_path"] == str(vdf)
    assert [t.root for t in launched["targets"]] == [root_a]

    # --cli → terminal UI instead.
    assert cli.main(["--vdf", str(vdf), "--cli"]) == 0
    assert ran["targets"]