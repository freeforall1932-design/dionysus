#!/usr/bin/env bash
# Bootstrap the Kazusa workspace: pinned upstream source + overlay deps + offline checks.
#
# Run from anywhere:
#   bash workbench/projects/kazusa/scripts/bootstrap.sh
#
# Known environment gate: the fork's `npm ci` needs the `openclaw` GitHub
# release tarball, which this environment cannot fetch (TLS to GitHub release
# assets). The fork is still cloned whole. Install it on the owner machine, or
# in CI: `.github/workflows/kazusa-fork-gate.yml` job `full-repo-docker` builds
# the repo's own Dockerfile, which reaches that tarball and runs the repo's
# whole vitest suite + scripts/verify-image.sh.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KAZUSA="$(cd "$HERE/.." && pwd)"
ROOT="$(cd "$KAZUSA/../../.." && pwd)"
PINNED="158ef70454b8beaa323fa1bcc02884b465de5d8a"          # reference submodule
FORK_URL="https://github.com/freeforall1932-design/kazusa-fork.git"
FORK_PIN="6dfdbc2b057aedb3cd97a135a773835aff70c3f1"        # the app you run

echo "==> Initializing pinned upstream submodule ($PINNED)"
git -C "$ROOT" submodule update --init --recursive
HEAD_REV="$(git -C "$KAZUSA/upstream" rev-parse HEAD)"
if [ "$HEAD_REV" != "$PINNED" ]; then
  echo "ERROR: upstream HEAD $HEAD_REV != pinned $PINNED" >&2
  exit 1
fi
echo "    upstream at $HEAD_REV"

echo "==> Fetching the owner fork (whole repo, gitignored) at $FORK_PIN"
if [ ! -d "$KAZUSA/fork/.git" ]; then
  git clone --no-checkout "$FORK_URL" "$KAZUSA/fork"
fi
git -C "$KAZUSA/fork" fetch --depth 1 origin "$FORK_PIN" 2>/dev/null || true
git -C "$KAZUSA/fork" checkout --detach "$FORK_PIN"
FORK_REV="$(git -C "$KAZUSA/fork" rev-parse HEAD)"
if [ "$FORK_REV" != "$FORK_PIN" ]; then
  echo "ERROR: fork HEAD $FORK_REV != pinned $FORK_PIN" >&2
  exit 1
fi
echo "    fork at $FORK_REV (full checkout, gitignored: workbench/projects/kazusa/fork/)"

echo "==> Installing overlay dependencies (overlay/package-lock.json)"
(cd "$KAZUSA/overlay" && npm ci)

echo "==> Running offline checks"
make -C "$KAZUSA" check
