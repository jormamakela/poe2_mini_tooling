# PoE2 Build Helper

A CLI/TUI helper for Path of Exile 2 `.build` files under Proton. Discovers Steam library targets and lists `.build` files; add/remove actions are performed only after explicit confirmation.

## QuickStart
```
git clone https://github.com/jormamakela/poe2_mini_tooling.git
cd python_poe2_build_helper
pip install -e .
python -m poe2_build_helper.cli
```

## Installation

0. Clone the repo.
   ```git clone git@github.com:jormamakela/poe2_mini_tooling.git```
2. Create and activate a virtual environment.
3. Install the package in editable mode:
   ```bash
   pip install -e .
   ```
   This will install all dependencies, including `flet` for GUI support.


## Usage

### CLI Mode (Default)
To run in the standard interactive terminal mode (TUI), use:
```bash
python -m poe2_build_helper.cli
```

Alternatively, if you have a GUI configured, you can force CLI mode with:
```bash
python -m poe2_build_helper.cli --cli
```

### Flet GUI Mode
If you have `flet` installed and omit the `--cli` flag, the tool will launch a modern desktop GUI.

```bash
python -m poe2_build_helper.cli
```

> **Note:** If you are developing the GUI, ensure you have `flet` installed in your environment: `pip install flet`

---

## Future: Flet Integration Plan

The core logic is designed to be GUI-agnostic. By using injectable `prompt`, `echo`, and `warn` callables in `actions.py`, we can swap out the terminal `input()` and `print()` for Flet's interactive components.

### Implementation Concept

1.  **Discovery & Data:** Use the existing `discovery.py` to find library targets and build entries.
2.  **The GUI Shell:** A Flet `View` containing:
    *   A `DataTable` to display the list of `.build` files.
    *   Action buttons (Add, Remove) in an `AppBar` or `FloatingActionButton`.
    *   A `ListView` to show logs/status (replacing the current `echo` output).
3.  **Interactivity via Injection:**
    *   **`echo` (Log/Status):** Map this to updating a `ListView` or a `Text` widget in Flet.
    *   **`warn` (Alerts):** Map this to a `SnackBar` or a `AlertDialog`.
    *   **`prompt` (User Input):** Map this to a `Modeless Dialog` containing a `TextField` and confirmation buttons.

### Example Snippet (Conceptual)
```python
import flet as ft
from poe2_build_helper.actions import add_build

def main(page: ft.Page):
    page.title = "PoE2 Build Helper"
    
    def gui_echo(msg):
        # Append to a log list in the UI
        log_list.controls.append(ft.Text(msg))
        page.update()

    def gui_prompt(msg):
        # This would ideally trigger an async dialog
        # For concept: we use a simple text field value
        return input_field.value 

    # ... setup UI components ...
    
    def on_add_click(e):
        add_build(input_field.value, targets, prompt=gui_prompt, echo=gui_echo)

    page.add(input_field, ft.ElevatedButton("Add", on_click=on_add_click), log_list)

ft.app(target=main)
```
