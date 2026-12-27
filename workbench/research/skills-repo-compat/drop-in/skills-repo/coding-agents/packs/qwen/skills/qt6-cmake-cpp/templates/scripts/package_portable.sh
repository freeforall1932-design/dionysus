#!/usr/bin/env bash
# package_portable.sh — stage a portable package from a build tree, fail closed.
#
# Contract (references/packaging.md §3):
#   1. stage into a FRESH, private directory — never into a directory that may
#      already contain a previous release;
#   2. copy from a MANIFEST (an explicit list of required files). A missing or
#      empty required file is an error: exit non-zero, no archive produced;
#   3. record the source revision and the toolchain versions into the package
#      (BUILD_INFO.txt), so an artifact can be tied to its commit again;
#   4. produce the archive and a SHA256SUMS file.
#
# Usage: package_portable.sh <build-dir> <output-dir> <manifest-file>
#
# The manifest is one required path per line, relative to the staging root.
# Blank lines and lines starting with '#' are ignored.

set -euo pipefail

BUILD_DIR="${1:?usage: package_portable.sh <build-dir> <output-dir> <manifest-file>}"
OUTPUT_DIR="${2:?usage: package_portable.sh <build-dir> <output-dir> <manifest-file>}"
MANIFEST="${3:?usage: package_portable.sh <build-dir> <output-dir> <manifest-file>}"
ARCHIVE_NAME="${4:-package-portable}"


die() {
  echo "package_portable: $*" >&2
  exit 1
}

path_within() {
  local root="$1" candidate="$2"
  if [ "$root" = "/" ]; then
    case "$candidate" in
      /*) return 0 ;;
      *) return 1 ;;
    esac
  fi
  case "$candidate" in
    "$root"|"$root"/*) return 0 ;;
    *) return 1 ;;
  esac
}

validate_manifest_entry() {
  local entry="$1" normalized
  # Manifest paths are relative POSIX-style paths even when the build runs on
  # Windows. Reject drive/UNC paths and parent components in either separator
  # style before using the entry in a filesystem path.
  case "$entry" in
    /*|\\*|[A-Za-z]:*) die "manifest entry must be relative: $entry" ;;
  esac
  normalized=${entry//\\//}
  case "/$normalized/" in
    */../*) die "manifest entry contains a parent component: $entry" ;;
  esac
}

canonical_dir() {
  (cd "$1" 2>/dev/null && pwd -P)
}

# Set RESOLVED_SOURCE without using a command substitution, so die() exits the
# main script rather than only a subshell.
resolve_source() {
  local candidate="$1" parent base resolved_parent
  RESOLVED_SOURCE=""
  if [ -L "$candidate" ]; then
    die "refusing to package a symlink: $candidate"
  fi
  [ -f "$candidate" ] || return 1
  parent=$(dirname "$candidate")
  base=$(basename "$candidate")
  if ! resolved_parent=$(canonical_dir "$parent"); then
    return 1
  fi
  RESOLVED_SOURCE="$resolved_parent/$base"
  if ! path_within "$BUILD_DIR" "$RESOLVED_SOURCE"; then
    die "source escapes the build directory: $candidate"
  fi
}

[ -d "$BUILD_DIR" ] || die "build directory does not exist: $BUILD_DIR"
[ -f "$MANIFEST" ] || die "manifest does not exist: $MANIFEST"
case "$ARCHIVE_NAME" in
  ""|"."|".."|*/*|*\\*) die "archive name must be one filename" ;;
esac

# Resolve to absolute, physical paths: the archive is written after a `cd` into
# the staging directory, and a relative path would then land in the wrong place.
mkdir -p "$OUTPUT_DIR"
BUILD_DIR="$(canonical_dir "$BUILD_DIR")" || die "cannot resolve build directory"
OUTPUT_DIR="$(canonical_dir "$OUTPUT_DIR")" || die "cannot resolve output directory"
MANIFEST="$(cd "$(dirname "$MANIFEST")" && pwd -P)/$(basename "$MANIFEST")"

