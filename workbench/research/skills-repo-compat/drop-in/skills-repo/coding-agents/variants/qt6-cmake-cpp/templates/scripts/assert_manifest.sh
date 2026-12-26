#!/usr/bin/env bash
# assert_manifest.sh — a SECOND, independent check that the package is whole.
#
# The packaging script already fails closed; this one re-checks the produced
# archive from the outside, so a bug in the packager cannot hide a missing
# file. It unpacks the archive into a temporary directory and asserts that
# every manifest entry exists there and is not empty.
#
# Usage: assert_manifest.sh <archive-or-staging-dir> <manifest-file>
#
# Exit 0 = every required file is present and non-empty. Exit 1 = not.

set -euo pipefail

TARGET="${1:?usage: assert_manifest.sh <archive-or-staging-dir> <manifest-file>}"
MANIFEST="${2:?usage: assert_manifest.sh <archive-or-staging-dir> <manifest-file>}"

die() {
  echo "assert_manifest: $*" >&2
  exit 1
}

[ -f "$MANIFEST" ] || die "manifest does not exist: $MANIFEST"

ROOT=""
CLEANUP=""
if [ -d "$TARGET" ]; then
  ROOT="$TARGET"
elif [ -f "$TARGET" ]; then
  ROOT="$(mktemp -d)"
  CLEANUP="$ROOT"
  unzip -q "$TARGET" -d "$ROOT"
else
  die "neither a directory nor an archive: $TARGET"
fi

cleanup() {
  if [ -n "$CLEANUP" ]; then rm -rf "$CLEANUP"; fi
}
trap cleanup EXIT

missing=0
count=0
while IFS= read -r entry || [ -n "$entry" ]; do
  case "$entry" in
    ""|\#*) continue ;;
  esac
  count=$((count + 1))
  if [ ! -f "$ROOT/$entry" ]; then
    echo "assert_manifest: missing $entry" >&2
    missing=$((missing + 1))
  elif [ ! -s "$ROOT/$entry" ]; then
    echo "assert_manifest: empty $entry" >&2
    missing=$((missing + 1))
  fi
done < "$MANIFEST"

if [ "$count" -eq 0 ]; then
  die "the manifest lists no required files; an empty manifest proves nothing"
fi

if [ "$missing" -ne 0 ]; then
  die "$missing of $count required files are missing or empty"
fi

# If the package carries its own checksum list, verify it too: a package that
# was corrupted in transit must not be reported as whole.
SUMS="$ROOT/SHA256SUMS.txt"
if [ -f "$SUMS" ]; then
  if ! ( cd "$ROOT" && sha256sum --quiet --check SHA256SUMS.txt ); then
    die "the package's own checksums (SHA256SUMS.txt) do not verify"
  fi
  echo "assert_manifest: the package's internal checksums verify"
fi

echo "assert_manifest: $count required file(s) present and non-empty"
