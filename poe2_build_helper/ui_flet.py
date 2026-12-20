"""Flet GUI for poe2_build_helper (docs/tasks/gui_implementation/).

Implements:
  * ``2.1_ui_shell.md`` / roadmap §1.2 — dark-themed runnable shell:
    AppBar (actions), library-selection sidebar, build table (main
    area) and a bottom log/status pane.
  * ``2.3_data_mapping.md`` / roadmap §2.3 — ``echo()`` appends to a
    ``LogViewer`` (ListView); ``warn()`` raises a floating ``SnackBar``.
  * ``3.4_add_remove_build_controls.md`` / roadmap §3.1–§3.3 — "Add
    Build" button below the build count opens a native file browser
    (``ft.FilePicker``); each table row gets a trashcan icon that
    removes the build after confirmation. Both reuse
    ``actions.add_build`` / ``actions.remove_build`` with their
    interactive ``prompt`` step pre-answered by pickers/dialogs.

Flet 1.x API notes (the 0.2x helpers are gone):
  * entry point is ``ft.run`` (not ``ft.app``)
  * colors/icons are the ``ft.Colors`` / ``ft.Icons`` enums
  * no ``page.show_snack_bar`` — snackbars go through ``page.overlay``
  * no ``ElevatedButton`` — use ``ft.Button`` / ``ft.FilledButton``
  * ``Dropdown`` events are ``on_select`` (not ``on_change``)

Run standalone::

    python -m poe2_build_helper.ui_flet

``cli.main`` launches :func:`launch` when ``--cli`` is *not* given.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, List, Optional

import flet as ft

from .actions import add_build, remove_build
from .discovery import BUILD_EXTENSION, BuildEntry, LibraryTarget, scan_builds

LOG_PANE_HEIGHT = 180
SIDEBAR_WIDTH = 280
MAX_LOG_ENTRIES = 500


class LogViewer:
    """``echo()`` mapping — append-only ``ListView`` log (roadmap §2.3).

    The page binding is optional so the viewer can be exercised (and
    unit-tested) without a live Flet session.
    """

    def __init__(self, max_entries: int = MAX_LOG_ENTRIES) -> None:
        self.max_entries = max_entries
        self.view = ft.ListView(expand=True, spacing=2, auto_scroll=True)
        self.page: Optional[ft.Page] = None

    def bind(self, page: ft.Page) -> None:
        self.page = page

    def echo(self, message: str) -> None:
        self.view.controls.append(ft.Text(str(message), size=12, selectable=True))
        overflow = len(self.view.controls) - self.max_entries
        if overflow > 0:
            del self.view.controls[:overflow]
        if self.page is not None:
            self.page.update()


class AlertSystem:
    """``warn()`` mapping — floating ``SnackBar`` (roadmap §2.3).

    Flet 1.x has no ``page.show_snack_bar``; the supported pattern is
    appending a ``SnackBar`` to ``page.overlay`` and setting ``open``.
    Warnings are mirrored into the log so the GUI log matches terminal
    output. Without a bound page it falls back to stderr, matching
    ``discovery._warn``.
    """

    def __init__(self, log: Optional[LogViewer] = None) -> None:
        self.log = log
        self.page: Optional[ft.Page] = None

    def bind(self, page: ft.Page) -> None:
        self.page = page

    def warn(self, message: str) -> None:
        if self.log is not None:
            self.log.echo(f"WARNING: {message}")
        if self.page is None:
            print(message, file=sys.stderr)
            return
        snack = ft.SnackBar(ft.Text(str(message)), bgcolor=ft.Colors.RED_900)
        self.page.overlay.append(snack)
        snack.open = True
        self.page.update()


class BuildTable:
    """Build list mapping (roadmap §2.2): ``BuildEntry`` → DataTable rows.

    ``on_remove`` (task 3.4) is invoked with the ``BuildEntry`` when the
    row's trashcan icon is clicked; without it the icons are inert.
    """

    def __init__(self, on_remove: Optional[Callable[[BuildEntry], None]] = None) -> None:
        self.on_remove = on_remove
        self.table = ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("")),  # remove action (trashcan)
                ft.DataColumn(ft.Text("ID")),
                ft.DataColumn(ft.Text("Build")),
                ft.DataColumn(ft.Text("Path")),
            ],
            rows=[],
        )

    def set_builds(self, builds: List[BuildEntry]) -> None:
        self.table.rows = [
            ft.DataRow(
                cells=[
                    ft.DataCell(self._remove_button(entry)),
                    ft.DataCell(ft.Text(str(entry.id))),
                    ft.DataCell(ft.Text(entry.name, selectable=True)),
                    ft.DataCell(ft.Text(str(entry.path), size=11, selectable=True)),
                ]
            )
            for entry in builds
        ]

    def _remove_button(self, entry: BuildEntry) -> ft.IconButton:
        # The default-arg binding captures ``entry`` so the lambda only
        # needs the event parameter that Flet's dispatcher passes.
        on_click = None
        if self.on_remove is not None:
            on_click = lambda event, entry=entry: self.on_remove(entry)  # noqa: E731
        return ft.IconButton(
            icon=ft.Icons.DELETE,
            tooltip=f"Remove {entry.name}",
            on_click=on_click,
        )


class BuildHelperApp:
    """Runnable GUI shell + data wiring (roadmap §1.2 / §2.1 / §2.2).

    ``echo`` / ``warn`` are exposed as plain callables so the Phase-3
    action flows (``actions.add_build`` / ``remove_build``) can be
    plugged in unchanged.
    """

    def __init__(
        self,
        targets: List[LibraryTarget],
        vdf_path: Optional[str] = None,
    ) -> None:
        self.targets = list(targets)
        self.vdf_path = vdf_path
        self.builds: List[BuildEntry] = scan_builds(self.targets)
        self.page: Optional[ft.Page] = None

        self.log = LogViewer()
        self.alerts = AlertSystem(log=self.log)
        self.echo = self.log.echo
        self.warn = self.alerts.warn

        self.library_dropdown = ft.Dropdown(
            label="Library",
            options=self._library_options(),
            value="all",
            on_select=self._on_library_selected,
        )
        self.build_table = BuildTable(on_remove=self._confirm_remove)
        self.build_count = ft.Text("", size=12, italic=True)
        # Task 3.4: native file browser for "Add Build" (registered in
        # bind() via page.services; pick_files is awaited, no on_result).
        self.file_picker = ft.FilePicker()
        self.add_build_button = ft.Button(
            "Add Build",
            icon=ft.Icons.ADD,
            on_click=self._on_add_build_clicked,
        )

        # Render the initial scan so the table is populated before any
        # refresh (safe: page is unbound, no update() call yet).
        self._render_builds()

    # -- wiring --------------------------------------------------------------

    def bind(self, page: ft.Page) -> None:
        self.page = page
        self.log.bind(page)
        self.alerts.bind(page)
        # Flet 1.x services mount under the page; append is the documented
        # registration pattern (see flet.controls.services PickFiles docs).
        page.services.append(self.file_picker)

    def _library_options(self) -> List[ft.DropdownOption]:
        options = [ft.DropdownOption(key="all", text="All libraries")]
        options += [
            ft.DropdownOption(key=str(t.index), text=f"{t.index}) {t.root}")
            for t in self.targets
        ]
        return options

    def visible_builds(self) -> List[BuildEntry]:
        """Builds shown for the currently selected library filter."""
        key = self.library_dropdown.value
        if key in (None, "", "all"):
            return list(self.builds)
        try:
            index = int(key)
        except (TypeError, ValueError):
            return list(self.builds)
        return [b for b in self.builds if b.target_index == index]

    def _on_library_selected(self, event=None) -> None:
        self._render_builds()

    # -- add / remove build flows (task 3.4, roadmap §3.1–§3.3) -------------

    async def _on_add_build_clicked(self, event=None) -> None:
        """Open the native file browser, restricted to ``.build`` files.

        Flet 1.x event dispatch awaits coroutine handlers, so the picker
        result comes back as the return value — no ``on_result`` needed.
        """
        if self.page is None:
            self.warn("File picker unavailable (no page bound).")
            return
        # allowed_extensions only applies with file_type=CUSTOM; Flet
        # expects bare extensions (no leading dot). actions.add_build
        # re-validates the extension regardless (defense in depth).
        picked = await self.file_picker.pick_files(
            dialog_title="Select a .build file to add",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=[BUILD_EXTENSION.lstrip(".")],
            allow_multiple=False,
        )
        self._handle_picked_files(picked or [])

    def _handle_picked_files(self, files: List) -> None:
        """Post-picker flow, split out so tests can drive it headlessly."""
        if not files:
            return  # cancelled — mirrors the CLI's "c to cancel"
        source_raw = getattr(files[0], "path", None)
        if not source_raw:
            self.warn("File picker returned no usable path for the selected file.")
            return
        target = self._selected_target()
        if target is None:
            self._show_target_dialog(source_raw)
        else:
            self._offer_add(source_raw, target)

    def _selected_target(self) -> Optional[LibraryTarget]:
        """Target for the selected dropdown entry, or None for "All libraries"."""
        key = self.library_dropdown.value
        if key in (None, "", "all"):
            return None
        try:
            index = int(key)
        except (TypeError, ValueError):
            return None
        return next((t for t in self.targets if t.index == index), None)

    def _queued_prompt(self, answers: List[str]) -> Callable[[str], str]:
        """Map actions.py's interactive ``prompt`` to GUI-collected answers.

        The GUI collects its answers up front (target dialog / overwrite
        / remove confirmations), so the prompt just drains the queue.
        Falling off the end cancels, mirroring the CLI's ""/c behaviour.
        """
        queue = list(answers)

        def prompt(message: str = "") -> str:
            if queue:
                return queue.pop(0)
            self.warn("Unexpected prompt — operation cancelled.")
            return "c"

        return prompt

    def _offer_add(self, source_raw: str, target: LibraryTarget) -> None:
        """Copy into ``target``; confirm first if the destination exists."""
        dest = target.buildplanner / Path(source_raw).name
        if dest.exists():
            self._show_overwrite_dialog(source_raw, target)
        else:
            # "n" is defensive: the overwrite prompt never fires when the
            # destination is absent, so the queued answer goes unused.
            self._run_add(source_raw, target, overwrite="n")

    def _run_add(self, source_raw: str, target: LibraryTarget, *, overwrite: str) -> None:
        prompt = self._queued_prompt([str(target.index), overwrite])
        ok = add_build(
            source_raw, self.targets, prompt=prompt, echo=self.echo, warn=self.warn
        )
        if ok:
            self.refresh()

    def _show_target_dialog(self, source_raw: str) -> None:
        """'All libraries' filter: ask which library receives the build."""
        if self.page is None:
            self.warn("Cannot show target dialog (no page bound).")
            return
        if not self.targets:
            self.warn("No library targets available.")
            return
        dropdown = ft.Dropdown(
            width=380,
            value=str(self.targets[0].index),
            options=[
                ft.DropdownOption(key=str(t.index), text=f"{t.index}) {t.root}")
                for t in self.targets
            ],
        )

        def on_add(event=None) -> None:
            self.page.pop_dialog()
            target = next(
                (t for t in self.targets if str(t.index) == dropdown.value), None
            )
            if target is not None:
                self._offer_add(source_raw, target)

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Add build — select target library"),
                content=ft.Column(
                    tight=True,
                    spacing=10,
                    controls=[
                        ft.Text(f"Source: {Path(source_raw).name}", selectable=True),
                        dropdown,
                    ],
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda e: self.page.pop_dialog()),
                    ft.FilledButton("Add", on_click=on_add),
                ],
            )
        )

    def _show_overwrite_dialog(self, source_raw: str, target: LibraryTarget) -> None:
        if self.page is None:
            self.warn("Cannot show overwrite dialog (no page bound).")
            return
        dest = target.buildplanner / Path(source_raw).name

        def on_overwrite(event=None) -> None:
            self.page.pop_dialog()
            self._run_add(source_raw, target, overwrite="y")

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Overwrite build?"),
                content=ft.Text(
                    f"{dest.name} already exists in {target.root}.\n"
                    "Replace it with the selected file?"
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda e: self.page.pop_dialog()),
                    ft.FilledButton(
                        "Overwrite", on_click=on_overwrite, bgcolor=ft.Colors.RED_900
                    ),
                ],
            )
        )

    def _confirm_remove(self, entry: BuildEntry) -> None:
        """Trashcan click: confirm, then delete via actions.remove_build."""
        if self.page is None:
            self.warn("Cannot show remove confirmation (no page bound).")
            return
        target = next((t for t in self.targets if t.index == entry.target_index), None)
        root_label = target.root if target else "<unknown target>"

        def on_remove(event=None) -> None:
            self.page.pop_dialog()
            self._remove_entry(entry)

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Remove build?"),
                content=ft.Text(
                    f"Remove {entry.name} from {root_label}?\n"
                    "The file will be deleted from disk."
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda e: self.page.pop_dialog()),
                    ft.FilledButton(
                        "Remove", on_click=on_remove, bgcolor=ft.Colors.RED_900
                    ),
                ],
            )
        )

    def _remove_entry(self, entry: BuildEntry) -> None:
        prompt = self._queued_prompt([str(entry.id), "y"])
        ok = remove_build(
            self.builds, self.targets, prompt=prompt, echo=self.echo, warn=self.warn
        )
        if ok:
            self.refresh()

    def refresh(self, event=None) -> None:
        """roadmap §2.2: rescan builds without restarting the app."""
        self.builds = scan_builds(self.targets)
        self._render_builds()
        plural = "y" if len(self.targets) == 1 else "ies"
        self.log.echo(
            f"Scanned {len(self.targets)} librar{plural}: "
            f"{len(self.builds)} build(s) found"
        )

    def _render_builds(self) -> None:
        visible = self.visible_builds()
        self.build_table.set_builds(visible)
        n = len(visible)
        self.build_count.value = (
            f"{n} build{'s' if n != 1 else ''}" if n else "No builds found"
        )
        if self.page is not None:
            self.page.update()

    # -- layout (roadmap §1.2) -----------------------------------------------

    def build_layout(self) -> ft.Control:
        app_bar = ft.AppBar(
            title=ft.Text("PoE2 Build Helper"),
            center_title=False,
            actions=[
                ft.IconButton(
                    icon=ft.Icons.REFRESH,
                    tooltip="Rescan build directories",
                    on_click=self.refresh,
                ),
            ],
        )

        sidebar = ft.Container(
            width=SIDEBAR_WIDTH,
            padding=12,
            content=ft.Column(
                controls=[
                    ft.Text("Library", weight=ft.FontWeight.BOLD),
                    self.library_dropdown,
                    ft.Divider(),
                    self.build_count,
                    self.add_build_button,
                ],
                spacing=10,
            ),
        )

        main_area = ft.Container(
            expand=True,
            padding=12,
            content=ft.Column(
                controls=[
                    ft.Text("Builds", weight=ft.FontWeight.BOLD),
                    ft.Column(
                        controls=[self.build_table.table],
                        expand=True,
                        scroll=ft.ScrollMode.AUTO,
                    ),
                ],
                spacing=8,
                expand=True,
            ),
        )

        log_pane = ft.Container(
            height=LOG_PANE_HEIGHT,
            padding=10,
            content=ft.Column(
                controls=[
                    ft.Text("Log", weight=ft.FontWeight.BOLD, size=12),
                    self.log.view,
                ],
                spacing=6,
            ),
        )

        return ft.Column(
            controls=[
                app_bar,
                ft.Row(
                    controls=[sidebar, ft.VerticalDivider(width=1), main_area],
                    expand=True,
                    spacing=0,
                ),
                ft.Divider(height=1),
                log_pane,
            ],
            spacing=0,
            expand=True,
        )


# -- entry points ---------------------------------------------------------------


def _default_discovery():
    """Resolve the default Steam vdf and discover targets (standalone mode).

    Returns ``(targets, vdf_path_str)``. A missing/unparseable vdf
    degrades to an empty target list — the shell still starts and warns
    via the alert system.
    """
    from .cli import resolve_default_vdf
    from .discovery import discover_library_targets
    from .vdf import VdfError, parse_library_paths

    vdf = resolve_default_vdf()
    if vdf is None:
        return [], None
    try:
        library_paths = parse_library_paths(vdf)
    except VdfError:
        return [], str(vdf)
    return discover_library_targets(library_paths), str(vdf)


def _start(page: ft.Page, targets: List[LibraryTarget], vdf_path: Optional[str]) -> BuildHelperApp:
    """Shared startup: theme, shell, IO bindings, initial scan."""
    page.title = "PoE2 Build Helper"
    page.theme_mode = ft.ThemeMode.DARK

    app = BuildHelperApp(targets, vdf_path)
    app.bind(page)
    page.add(app.build_layout())

    app.log.echo("PoE2 Build Helper started (Flet GUI).")
    if targets:
        app.refresh()
    else:
        app.alerts.warn(
            "No PoE2 libraries found — pass --vdf PATH or check your Steam installation."
        )
    return app


def main(page: ft.Page) -> None:
    """Standalone entry point: ``python -m poe2_build_helper.ui_flet``."""
    targets, vdf_path = _default_discovery()
    _start(page, targets, vdf_path)


def launch(targets: Optional[List[LibraryTarget]] = None, vdf_path: Optional[str] = None) -> None:
    """Start the GUI window (called by ``cli.main`` when ``--cli`` is absent)."""
    if targets is None:
        targets, vdf_path = _default_discovery()
    ft.run(lambda page: _start(page, targets, vdf_path))


if __name__ == "__main__":
    launch()