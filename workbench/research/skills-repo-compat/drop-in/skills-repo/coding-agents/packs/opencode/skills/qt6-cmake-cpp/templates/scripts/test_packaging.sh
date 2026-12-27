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
list_archive dist/package-portable.zip > archive-contents.txt
grep -q 'SHA256SUMS.txt' archive-contents.txt \
  || { cat archive-contents.txt; fail "the archive must contain its own SHA256SUMS.txt"; }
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
list_archive dist-win/package-portable.zip > archive-contents-win.txt
grep -q 'MyApp.exe' archive-contents-win.txt \
  || { cat archive-contents-win.txt; fail "the packaged archive must keep the .exe name"; }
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

# ---- NEGATIVE 6: a parent-component manifest entry cannot write outside
rm -rf traversal-build traversal-dist
mkdir -p traversal-build
printf 'outside-secret\n' > outside.txt
printf '../outside.txt\n' > traversal-manifest.txt
if bash "$SCRIPT_DIR/package_portable.sh" traversal-build traversal-dist traversal-manifest.txt > neg6.log 2>&1; then
  fail "a parent-component manifest entry must fail the packager"
fi
[ ! -e traversal-dist/outside.txt ] || fail "traversal must not write outside staging"
grep -q "parent component" neg6.log || { cat neg6.log; fail "traversal failure must be explicit"; }
pass "parent-component manifest entries are rejected"

# ---- NEGATIVE 7: a source symlink cannot smuggle an outside file into a ZIP
rm -rf symlink-build symlink-dist
mkdir -p symlink-build
ln -s "$WORK/outside.txt" symlink-build/link.txt
printf 'link.txt\n' > symlink-manifest.txt
if bash "$SCRIPT_DIR/package_portable.sh" symlink-build symlink-dist symlink-manifest.txt > neg7.log 2>&1; then
  fail "a source symlink must fail the packager"
fi
grep -q "symlink" neg7.log || { cat neg7.log; fail "symlink failure must be explicit"; }
pass "source symlinks are rejected"

# ---- NEGATIVE 8: an intermediate directory symlink cannot escape either
rm -rf symlink-dir-build symlink-dir-dist
mkdir -p symlink-dir-build
ln -s "$WORK" symlink-dir-build/escape
printf 'escape/outside.txt\n' > symlink-dir-manifest.txt
if bash "$SCRIPT_DIR/package_portable.sh" symlink-dir-build symlink-dir-dist symlink-dir-manifest.txt > neg8.log 2>&1; then
  fail "an intermediate directory symlink must fail the packager"
fi
grep -q "escapes the build directory" neg8.log || { cat neg8.log; fail "directory escape must be explicit"; }
pass "intermediate directory symlink escapes are rejected"

# ---- NEGATIVE 9: archive member names are checked before extraction
if command -v python3 >/dev/null 2>&1; then PY=python3
elif command -v python >/dev/null 2>&1; then PY=python
else PY=""
fi
if [ -n "$PY" ]; then
  rm -rf unsafe-archive unsafe-archive-out
  mkdir -p unsafe-archive
  cp build/MyApp build/app-cli build/fake_engine_ok build/LICENSE unsafe-archive/
  "$PY" - "$WORK" <<'PY'
import sys
import zipfile
from pathlib import Path
root = Path(sys.argv[1])
with zipfile.ZipFile(root / "unsafe.zip", "w") as zf:
    zf.writestr("../outside-archive.txt", "outside-secret")
    for path in (root / "unsafe-archive").iterdir():
        zf.write(path, path.name)
PY
  if bash "$SCRIPT_DIR/assert_manifest.sh" unsafe.zip package-manifest.txt > neg9.log 2>&1; then
    fail "an archive with a parent-component member must fail verification"
  fi
  [ ! -e outside-archive.txt ] || fail "unsafe archive member was extracted"
  grep -q "parent component" neg9.log || { cat neg9.log; fail "archive member failure must be explicit"; }
  pass "unsafe archive members are rejected before extraction"
else
  echo "skip unsafe archive member check (no Python available)"
fi

# ---- NEGATIVE 10: a symlink member is rejected before nested extraction
if [ -n "$PY" ]; then
  rm -rf symlink-archive symlink-archive-out outside
  mkdir -p symlink-archive outside
  cp build/MyApp build/app-cli build/fake_engine_ok build/LICENSE symlink-archive/
  "$PY" - "$WORK" <<'PY'
import stat
import sys
import zipfile
from pathlib import Path

root = Path(sys.argv[1])
with zipfile.ZipFile(root / "symlink-archive.zip", "w") as zf:
    for path in (root / "symlink-archive").iterdir():
        zf.write(path, path.name)
    link = zipfile.ZipInfo("link")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    zf.writestr(link, str(root / "outside"))
    zf.writestr("link/pwned.txt", "must not be extracted")
PY
  if bash "$SCRIPT_DIR/assert_manifest.sh" symlink-archive.zip package-manifest.txt > symlink-archive.log 2>&1; then
    fail "an archive symlink must fail verification"
  fi
  [ ! -e outside/pwned.txt ] || fail "archive symlink wrote outside the extraction root"
  grep -q "symlink" symlink-archive.log || { cat symlink-archive.log; fail "the symlink failure must be explicit"; }

  "$PY" - "$WORK" <<'PY'
import stat
import sys
import zipfile
from pathlib import Path
root = Path(sys.argv[1])
with zipfile.ZipFile(root / "special-archive.zip", "w") as zf:
    for path in (root / "symlink-archive").iterdir():
        if path.name != "link":
            zf.write(path, path.name)
    fifo = zipfile.ZipInfo("fifo")
    fifo.external_attr = (stat.S_IFIFO | 0o666) << 16
    zf.writestr(fifo, "")
PY
  if bash "$SCRIPT_DIR/assert_manifest.sh" special-archive.zip package-manifest.txt > special-archive.log 2>&1; then
    fail "an archive with a special file must fail verification"
  fi
  grep -q "special file" special-archive.log || { cat special-archive.log; fail "the special-file failure must be explicit"; }
  pass "archive symlinks and special files are rejected before extraction"
fi

# ---- NEGATIVE 11: checksum paths are contained too
rm -rf unsafe-sums
mkdir -p unsafe-sums
cp build/MyApp build/app-cli build/fake_engine_ok build/LICENSE unsafe-sums/
(
  cd unsafe-sums
  find . -type f ! -name SHA256SUMS.txt -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS.txt
  sha256sum ../outside.txt >> SHA256SUMS.txt
)
if bash "$SCRIPT_DIR/assert_manifest.sh" unsafe-sums package-manifest.txt > neg10.log 2>&1; then
  fail "a checksum path outside the package must fail verification"
fi
grep -q "parent component" neg10.log || { cat neg10.log; fail "checksum path failure must be explicit"; }
pass "unsafe checksum paths are rejected"

echo "packaging scripts: all checks passed"
