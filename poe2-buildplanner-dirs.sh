#!/usr/bin/env bash
#
# poe2-buildplanner-dirs.sh
#
# Locate every Steam library's Path of Exile 2 compatdata directory and print
# ready-to-run commands to create the BuildPlanner folder and move files into it.
#
# Usage:
#   ./poe2-buildplanner-dirs.sh [APPID]        # APPID defaults to 2694490 (PoE 2)
#
# Test hook:
#   LIBRARYFOLDERS_VDF=/path/to/fake.vdf ./poe2-buildplanner-dirs.sh
#
set -euo pipefail

APPID="${1:-2694490}"

VDF_CANDIDATES=(
  "$HOME/.local/share/Steam/steamapps/libraryfolders.vdf"
  "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/libraryfolders.vdf"
)

COMPAT_SUFFIX="steamapps/compatdata/$APPID"
DOCS_SUFFIX="pfx/drive_c/users/steamuser/Documents/My Games/Path of Exile 2/BuildPlanner/"

# ---------------------------------------------------------------------------
# Globally accessible array: every compatdata/<appid> directory found.
# (Bash arrays can't be exported across processes; 'declare -p POE2_COMPAT_DIRS'
#  is the serialization hook if a subprocess ever needs them.)
# ---------------------------------------------------------------------------
declare -a POE2_COMPAT_DIRS=()

# --- Step 1: gather library root paths from every libraryfolders.vdf that exists
vdfs=()
if [[ -n "${LIBRARYFOLDERS_VDF:-}" ]]; then
  # Test override: use a single fixture VDF.
  [[ -f "$LIBRARYFOLDERS_VDF" ]] || { echo "error: LIBRARYFOLDERS_VDF not found: $LIBRARYFOLDERS_VDF" >&2; exit 1; }
  vdfs+=("$LIBRARYFOLDERS_VDF")
else
  for vdf in "${VDF_CANDIDATES[@]}"; do
    [[ -f "$vdf" ]] && vdfs+=("$vdf")
  done
fi

if (( ${#vdfs[@]} == 0 )); then
  echo "error: no libraryfolders.vdf found in any known Steam location." >&2
  echo "       looked in:" >&2
  printf '         %s\n' "${VDF_CANDIDATES[@]}" >&2
  exit 1
fi

# grep the "path" key, extract the bare path (sed anchors on the key so it
# works whether or not the entry id shares the line; spaces stay intact),
# then sort | uniq to dedupe across multiple VDFs.
mapfile -t LIB_PATHS < <(
  for vdf in "${vdfs[@]}"; do
    { grep '"path"' "$vdf" || true; } \
      | sed 's/.*"path"[[:space:]]*"\([^"]*\)".*/\1/'
  done | sort | uniq
)

if (( ${#LIB_PATHS[@]} == 0 )); then
  echo "warning: no library paths found in: ${vdfs[*]}" >&2
  exit 0
fi

# --- Step 2: check each library for steamapps/compatdata/<appid>
for lib in "${LIB_PATHS[@]}"; do
  candidate="$lib/$COMPAT_SUFFIX"
  if [[ -d "$candidate" ]]; then
    POE2_COMPAT_DIRS+=("$candidate")
  fi
done

# --- Step 3: print the stored array
echo "Found ${#POE2_COMPAT_DIRS[@]} compatdata director$( (( ${#POE2_COMPAT_DIRS[@]} == 1 )) && echo 'y' || echo 'ies') for AppID $APPID:"
for d in "${POE2_COMPAT_DIRS[@]}"; do
  echo "  $d"
done

if (( ${#POE2_COMPAT_DIRS[@]} == 0 )); then
  echo "warning: none of the registered libraries contain steamapps/compatdata/$APPID." >&2
  exit 0
fi

# --- Step 4: mkdir -p commands (spaces escaped via printf %q)
echo
echo "--------------------------------------------------"
echo "# Create the BuildPlanner directory in each location:"
for d in "${POE2_COMPAT_DIRS[@]}"; do
  printf 'mkdir -p %s\n' "$(printf '%q' "$d/$DOCS_SUFFIX")"
done

# --- Step 5: mv hint per entry
echo
echo "--------------------------------------------------"
for d in "${POE2_COMPAT_DIRS[@]}"; do
  printf 'To copy or move a file to the builds, use: mv (filePath) %s\n' \
    "$(printf '%q' "$d/$DOCS_SUFFIX")"
done