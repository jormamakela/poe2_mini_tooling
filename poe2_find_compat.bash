#!/usr/bin/env bash
#
# poe2_find_compat.bash
#
# Find and list every Steam library's Path of Exile 2 compatdata directory
# (steamapps/compatdata/2694490). Prints paths only — no further actions.
#
# Usage:
#   ./poe2_find_compat.bash
#
# Test hook:
#   LIBRARYFOLDERS_VDF=/path/to/fake.vdf ./poe2_find_compat.bash
#
set -euo pipefail

COMPAT_SUFFIX="steamapps/compatdata/2694490"

VDF_CANDIDATES=(
  "$HOME/.local/share/Steam/steamapps/libraryfolders.vdf"
  "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/libraryfolders.vdf"
)

vdfs=()
if [[ -n "${LIBRARYFOLDERS_VDF:-}" ]]; then
  [[ -f "$LIBRARYFOLDERS_VDF" ]] || { echo "error: LIBRARYFOLDERS_VDF not found: $LIBRARYFOLDERS_VDF" >&2; exit 1; }
  vdfs+=("$LIBRARYFOLDERS_VDF")
else
  for vdf in "${VDF_CANDIDATES[@]}"; do
    [[ -f "$vdf" ]] && vdfs+=("$vdf")
  done
fi

if (( ${#vdfs[@]} == 0 )); then
  echo "error: no libraryfolders.vdf found in any known Steam location." >&2
  exit 1
fi

mapfile -t LIB_PATHS < <(
  for vdf in "${vdfs[@]}"; do
    { grep '"path"' "$vdf" || true; } \
      | sed 's/.*"path"[[:space:]]*"\([^"]*\)".*/\1/'
  done | sort | uniq
)

declare -a COMPAT_DIRS=()
for lib in "${LIB_PATHS[@]}"; do
  [[ -d "$lib/$COMPAT_SUFFIX" ]] && COMPAT_DIRS+=("$lib/$COMPAT_SUFFIX")
done

echo "Found POE2 compatdata paths:"
echo "--------------------------------------------------"
for d in "${COMPAT_DIRS[@]}"; do
  echo "$d"
done
echo "--------------------------------------------------"