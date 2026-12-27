#!/usr/bin/env bash
# test_packaging.sh — prove that the packaging guard can FAIL.
#
# A packaging script that only ever succeeds proves nothing. This test drives
# the happy path and then four negative paths, asserting that each one fails
# loudly and leaves no usable artifact behind.
#
# Usage: bash scripts/test_packaging.sh
#
# Requires: bash, zip, unzip, sha256sum.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fail() { echo "FAIL: $*"; exit 1; }
pass() { echo "ok   $*"; }

cd "$WORK"

# ---- a build tree with everything the manifest asks for
mkdir -p build
printf 'binary\n' > build/MyApp
printf 'binary\n' > build/app-cli
printf 'binary\n' > build/fake_engine_ok
printf 'MIT\n' > build/LICENSE
cat > package-manifest.txt <<'EOF'
MyApp
app-cli
fake_engine_ok
LICENSE
EOF

bash "$SCRIPT_DIR/package_portable.sh" build dist package-manifest.txt > pack.log 2>&1 \
  || { cat pack.log; fail "the happy path must succeed"; }
[ -f dist/package-portable.zip ] || fail "no archive was produced"
pass "the happy path produces an archive"

bash "$SCRIPT_DIR/assert_manifest.sh" dist/package-portable.zip package-manifest.txt > assert.log 2>&1 \
  || { cat assert.log; fail "the manifest assertion must pass on a whole package"; }
pass "the manifest assertion passes on a whole package"

# ---- the archive carries its own checksum list
# Listing goes through unzip when it exists and through python when it does
# not, so this test runs on the same machines as the scripts themselves.
list_archive() {
  if command -v unzip >/dev/null 2>&1; then
    unzip -l "$1"
  else
    for candidate in python3 python; do
      if command -v "$candidate" >/dev/null 2>&1; then
        "$candidate" -c 'import sys, zipfile; print("\n".join(zipfile.ZipFile(sys.argv[1]).namelist()))' "$1"
        return 0
      fi
    done
    return 1
  fi
}
list_archive dist/package-portable.zip | grep -q 'SHA256SUMS.txt' \
  || fail "the archive must contain its own SHA256SUMS.txt"
pass "the archive contains its own checksum list"

# ---- a Windows-style build tree: the manifest names the binaries without
#      the .exe suffix, the build tree has them with it. The packager must
#      find them and keep their real name in the package.
rm -rf build-win dist-win
mkdir -p build-win
printf 'binary\n' > build-win/MyApp.exe
printf 'binary\n' > build-win/app-cli.exe
printf 'binary\n' > build-win/fake_engine_ok.exe
printf 'MIT\n' > build-win/LICENSE
bash "$SCRIPT_DIR/package_portable.sh" build-win dist-win package-manifest.txt > win.log 2>&1 \
  || { cat win.log; fail "a build tree with .exe executables must package"; }
list_archive dist-win/package-portable.zip | grep -q 'MyApp.exe' \
  || fail "the packaged archive must keep the .exe name"
bash "$SCRIPT_DIR/assert_manifest.sh" dist-win/package-portable.zip package-manifest.txt > win-assert.log 2>&1 \
  || { cat win-assert.log; fail "the manifest assertion must accept the .exe spellings"; }
pass "a build tree with .exe executables packages and verifies"

# ---- a manifest edited on Windows: CRLF endings. The stray CR must not
#      become part of a file name — that made a file that plainly existed
#      look missing.
rm -rf build-crlf dist-crlf
cp -r build build-crlf
sed 's/$/\r/' package-manifest.txt > manifest-crlf.txt
bash "$SCRIPT_DIR/package_portable.sh" build-crlf dist-crlf manifest-crlf.txt > crlf.log 2>&1 \
  || { cat crlf.log; fail "a CRLF manifest must still package"; }
bash "$SCRIPT_DIR/assert_manifest.sh" dist-crlf/package-portable.zip manifest-crlf.txt > crlf-assert.log 2>&1 \
  || { cat crlf-assert.log; fail "the manifest assertion must accept a CRLF manifest"; }
pass "a CRLF manifest packages and verifies"

# ---- NEGATIVE 1: a required file missing from the build tree
rm -rf build2 dist2
cp -r build build2
rm build2/LICENSE
if bash "$SCRIPT_DIR/package_portable.sh" build2 dist2 package-manifest.txt > neg1.log 2>&1; then
  fail "a missing required file must fail the packager"
fi
[ -f dist2/package-portable.zip ] && fail "no archive may be produced after a failure"
grep -q "required file missing" neg1.log || { cat neg1.log; fail "the failure must name the missing file"; }
pass "a missing required file fails the packager and produces no archive"

# ---- NEGATIVE 2: a required file that is empty
rm -rf build3 dist3
cp -r build build3
: > build3/LICENSE
if bash "$SCRIPT_DIR/package_portable.sh" build3 dist3 package-manifest.txt > neg2.log 2>&1; then
  fail "an empty required file must fail the packager"
fi
grep -q "required file is empty" neg2.log || { cat neg2.log; fail "the failure must name the empty file"; }
pass "an empty required file fails the packager"

# ---- NEGATIVE 3: the independent assertion catches a hole in the archive
rm -rf broken
mkdir -p broken
cp build/MyApp build/app-cli build/fake_engine_ok broken/
if bash "$SCRIPT_DIR/assert_manifest.sh" broken package-manifest.txt > neg3.log 2>&1; then
  fail "the manifest assertion must fail on an incomplete package"
fi
grep -q "missing LICENSE" neg3.log || { cat neg3.log; fail "the assertion must name the missing file"; }
pass "the independent assertion catches a hole in the package"

# ---- NEGATIVE 4: an empty manifest proves nothing and must be rejected
printf '# only a comment\n' > empty-manifest.txt
if bash "$SCRIPT_DIR/assert_manifest.sh" broken empty-manifest.txt > neg4.log 2>&1; then
  fail "an empty manifest must be rejected"
fi
pass "an empty manifest is rejected"

# ---- NEGATIVE 5: a corrupted package fails its own checksum verification
rm -rf corrupt
mkdir -p corrupt
cp build/MyApp build/app-cli build/fake_engine_ok build/LICENSE corrupt/
( cd corrupt && find . -type f ! -name SHA256SUMS.txt -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS.txt )
printf 'tampered\n' > corrupt/MyApp
if bash "$SCRIPT_DIR/assert_manifest.sh" corrupt package-manifest.txt > neg5.log 2>&1; then
  fail "a tampered package must fail the checksum verification"
fi
grep -q "checksums" neg5.log || { cat neg5.log; fail "the failure must mention the checksums"; }
pass "a tampered package fails the checksum verification"

echo "packaging scripts: all checks passed"
