#!/usr/bin/env python3
"""Owner-machine checklist runner for the Kazusa harness.

Automates what can be automated locally, and prints the exact next command for
everything else. Never prints secret values, never calls a provider implicitly,
never edits deploy files, and contains no Oracle / litellm-gateway gates —
those belong to their own project (see the cross-project footer).

    python3 scripts/owner_gates.py                 # local preflight + next commands
    python3 scripts/owner_gates.py --demo          # offline synthetic demo, no commands
    python3 scripts/owner_gates.py --run-probe     # opt-in live provider probe (G2)

Gates: G0 offline suites, G1 kazusa checkout pins + Node, G2 free-lane probe,
G3 public viewer, G4 koboldcpp lane, G5 authoritative-world decision.

Two Kazusa checkouts may exist side by side and both are checked: the pinned
upstream submodule `upstream/` (arrival reference, 158ef704) and the owner's
running fork `fork/` (032a046, gitignored). Neither is ever modified here.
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
UPSTREAM = ROOT / "upstream"
FORK = ROOT / "fork"                                 # gitignored owner checkout
PIN = "158ef70454b8beaa323fa1bcc02884b465de5d8a"
FORK_PIN = "032a046aab61d661b438e6352cd5e74ab26b5f5d"
KEY_RE = re.compile(r"^KAZUSA_[A-Z0-9_]+_KEY$")


@dataclass
class Ctx:
    """Everything build_gates needs — injectable for offline tests."""
    env: dict = field(default_factory=dict)
    node_version: str = ""
    upstream_head: str = ""
    fork_head: str = ""
    binaries: dict = field(default_factory=dict)     # name -> path or ""
    has_gguf: bool = False
    decision_recorded: bool = False
    local_checks_ok: bool = True
    probe_ran: bool | None = None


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


def build_gates(ctx: Ctx, run_probe: bool = False) -> list:
    gates = [
        Gate("G0", "baseline", "Kazusa offline suites (Python / TS / story-overlay / smoke mock)",
             "PASS" if ctx.local_checks_ok else "FAIL",
             "94 Python + 50 TS + 68 story-overlay + smoke mock" if ctx.local_checks_ok else "offline suite failed",
             "make -C workbench/projects/kazusa check"),
    ]

    pin_ok = ctx.upstream_head == PIN
    fork_ok = ctx.fork_head == FORK_PIN
    node_ok = node_supported(ctx.node_version)
    fork_state = ("not checked out (clone to fork/, gitignored)" if not ctx.fork_head
                  else f"fork={ctx.fork_head} (pin {'ok' if fork_ok else 'MISMATCH'})")
    pinned_state = (f"upstream={ctx.upstream_head} (pin {'ok' if pin_ok else 'MISMATCH'})"
                    if ctx.upstream_head else "upstream=not initialized (scripts/bootstrap.sh)")
    # The fork is the reference now: a moved fork is a FAIL. The pinned
    # upstream submodule is only the arrival snapshot, so it is informational.
    status = "PASS" if (node_ok and (not ctx.fork_head or fork_ok)) else "BLOCKED"
    if ctx.fork_head and not fork_ok:
        status = "FAIL"
    gates.append(Gate(
        "G1", "B1", "Kazusa pins + Node 24.16+ / exact npm ci",
        status,
        f"{pinned_state}; {fork_state}; "
        f"node={ctx.node_version or 'missing'} ({'supported' if node_ok else 'need 24.16+ or 26.1+'})",
        "cd workbench/projects/kazusa/fork && node -v && npm ci --no-audit --no-fund"
        if node_ok else
        "Install Node 24.16+ (or 26.1+), then: cd workbench/projects/kazusa/fork && npm ci --no-audit --no-fund",
    ))

    names = key_names(ctx.env)
    detail = (f"{len(names)} key name(s) configured (values never read): {', '.join(names)}"
              if names else "no KAZUSA_<SLUG>_KEY environment variables set")
    if run_probe and names:
        status = "PASS" if ctx.probe_ran is True else "FAIL" if ctx.probe_ran is False else "MANUAL"
        gates.append(Gate("G2", "A2", "Free-lane bootstrap probe (LIVE provider calls, opt-in)",
                          status, detail,
                          "python3 scripts/free_lane_probe.py --only-unverified --out pool-probe.json"))
    else:
        gates.append(Gate("G2", "A2", "Free-lane bootstrap probe",
                          "MANUAL", detail,
                          "python3 scripts/free_lane_probe.py --demo  # offline first\n"
                          "python3 scripts/free_lane_probe.py --only-unverified --out pool-probe.json"))

    cf = ctx.binaries.get("cloudflared", "")
    gates.append(Gate(
        "G3", "B2", "Public live-view smoke (403 matrix + owner HMAC sign-in)",
        "BLOCKED" if not cf else "MANUAL",
        "cloudflared missing; install it (HTTP smoke also runs in CI without a tunnel)"
        if not cf else f"cloudflared at {cf}; run smoke against the live URL",
        "cd fork && npm run public   # then: cloudflared tunnel --url http://localhost:3000\n"
        "node scripts/public_view_smoke.mjs --base https://<id>.trycloudflare.com "
        "--token \"$OPENCLAW_GATEWAY_TOKEN\" --open-world",
    ))

    ghuf = ctx.binaries.get("koboldcpp", "") or ctx.binaries.get("koboldcpp_rocm", "")
    gates.append(Gate(
        "G4", "B3", "Koboldcpp GGUF + --jinjatools / --parallelrequests check",
        "BLOCKED" if not (ghuf and ctx.has_gguf) else "MANUAL",
        f"binary={ghuf or 'missing'}; GGUF={'found' if ctx.has_gguf else 'choose one'}",
        "koboldcpp --host 127.0.0.1 --password ... --adminpassword ... --cors-origin <viewer-origin> "
        "--jinjatools   # then curl http://127.0.0.1:5001/api/extra/perf",
    ))

    gates.append(Gate(
        "G5", "C2", "Decide single authoritative world (Kazusa Gateway vs Python overlay)",
        "MANUAL" if not ctx.decision_recorded else "PASS",
        "recommendation: upstream Kazusa Gateway; owner decision not yet recorded"
        if not ctx.decision_recorded else "decision recorded",
        "workbench/research/c1-c2-300-character-capacity-and-decision-2027-01-01.md §4",
    ))
    return gates


def render(gates: list) -> str:
    lines = ["Kazusa harness owner-gate status (no secrets shown)", ""]
    for g in gates:
        lines.append(f"[{g.status:7}] {g.id} ({g.task}) {g.title}")
        lines.append(f"          {g.detail}")
        if g.status != "PASS" and g.command:
            for c in g.command.splitlines():
                lines.append(f"          $ {c}")
    counts = {s: sum(g.status == s for g in gates) for s in ("PASS", "FAIL", "BLOCKED", "MANUAL")}
    lines.append("")
    lines.append("Summary: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    lines.append("Automatable: G0 local suites, G1 pin/Node check, G2 probe, G3 HTTP smoke (also in CI).")
    lines.append("Human/local: G4 GGUF+GPU, G5 authoritative-world decision.")
    lines.append("")
    lines.append("Cross-project — NOT Kazusa gates (litellm-gateway has its own CI/tools):")
    lines.append("  A4 digest pin: python3 workbench/projects/litellm-gateway/tools/pin_digests.py --check")
    lines.append("  B4 Oracle A1:  see workbench/projects/litellm-gateway/docs/ROTATION.md")
    return "\n".join(lines)


def collect_ctx(run_probe: bool) -> Ctx:
    def run(cmd: list) -> bool:
        return subprocess.run(cmd, cwd=DIONYSUS, capture_output=True, text=True).returncode == 0

    def head_of(path: Path) -> str:
        if not (path / "package.json").is_file():
            return ""
        r = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                           capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ""

    head = head_of(UPSTREAM)

    node = subprocess.run(["node", "-v"], capture_output=True, text=True)
    return Ctx(
        env=dict(os.environ),
        node_version=node.stdout.strip() if node.returncode == 0 else "",
        upstream_head=head,
        fork_head=head_of(FORK),
        binaries={b: shutil.which(b) or "" for b in ("cloudflared", "koboldcpp", "koboldcpp_rocm")},
        has_gguf=bool(list(ROOT.glob("*.gguf")) or list(ROOT.glob("models/*.gguf"))),
        decision_recorded=bool(os.environ.get("KAZUSA_AUTHORITATIVE_WORLD")),
        local_checks_ok=run(["make", "-C", str(ROOT), "check"]),
    )


def demo_ctx() -> Ctx:
    return Ctx(
        env={"KAZUSA_DLNEW_DEEPSEEK_KEY": "not-a-real-secret"},
        node_version="v22.22.3",
        upstream_head=PIN,
        binaries={"cloudflared": ""},
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="offline synthetic demo; runs no commands")
    ap.add_argument("--run-probe", action="store_true", help="opt into live provider probe (G2)")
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