STAGING="$OUTPUT_DIR/staging"
rm -rf -- "$STAGING"
mkdir -p -- "$STAGING"
STAGING="$(canonical_dir "$STAGING")" || die "cannot resolve staging directory"

# ---- 2. copy from the manifest, failing closed on anything missing or empty
while IFS= read -r entry || [ -n "$entry" ]; do
  # A manifest edited on Windows has CRLF endings, and the stray CR would
  # become part of the file name: the packager must accept that edit.
  entry="${entry%$'\r'}"
  case "$entry" in
    ""|\#*) continue ;;
  esac
  validate_manifest_entry "$entry"

  source_path="$BUILD_DIR/$entry"
  staged_name="$entry"
  if [ ! -f "$source_path" ] && [ -f "$BUILD_DIR/$entry.exe" ]; then
    # Windows names executables with an .exe suffix. The manifest stays
    # platform-independent: the same list works on both lanes, and the
    # packaged file keeps the name it had in the build tree.
    source_path="$BUILD_DIR/$entry.exe"
    staged_name="$entry.exe"
  fi
  if ! resolve_source "$source_path"; then
    die "required file missing from the build tree: $entry"
  fi
  [ -s "$RESOLVED_SOURCE" ] || die "required file is empty: $entry"

  destination="$STAGING/$staged_name"
  destination_dir=$(dirname "$destination")
  mkdir -p "$destination_dir" || die "cannot create staging directory for: $entry"
  resolved_destination_dir=$(canonical_dir "$destination_dir") || die "cannot resolve staging path: $entry"
  if ! path_within "$STAGING" "$resolved_destination_dir"; then
    die "staging destination escapes the staging directory: $entry"
  fi
  if [ -L "$destination" ]; then
    die "refusing to overwrite a staging symlink: $entry"
  fi
  cp "$RESOLVED_SOURCE" "$destination" || die "could not stage: $entry"
done < "$MANIFEST"

# ---- 3. record where this package came from
{
  echo "revision: $(git -C "$(dirname "$0")" rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "built: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "cmake: $(cmake --version 2>/dev/null | head -n 1 || echo unknown)"
  echo "compiler: $(${CXX:-c++} --version 2>/dev/null | head -n 1 || echo unknown)"
  echo "manifest: $MANIFEST"
} > "$STAGING/BUILD_INFO.txt"

# ---- 4. archive + checksums
#
# The checksums are computed FIRST so the archive contains its own manifest of
# contents; a consumer can then verify the package after extraction.
( cd "$STAGING" && find . -type f ! -name SHA256SUMS.txt -print0 \
    | sort -z \
    | xargs -0 sha256sum > SHA256SUMS.txt )

ARCHIVE="$OUTPUT_DIR/${ARCHIVE_NAME}.zip"
rm -f -- "$ARCHIVE"
if command -v zip >/dev/null 2>&1; then
  ( cd "$STAGING" && zip -r -q "$ARCHIVE" . )
else
  # Not every machine has zip (some Windows CI images do not). Python's
  # zipfile produces the same archive layout, and a CI job that can run the
  # lint step can run python.
  PY=""
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
  done
  [ -n "$PY" ] || die "neither zip nor python is available to build the archive"
  "$PY" - "$STAGING" "$ARCHIVE" <<'PY'
import os
import sys
import zipfile

root, archive = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
    for base, _dirs, files in os.walk(root):
        for name in sorted(files):
            path = os.path.join(base, name)
            if os.path.islink(path):
                raise SystemExit(f"refusing to archive symlink: {path}")
            zf.write(path, os.path.relpath(path, root))
PY
fi
cp "$STAGING/SHA256SUMS.txt" "$OUTPUT_DIR/SHA256SUMS.txt"

echo "package_portable: archive $ARCHIVE"
echo "package_portable: checksums $OUTPUT_DIR/SHA256SUMS.txt"
