#!/usr/bin/env bash
# Bootstrap the Kazusa workspace: pinned upstream source + overlay deps + offline checks.
#
# Run from anywhere:
#   bash workbench/projects/kazusa/scripts/bootstrap.sh
#
# Known sandbox gate (see README.md "Runtime gate status"): the *upstream*
# `npm ci` is blocked by an `openclaw` GitHub release tarball. This script
# therefore initializes the pinned upstream source submodule and installs only
# the self-contained Dionysus overlay dependencies.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KAZUSA="$(cd "$HERE/.." && pwd)"
ROOT="$(cd "$KAZUSA/../../.." && pwd)"
PINNED="158ef70454b8beaa323fa1bcc02884b465de5d8a"

echo "==> Initializing pinned upstream submodule ($PINNED)"
git -C "$ROOT" submodule update --init --recursive
HEAD_REV="$(git -C "$KAZUSA/upstream" rev-parse HEAD)"
if [ "$HEAD_REV" != "$PINNED" ]; then
  echo "ERROR: upstream HEAD $HEAD_REV != pinned $PINNED" >&2
  exit 1
fi
echo "    upstream at $HEAD_REV"

echo "==> Installing overlay dependencies (overlay/package-lock.json)"
(cd "$KAZUSA/overlay" && npm ci)

echo "==> Running offline checks"
make -C "$KAZUSA" check
