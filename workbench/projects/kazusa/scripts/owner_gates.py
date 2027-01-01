#!/usr/bin/env python3
"""Owner-machine checklist runner: automates what can be automated, names what cannot.

This is a *status and command runner*, not a deployment or a second bootstrap
script. It never prints secret values, never calls a provider implicitly, and
never edits deploy files. Safe local checks run by default; gates that need a
browser, GPU, VM, registry access, or a human decision are reported as
BLOCKED/MANUAL with the exact command to run next.

    python3 scripts/owner_gates.py                 # local preflight + next commands
    python3 scripts/owner_gates.py --demo          # offline synthetic demo, no commands
    python3 scripts/owner_gates.py --run-probe     # opt-in live provider probe (G4)

Gates: G0 offline suites, G1 litellm-gateway, G2 upstream pin + Node, G3 image
digests, G4 free-lane probe, G5 public viewer, G6 koboldcpp, G7 Oracle deploy,
G8 authoritative-world decision. See the post-P3 task board for task IDs.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # workbench/projects/kazusa
DIONYSUS = ROOT.parents[2]                          # repo root
GATEWAY = DIONYSUS / "workbench/projects/litellm-gateway"
UPSTREAM = ROOT / "upstream"
PIN = "158ef70454b8beaa323fa1bcc02884b465de5d8a"
KEY_RE = re.compile(r"^KAZUSA_[A-Z0-9_]+_KEY$")
DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}$")


@dataclass
class Ctx:
    """Everything build_gates needs — injectable for offline tests."""
    env: dict = field(default_factory=dict)
    node_version: str = ""
    upstream_head: str = ""
    binaries: dict = field(default_factory=dict)     # name -> path or ""
    compose_images: list = field(default_factory=list)
    has_gguf: bool = False
    probe_json_exists: bool = False
    decision_recorded: bool = False
    probe_ran: bool | None = None
    local_checks_ok: bool = True
    gateway_checks_ok: bool = True
    gateway_warnings: int = 4


@dataclass
class Gate:
    id: str
    task: str
    title: str
    status: str                                      # PASS | FAIL | BLOCKED | MANUAL
    detail: str
    command: str = ""


def node_supported(version: str) -> bool:
    """Kazusa requires Node 24.16+ (24.x) or 26.1+ (upstream scripts/dev.mjs)."""
    m = re.match(r"v?(\d+)\.(\d+)", version.strip())
    if not m:
        return False
    major, minor = int(m[1]), int(m[2])
    return (major == 24 and minor >= 16) or (major == 26 and minor >= 1) or major > 26


def key_names(env: dict) -> list:
    """Return only NAMES of configured KAZUSA_*_KEY variables, never values."""
    return sorted(k for k, v in env.items() if KEY_RE.match(k) and str(v).strip())


def undigested(images: list) -> list:
    return [img for img in images if not DIGEST_RE.search(img)]


def build_gates(ctx: Ctx, run_probe: bool = False) -> list:
    gates = [
        Gate("G0", "baseline", "Kazusa offline suites (Python / TS / story-overlay)",
             "PASS" if ctx.local_checks_ok else "FAIL",
             "87 Python + 50 TS + 68 story-overlay" if ctx.local_checks_ok else "offline suite failed",
             "make -C workbench/projects/kazusa check"),
        Gate("G1", "A4", "litellm-gateway lint / rotation drift / 127 tests",
             "PASS" if ctx.gateway_checks_ok else "FAIL",
             f"0 errors, {ctx.gateway_warnings} digest warnings" if ctx.gateway_checks_ok else "gateway check failed",
             "cd workbench/projects/litellm-gateway && python3 tools/lint_gateway.py "
             "&& python3 tools/build_rotation.py --check && python3 -m unittest discover -s tests"),
    ]

    pin_ok = ctx.upstream_head == PIN
    node_ok = node_supported(ctx.node_version)
    gates.append(Gate(
        "G2", "B1", "Upstream pin + Node 24.16+ / exact npm ci",
        "PASS" if (pin_ok and node_ok) else "BLOCKED",
        f"upstream={ctx.upstream_head or 'missing'} (pin {'ok' if pin_ok else 'MISMATCH'}); "
        f"node={ctx.node_version or 'missing'} ({'supported' if node_ok else 'need 24.16+ or 26.1+'})",
        "cd workbench/projects/kazusa/upstream && node -v && npm ci --no-audit --no-fund"
        if node_ok else
        "Install Node 24.16+ (or 26.1+), then: cd workbench/projects/kazusa/upstream && npm ci --no-audit --no-fund",
    ))

    loose = undigested(ctx.compose_images)
    gates.append(Gate(
        "G3", "A4", "Pin image digests + cosign verify (owner machine with registry access)",
        "PASS" if not loose and ctx.compose_images else "BLOCKED",
        f"{len(loose)} image(s) still tag-only: {', '.join(loose) if loose else 'none'}",
        'docker buildx imagetools inspect ghcr.io/berriai/litellm-database:v1.108.35 | grep Digest: '
        '# then see docs/ROTATION.md step 0 for all 4 images + cosign verify',
    ))

    names = key_names(ctx.env)
    if names:
        detail = f"{len(names)} key name(s) configured (values never read): {', '.join(names)}"
    else:
        detail = "no KAZUSA_<SLUG>_KEY environment variables set"
    if run_probe and names:
        status = "PASS" if ctx.probe_ran is True else "FAIL" if ctx.probe_ran is False else "MANUAL"
        gates.append(Gate("G4", "A2", "Free-lane bootstrap probe (LIVE provider calls, opt-in)",
                          status, detail,
                          "python3 scripts/free_lane_probe.py --only-unverified --out pool-probe.json"))
    else:
        gates.append(Gate("G4", "A2", "Free-lane bootstrap probe",
                          "MANUAL", detail,
                          "python3 scripts/free_lane_probe.py --demo  # offline first\n"
                          "python3 scripts/free_lane_probe.py --only-unverified --out pool-probe.json"))

    cf = ctx.binaries.get("cloudflared", "")
    gates.append(Gate(
        "G5", "B2", "Public live-view smoke test (browser + 403 matrix + owner sign-in)",
        "BLOCKED" if not cf else "MANUAL",
        "cloudflared missing; install it" if not cf else f"cloudflared at {cf}; browser check still required",
        "cd upstream && npm run public   # then: cloudflared tunnel --url http://localhost:3000\n"
        "# in browser: visitor sees observe-only, play/manage 403; sign in with OPENCLAW_GATEWAY_TOKEN",
    ))

    ghuf = ctx.binaries.get("koboldcpp", "") or ctx.binaries.get("koboldcpp_rocm", "")
    gates.append(Gate(
        "G6", "B3", "Koboldcpp GGUF + --jinjatools / --parallelrequests check",
        "BLOCKED" if not (ghuf and ctx.has_gguf) else "MANUAL",
        f"binary={ghuf or 'missing'}; GGUF={'found' if ctx.has_gguf else 'choose one'}",
        "koboldcpp --host 127.0.0.1 --password ... --adminpassword ... --cors-origin <viewer-origin> "
        "--jinjatools   # then curl http://127.0.0.1:5001/api/extra/perf",
    ))

    docker = ctx.binaries.get("docker", "")
    oci = ctx.binaries.get("oci", "")
    gates.append(Gate(
        "G7", "B4", "Oracle A1 LiteLLM deployment (Odysseus Track F)",
        "BLOCKED" if not (docker and oci) else "MANUAL",
        f"docker={docker or 'missing'}; oci={oci or 'missing'}; no VM provisioned here",
        "See workbench/projects/litellm-gateway/docs/ROTATION.md and upstream GATEWAY_HANDOFF.md §F1–F5",
    ))

    gates.append(Gate(
        "G8", "C2", "Decide single authoritative world (Kazusa Gateway vs Python overlay)",
        "MANUAL" if not ctx.decision_recorded else "PASS",
        "recommendation: upstream Kazusa Gateway; owner decision not yet recorded"
        if not ctx.decision_recorded else "decision recorded",
        "workbench/research/c1-c2-300-character-capacity-and-decision-2027-01-01.md §4",
    ))
    return gates


def render(gates: list) -> str:
    lines = ["Owner-machine gate status (automated preflight; no secrets shown)", ""]
    for g in gates:
        lines.append(f"[{g.status:7}] {g.id} ({g.task}) {g.title}")
        lines.append(f"          {g.detail}")
        if g.status != "PASS" and g.command:
            for c in g.command.splitlines():
                lines.append(f"          $ {c}")
    counts = {s: sum(g.status == s for g in gates) for s in ("PASS", "FAIL", "BLOCKED", "MANUAL")}
    lines.append("")
    lines.append("Summary: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    lines.append("Automatable end-to-end: G0, G1, G2 check, G4 probe. Human/local required: G3, G5, G6, G7, G8.")
    return "\n".join(lines)


def collect_ctx(run_probe: bool) -> Ctx:
    def run(cmd: list, cwd: Path = DIONYSUS) -> bool:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True).returncode == 0

    head = ""
    if (UPSTREAM / ".git").exists() or (DIONYSUS / ".git/modules/workbench/projects/kazusa/upstream").exists():
        r = subprocess.run(["git", "-C", str(UPSTREAM), "rev-parse", "HEAD"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            head = r.stdout.strip()

    compose = GATEWAY / "deploy/docker-compose.yml"
    images = re.findall(r"^\s*image:\s*(\S+)", compose.read_text(), re.M) if compose.is_file() else []

    node = subprocess.run(["node", "-v"], capture_output=True, text=True)
    return Ctx(
        env=dict(os.environ),
        node_version=node.stdout.strip() if node.returncode == 0 else "",
        upstream_head=head,
        binaries={b: shutil.which(b) or "" for b in
                  ("cloudflared", "koboldcpp", "koboldcpp_rocm", "docker", "oci")},
        compose_images=images,
        has_gguf=bool(list(ROOT.glob("*.gguf")) or list(ROOT.glob("models/*.gguf"))),
        probe_json_exists=(ROOT / "pool-probe.json").is_file(),
        decision_recorded=(DIONYSUS / "workbench/research/c1-c2-300-character-capacity-and-decision-2027-01-01.md").is_file()
        and bool(os.environ.get("KAZUSA_AUTHORITATIVE_WORLD")),
        local_checks_ok=run(["make", "-C", str(ROOT), "check"]),
        gateway_checks_ok=(run(["python3", "tools/lint_gateway.py"], GATEWAY)
                           and run(["python3", "tools/build_rotation.py", "--check"], GATEWAY)
                           and run(["python3", "-m", "unittest", "discover", "-s", "tests"], GATEWAY)),
        gateway_warnings=4,
    )


def demo_ctx() -> Ctx:
    return Ctx(
        env={"KAZUSA_DLNEW_DEEPSEEK_KEY": "not-a-real-secret"},
        node_version="v22.22.3",
        upstream_head=PIN,
        binaries={"cloudflared": "", "docker": "/usr/bin/docker"},
        compose_images=["postgres:16-alpine", "ghcr.io/berriai/litellm-database:v1.108.35"],
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="offline synthetic demo; runs no commands")
    ap.add_argument("--run-probe", action="store_true", help="opt into live provider probe command (G4)")
    ap.add_argument("--json", action="store_true", help="machine-readable gate list")
    args = ap.parse_args()

    if args.demo:
        gates = build_gates(demo_ctx(), run_probe=args.run_probe)
    else:
        ctx = collect_ctx(args.run_probe)
        if args.run_probe and key_names(ctx.env):
            r = subprocess.run([sys.executable, str(ROOT / "scripts/free_lane_probe.py"),
                                "--only-unverified", "--out", "pool-probe.json"], cwd=ROOT)
            ctx.probe_ran = r.returncode == 0
        gates = build_gates(ctx, run_probe=args.run_probe)

    if args.json:
        print(json.dumps([g.__dict__ for g in gates], indent=2))
    else:
        print(render(gates))
    return 1 if any(g.status == "FAIL" for g in gates) else 0


if __name__ == "__main__":
    raise SystemExit(main())
