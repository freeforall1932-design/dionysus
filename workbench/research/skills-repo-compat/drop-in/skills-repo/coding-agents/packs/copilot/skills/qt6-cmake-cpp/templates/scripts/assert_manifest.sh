#!/usr/bin/env bash
# assert_manifest.sh — a SECOND, independent check that the package is whole.
# It also rejects path traversal and symlinks instead of trusting the packager.
#
# Usage: assert_manifest.sh <archive-or-staging-dir> <manifest-file>
# Exit 0 = every required file is present, non-empty, and contained; exit 1 otherwise.

set -euo pipefail

TARGET="${1:?usage: assert_manifest.sh <archive-or-staging-dir> <manifest-file>}"
MANIFEST="${2:?usage: assert_manifest.sh <archive-or-staging-dir> <manifest-file>}"


die() {
  echo "assert_manifest: $*" >&2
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
  case "$entry" in
    /*|\\*|[A-Za-z]:*) die "manifest/archive entry must be relative: $entry" ;;
  esac
  normalized=${entry//\\//}
  case "/$normalized/" in
    */../*) die "manifest/archive entry contains a parent component: $entry" ;;
  esac
}

canonical_dir() {
  (cd "$1" 2>/dev/null && pwd -P)
}

reject_symlinks() {
  local root="$1" link
  while IFS= read -r -d '' link; do
    die "package contains a symlink: $link"
  done < <(find "$root" -type l -print0)
}

validate_archive_members() {
  local members="$1" member
  while IFS= read -r member || [ -n "$member" ]; do
    member="${member%$'\r'}"
    [ -n "$member" ] || continue
    validate_manifest_entry "$member"
  done < "$members"
}

validate_checksum_paths() {
  local sums="$1" line prefix separator name
  while IFS= read -r line || [ -n "$line" ]; do
    [ -n "$line" ] || continue
    [ "${#line}" -ge 67 ] || die "malformed SHA256SUMS.txt line"
    prefix="${line:0:64}"
    [[ "$prefix" =~ ^[0-9a-fA-F]{64}$ ]] || die "malformed SHA256SUMS.txt line"
    separator="${line:64:2}"
    case "$separator" in
      "  "|" *") ;;
      *) die "malformed SHA256SUMS.txt separator" ;;
    esac
    name="${line:66}"
    validate_manifest_entry "$name"
  done < "$sums"
}

[ -f "$MANIFEST" ] || die "manifest does not exist: $MANIFEST"
MANIFEST="$(cd "$(dirname "$MANIFEST")" && pwd -P)/$(basename "$MANIFEST")"

ROOT=""
CLEANUP=""
MEMBERS=""
cleanup() {
  [ -z "$CLEANUP" ] || rm -rf -- "$CLEANUP"
  [ -z "$MEMBERS" ] || rm -f -- "$MEMBERS"
}
trap cleanup EXIT

if [ -d "$TARGET" ]; then
  ROOT="$(canonical_dir "$TARGET")" || die "cannot resolve target directory"
elif [ -f "$TARGET" ]; then
  ROOT="$(mktemp -d)"
  CLEANUP="$ROOT"
  MEMBERS="$(mktemp)"

  # Reject links and special files before extraction. Checking only after
  # unzip returns is too late on archive layouts that can write through a
  # previously extracted link. Python gives us the exact Unix mode; zipinfo is
  # a fail-closed fallback for minimal systems.
  PY=""
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
  done
  if [ -n "$PY" ]; then
    if ! "$PY" - "$TARGET" <<'PY'
import stat
import sys
import zipfile

with zipfile.ZipFile(sys.argv[1]) as archive:
    for info in archive.infolist():
        kind = stat.S_IFMT(info.external_attr >> 16)
        if kind == stat.S_IFLNK or (
            kind and kind not in (stat.S_IFREG, stat.S_IFDIR)
        ):
            raise SystemExit(
                f"unsafe archive member (symlink or special file): {info.filename}"
            )
PY
    then
      die "archive contains a symlink or special file; refusing extraction"
    fi
  elif command -v zipinfo >/dev/null 2>&1; then
    # zipinfo prints one entry per line with a version in field two. Accept
    # regular files, directories, and entries with no encoded Unix type (the
    # latter are ordinary files to unzip). Reject explicit symlinks, FIFOs,
    # sockets, devices, and unknown special types before extraction.
    if ! zipinfo -l "$TARGET" | awk '
      $2 ~ /^[0-9]+\.[0-9]+$/ {
        kind = substr($1, 1, 1)
        if (kind != "-" && kind != "d" && kind != "?") bad = 1
      }
      END { exit bad ? 1 : 0 }
    '; then
      die "archive contains a symlink or special file; refusing extraction"
    fi
  else
    die "cannot validate archive member types without Python or zipinfo"
  fi

  if command -v unzip >/dev/null 2>&1; then
    # Validate member names before extraction, not just manifest entries after
    # extraction. This keeps a hostile archive from becoming a Zip Slip input.
    unzip -Z1 "$TARGET" > "$MEMBERS" || die "cannot list archive"
    validate_archive_members "$MEMBERS"
    unzip -q "$TARGET" -d "$ROOT" || die "cannot extract archive"
  else
    PY=""
    for candidate in python3 python; do
      if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
    done
    [ -n "$PY" ] || die "neither unzip nor python is available to read the archive"
    "$PY" - "$TARGET" "$ROOT" <<'PY'
import stat
import sys
import zipfile

archive, root = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(archive) as zf:
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        parts = name.split("/")
        if (
            name.startswith("/")
            or (len(name) >= 2 and name[0].isalpha() and name[1] == ":")
            or ".." in parts
            or stat.S_ISLNK(info.external_attr >> 16)
        ):
            raise SystemExit(f"unsafe archive member: {info.filename}")
    zf.extractall(root)
PY
  fi
else
  die "neither a directory nor an archive: $TARGET"
fi

ROOT="$(canonical_dir "$ROOT")" || die "cannot resolve extraction root"
reject_symlinks "$ROOT"

missing=0
count=0
while IFS= read -r entry || [ -n "$entry" ]; do
  # A manifest edited on Windows has CRLF endings; accept that edit without
  # allowing the stray CR to become part of a path.
  entry="${entry%$'\r'}"
  case "$entry" in
    ""|\#*) continue ;;
  esac
  count=$((count + 1))
  validate_manifest_entry "$entry"

  present=""
  unsafe=0
  for candidate in "$ROOT/$entry" "$ROOT/$entry.exe"; do
    if [ -L "$candidate" ]; then
      echo "assert_manifest: unsafe symlink $candidate" >&2
      unsafe=1
      break
    fi
    if [ -f "$candidate" ]; then
      present="$candidate"
      break
    fi
  done
  if [ "$unsafe" -ne 0 ]; then
    missing=$((missing + 1))
    continue
  fi
  if [ -z "$present" ]; then
    echo "assert_manifest: missing $entry" >&2
    missing=$((missing + 1))
    continue
  fi

  resolved_parent=$(canonical_dir "$(dirname "$present")") || die "cannot resolve $entry"
  resolved="$resolved_parent/$(basename "$present")"
  if ! path_within "$ROOT" "$resolved"; then
    echo "assert_manifest: entry escapes package root: $entry" >&2
    missing=$((missing + 1))
  elif [ ! -s "$resolved" ]; then
    echo "assert_manifest: empty $entry" >&2
    missing=$((missing + 1))
  fi
done < "$MANIFEST"

if [ "$count" -eq 0 ]; then
  die "the manifest lists no required files; an empty manifest proves nothing"
fi
if [ "$missing" -ne 0 ]; then
  die "$missing of $count required file(s) missing, unsafe, or empty"
fi

# If the package carries its own checksum list, validate every referenced path
# before asking sha256sum to read it, then verify the digests.
SUMS="$ROOT/SHA256SUMS.txt"
if [ -f "$SUMS" ]; then
  validate_checksum_paths "$SUMS"
  if ! ( cd "$ROOT" && sha256sum --quiet --check SHA256SUMS.txt ); then
    die "the package's own checksums (SHA256SUMS.txt) do not verify"
  fi
  echo "assert_manifest: the package's internal checksums verify"
fi

echo "assert_manifest: $count required file(s) present, contained, and non-empty"
