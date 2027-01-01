#!/usr/bin/env bash
# Prepare the real Kazusa harness with the complete Kivotos world package.
#
# This is deliberately NOT the offline overlay's fictional MiniatureWorld.
# It uses Kazusa's existing world importer and the registry's exact commit;
# no Kazusa source changes and no world files are copied into Dionysus.
#
# Run on the owner machine after bootstrap.sh and `npm ci` in the fork:
#   bash workbench/projects/kazusa/scripts/kivotos_miniature.sh
#   bash workbench/projects/kazusa/scripts/kivotos_miniature.sh --run
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KAZUSA="$(cd "$HERE/.." && pwd)"
FORK="${KAZUSA_FORK_DIR:-$KAZUSA/fork}"
FORK_PIN="6dfdbc2b057aedb3cd97a135a773835aff70c3f1"
WORLD_PAGE="https://openrp.ai/breados17/cute-and-funny-world-of-kivotos"
WORLD_REPOSITORY="https://github.com/openrp-worlds/kazusa-cute-and-funny-world-of-kivotos.git"
WORLD_TAG="v1.0.0"
WORLD_COMMIT="949b60d7e7d6dfd042f0e0dc69cadae3b49adf5f"
WORLD_DIR="$FORK/apps/kazusa/world"

usage() {
  echo "usage: $0 [--run]" >&2
  echo "  prepare the pinned Kazusa + Kivotos world (default), or start Kazusa with --run" >&2
}

if [[ $# -gt 1 || ($# -eq 1 && "$1" != "--run") ]]; then
  usage
  exit 2
fi

if [[ ! -f "$FORK/scripts/world.mjs" ]]; then
  echo "Missing Kazusa fork at $FORK" >&2
  echo "Run: bash workbench/projects/kazusa/scripts/bootstrap.sh" >&2
  exit 1
fi
if [[ ! -d "$FORK/node_modules" ]]; then
  echo "Kazusa dependencies are not installed in $FORK" >&2
  echo "Run: cd $FORK && npm ci" >&2
  exit 1
fi

FORK_REV="$(git -C "$FORK" rev-parse HEAD)"
if [[ "$FORK_REV" != "$FORK_PIN" ]]; then
  echo "Kazusa fork is at $FORK_REV, expected $FORK_PIN" >&2
  echo "Update FORK_PIN deliberately after reviewing the new harness." >&2
  exit 1
fi
if [[ -f "$WORLD_DIR/openclaw.json" ]]; then
  echo "A Kazusa world is already set up at $WORLD_DIR" >&2
  echo "Refusing to replace it; use a fresh checkout or back it up first." >&2
  exit 1
fi

# The registry entry names both the repository and the exact release commit.
# Kazusa's cloneRegistryWorld verifies that commit before checking out play.
echo "==> Importing Kivotos $WORLD_TAG at $WORLD_COMMIT"
echo "    harness: $FORK_REV"
echo "    world:   $WORLD_REPOSITORY"
(
  cd "$FORK"
  node scripts/world.mjs clone "$WORLD_PAGE"
)

ACTUAL_REV="$(git -C "$WORLD_DIR" rev-parse play)"
ACTUAL_ORIGIN="$(git -C "$WORLD_DIR" remote get-url origin)"
if [[ "$ACTUAL_REV" != "$WORLD_COMMIT" ]]; then
  echo "World revision mismatch: got $ACTUAL_REV, expected $WORLD_COMMIT" >&2
  exit 1
fi
if [[ "$ACTUAL_ORIGIN" != "$WORLD_REPOSITORY" ]]; then
  echo "World origin mismatch: got $ACTUAL_ORIGIN" >&2
  exit 1
fi

node --input-type=module -e '
  import { readFileSync } from "node:fs";
  const file = process.argv[1];
  const pkg = JSON.parse(readFileSync(file, "utf8"));
  if (pkg.name !== "cute-and-funny-world-of-kivotos" || pkg.version !== "1.0.0") {
    throw new Error(`unexpected world manifest: ${pkg.name}@${pkg.version}`);
  }
  console.log(`    package: ${pkg.name}@${pkg.version}`);
' "$WORLD_DIR/package.json"

echo "==> Ready: $WORLD_DIR (play=$ACTUAL_REV)"
echo "    The complete world package is in the ignored Kazusa fork checkout."
if [[ $# -eq 1 ]]; then
  (cd "$FORK" && npm run dev)
else
  echo "    Start it with: cd $FORK && npm run dev"
fi
