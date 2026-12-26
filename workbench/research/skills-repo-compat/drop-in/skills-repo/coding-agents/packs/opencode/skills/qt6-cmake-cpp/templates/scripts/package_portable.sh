#!/usr/bin/env bash
# package_portable.sh — stage a portable package from a build tree, fail closed.
#
# Contract (references/packaging.md §3):
#   1. stage into a FRESH, private directory — never into a directory that may
#      already contain a previous release;
#   2. copy from a MANIFEST (an explicit list of required files). A missing or
#      empty required file is an error: exit non-zero, no archive produced;
#   3. record the source revision and the toolchain versions into the package
#      (BUILD_INFO.txt), so an artifact can be tied to its commit later;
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

[ -d "$BUILD_DIR" ] || die "build directory does not exist: $BUILD_DIR"
[ -f "$MANIFEST" ] || die "manifest does not exist: $MANIFEST"

# Resolve to absolute paths: the archive is written after a `cd` into the
# staging directory, and a relative path would then land in the wrong place.
mkdir -p "$OUTPUT_DIR"
BUILD_DIR="$(cd "$BUILD_DIR" && pwd)"
OUTPUT_DIR="$(cd "$OUTPUT_DIR" && pwd)"
MANIFEST="$(cd "$(dirname "$MANIFEST")" && pwd)/$(basename "$MANIFEST")"

STAGING="$OUTPUT_DIR/staging"
rm -rf "$STAGING"
mkdir -p "$STAGING"

# ---- 2. copy from the manifest, failing closed on anything missing or empty
while IFS= read -r entry || [ -n "$entry" ]; do
  case "$entry" in
    ""|\#*) continue ;;
  esac

  source_path="$BUILD_DIR/$entry"
  [ -f "$source_path" ] || die "required file missing from the build tree: $entry"
  [ -s "$source_path" ] || die "required file is empty: $entry"

  mkdir -p "$STAGING/$(dirname "$entry")"
  cp "$source_path" "$STAGING/$entry"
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
rm -f "$ARCHIVE"
( cd "$STAGING" && zip -r -q "$ARCHIVE" . )
cp "$STAGING/SHA256SUMS.txt" "$OUTPUT_DIR/SHA256SUMS.txt"

echo "package_portable: archive $ARCHIVE"
echo "package_portable: checksums $OUTPUT_DIR/SHA256SUMS.txt"
