#!/usr/bin/env python3
"""Resolve tag-only images in deploy/docker-compose.yml to sha256 digests.

Owner-machine tool for task A4. It never invents digests: every digest comes
from `docker buildx imagetools inspect`, and ghcr.io images are checked with
`cosign verify` on the resolved `image@sha256:<digest>` reference (never the
mutable tag) unless --no-cosign is passed. `--check` is offline and fails
when any image is still tag-only; the default rewrites atomically and runs
lint_gateway.py on the result.

    python3 tools/pin_digests.py --check     # CI / offline check
    python3 tools/pin_digests.py --dry-run   # show planned edits, no network
    python3 tools/pin_digests.py             # resolve + verify + rewrite
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
DEFAULT_DEPLOY = ROOT / "deploy"
IMAGE_LINE = re.compile(r"^(\s*image:\s*)(\S+)(\s*)(#.*)?$", re.M)
DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}$")
DIGEST_OUT = re.compile(r"Digest:\s*(sha256:[0-9a-f]{64})")


def parse_images(text: str) -> list[str]:
    return [m.group(2) for m in IMAGE_LINE.finditer(text)]


def unpinned(images: list[str]) -> list[str]:
    return [img for img in images if not DIGEST_RE.search(img)]


def docker_resolver(image: str) -> str:
    """Return sha256:<digest> from `docker buildx imagetools inspect`."""
    if not shutil.which("docker"):
        raise RuntimeError("docker is required to resolve image digests")
    r = subprocess.run(["docker", "buildx", "imagetools", "inspect", image],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"imagetools inspect failed for {image}: {r.stderr.strip()}")
    m = DIGEST_OUT.search(r.stdout)
    if not m:
        raise RuntimeError(f"no sha256 digest in imagetools output for {image}")
    return m.group(1)


def cosign_verifier(image: str) -> None:
    if not image.startswith("ghcr.io/"):
        return
    if not shutil.which("cosign"):
        raise RuntimeError("cosign is required to verify ghcr.io images (or pass --no-cosign)")
    r = subprocess.run(["cosign", "verify", image], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"cosign verify failed for {image}: {r.stderr.strip()}")


def plan(text: str, resolver, verifier=cosign_verifier) -> tuple[str, list[dict]]:
    """Return (rewritten_text, changes). Raises before returning on any failure."""
    changes: list[dict] = []

    def replace(match: re.Match) -> str:
        prefix, image, space, comment = (match.group(1), match.group(2),
                                         match.group(3), match.group(4) or "")
        if DIGEST_RE.search(image):
            return match.group(0)
        digest = resolver(image)
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise RuntimeError(f"invalid digest for {image}: {digest!r}")
        new = f"{image}@{digest}"
        # Authenticate the immutable reference that will be written. Verifying
        # the mutable tag here would leave a TOCTOU window between resolution
        # and verification if the tag moved in the meantime.
        verifier(new)
        changes.append({"image": image, "pinned": new, "digest": digest})
        return f"{prefix}{new}{space}{comment}"

    return IMAGE_LINE.sub(replace, text), changes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deploy", type=Path, default=DEFAULT_DEPLOY, help="deploy directory")
    ap.add_argument("--check", action="store_true", help="offline: fail if any image is tag-only")
    ap.add_argument("--dry-run", action="store_true", help="print planned edits without writing")
    ap.add_argument("--no-cosign", action="store_true", help="skip cosign verify (not recommended for ghcr.io)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    compose = args.deploy / "docker-compose.yml"
    if not compose.is_file():
        print(f"missing {compose}", file=sys.stderr)
        return 2
    text = compose.read_text(encoding="utf-8")
    loose = unpinned(parse_images(text))

    if args.check:
        print(json.dumps({"pinned": not loose, "unpinned": loose}) if args.json
              else (f"all images digest-pinned" if not loose
                    else f"{len(loose)} image(s) not digest-pinned: {', '.join(loose)}"))
        return 1 if loose else 0

    if not loose:
        print("all images already digest-pinned")
        return 0

    verifier = (lambda _image: None) if args.no_cosign else cosign_verifier
    try:
        new_text, changes = plan(text, docker_resolver, verifier)
    except RuntimeError as exc:
        print(f"refusing to rewrite compose: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(changes, indent=2))
    else:
        for c in changes:
            print(f"{c['image']} -> {c['pinned']}")
    if args.dry_run:
        print("dry-run: docker-compose.yml unchanged")
        return 0

    tmp = compose.with_suffix(".yml.tmp")
    tmp.write_text(new_text, encoding="utf-8")
    tmp.replace(compose)
    print(f"pinned {len(changes)} image(s) in {compose}")

    lint = subprocess.run([sys.executable, str(TOOLS / "lint_gateway.py"), "--deploy", str(args.deploy)],
                          capture_output=True, text=True)
    print((lint.stdout + lint.stderr).strip())
    return lint.returncode


if __name__ == "__main__":
    raise SystemExit(main())
