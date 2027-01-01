"""Offline contract guard for the RUNBOOK §8 shareable live-view link.

This does not reimplement Kazusa's auth or viewer UI — upstream already ships
`npm run public`, the observe-only visitor role, `/kazusa/events` SSE and an
HMAC owner cookie. It statically checks that the Kazusa checkout the owner
actually runs still matches the security promise our RUNBOOK makes, so an
upstream bump or local edit cannot silently turn a viewer-only link into a
writable one.

**The fork is the reference** (`freeforall1932-design/kazusa-fork@6dfdbc2`,
checked out whole at `fork/`, gitignored, or at `$KAZUSA_FORK_DIR` in CI). The
pinned upstream submodule (`upstream/`, `158ef704`) is only the arrival
snapshot that our first copy of the docs was written against, and its viewer
model is older:

  158ef704  (submodule `upstream/`)  public mode = everyone a visitor; the
            owner pastes the Gateway token at `POST /owner` (200 + Access JSON).
  6dfdbc2   (owner fork `fork/`)     public mode = the world is PRIVATE until
            its owner opens it; `POST /sign-in` `{code}` is the one door,
            `POST /owner` is the hosting server's endpoint (204), and
            `GET/POST /access` is owner-only.

Both generations must keep `visitor: ["observe"]` and the 403 clamp; the fork
additionally must keep the private-by-default rule, the host/browser split and
the access-code door. A moved fork fails on purpose.

Skipped when a checkout is absent; `scripts/bootstrap.sh` fetches both. The
live HTTP check is `scripts/public_view_smoke.mjs` (also run in CI, including
inside the repo's own Docker image); the visual `watch-view` check stays manual
on the owner machine.
"""

import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / "upstream"
# Default: the gitignored local checkout beside the pinned submodule. CI sets
# KAZUSA_FORK_DIR to the `kazusa-fork/` checkout it just cloned.
FORK = Path(os.environ.get("KAZUSA_FORK_DIR") or (ROOT / "fork"))
RUNBOOK = ROOT / "RUNBOOK.md"

PIN = "158ef70454b8beaa323fa1bcc02884b465de5d8a"
FORK_PIN = "6dfdbc2b057aedb3cd97a135a773835aff70c3f1"


def _text(base: Path, rel: str) -> str:
    return (base / rel).read_text(encoding="utf-8")


def _compact(text: str) -> str:
    return " ".join(text.split())


def _head(path: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def _has_checkout(path: Path) -> bool:
    return (path / "package.json").is_file()


class _CommonContract:
    """Invariants both the pinned upstream and the owner fork must keep."""

    BASE: Path = ROOT
    PINNED: str = ""

    def test_public_script_clamps_role_and_enables_owner_sign_in(self):
        pkg = _text(self.BASE, "package.json")
        self.assertIn('"public": "node scripts/dev.mjs --public"', pkg)
        dev = _text(self.BASE, "scripts/dev.mjs")
        self.assertIn('KAZUSA_AUTH_MODE: "public"', dev)
        self.assertIn('KAZUSA_OWNER_SIGN_IN: "1"', dev)
        self.assertIn("cloudflared tunnel --url ${url}", dev)
        compact = _compact(dev)
        self.assertIn(
            '...(PUBLIC ? { KAZUSA_AUTH_MODE: "public", KAZUSA_OWNER_SIGN_IN: "1" } : {})',
            compact,
        )
        # Gateway stays loopback with local auth; only the frontend is public.
        self.assertIn('...(PUBLIC ? { KAZUSA_AUTH_MODE: "local" } : {})', compact)

    def test_visitor_is_observe_only_and_unknown_auth_mode_fails_closed(self):
        access = _text(self.BASE, "packages/client/src/access.ts")
        self.assertIn('visitor: ["observe"]', access)
        self.assertIn('owner: ["observe", "play", "manage"]', access)
        self.assertIn('return mode === "local" ? "owner" : "visitor";', access)
        # Unknown auth modes must fail closed, never default to owner.
        self.assertIn('value === undefined ? "local" : value', access)

    def test_403_matrix_clamps_public_mode_to_visitor(self):
        helpers = _text(self.BASE, "apps/kazusa/plugins/kazusa/src/http/helpers.ts")
        compact = _compact(helpers)
        self.assertIn('mode === "public" ? "visitor" : parsed.data', compact)
        self.assertIn("if (!hasPermission(viewer.role, policy.permission)) {", helpers)
        self.assertIn("sendJson(res, 403, {", helpers)
        self.assertIn('return !hasPermission(viewer.role, "play");', helpers)

    def test_owner_cookie_is_hmac_signed_and_never_contains_the_token(self):
        session = _text(self.BASE, "apps/web/lib/auth/owner-session.ts")
        self.assertIn('OPENCLAW_GATEWAY_TOKEN?.trim()', session)
        self.assertIn('createHmac("sha256", secret)', session)
        self.assertIn("The cookie never holds the token", session)
        # timingSafeEqual lives in cookies.ts on the fork, owner-session.ts upstream.
        auth_sources = session + _text(self.BASE, "apps/web/lib/auth/cookies.ts")
        self.assertIn("timingSafeEqual", auth_sources)

    def test_sse_filters_to_observed_events_for_watchers(self):
        messaging = _text(self.BASE, "apps/kazusa/plugins/kazusa/src/messaging/http.ts")
        self.assertIn('route("events", "GET"', messaging)
        self.assertIn('type: "observed"', messaging)
        self.assertIn("player: null,", messaging)
        # The watcher branch is what makes the filter real: a visitor has no player.
        compact = _compact(messaging)
        self.assertIn("watchesOnly(viewer)", compact)

    def test_runbook_documents_the_boundary_and_no_koboldcpp_viewer_link(self):
        text = RUNBOOK.read_text(encoding="utf-8")
        for needle in (
            "npm run public",
            "cloudflared tunnel --url http://localhost:3000",
            "visitor",
            "OPENCLAW_GATEWAY_TOKEN",
            "no read-only",
            ":18789",
            ":5001",
        ):
            self.assertIn(needle, text, f"RUNBOOK §8 lost: {needle}")


@unittest.skipUnless(_has_checkout(FORK), "kazusa-fork checkout not present at fork/")
class TestForkContract(_CommonContract, unittest.TestCase):
    """The fork the owner actually runs (`freeforall1932-design/kazusa-fork`)."""

    BASE = FORK
    PINNED = FORK_PIN

    def test_fork_pin_matches_reviewed_contract(self):
        self.assertEqual(
            _head(FORK), FORK_PIN,
            "fork moved: re-review RUNBOOK §8 before shipping a viewer link",
        )

    def test_world_is_private_until_its_owner_opens_it(self):
        access = _text(FORK, "apps/web/lib/auth/access.ts")
        world = _text(FORK, "apps/web/lib/auth/world-access.ts")
        self.assertIn('const PRIVATE: WorldAccess = { public: false, members: [] };', world)
        self.assertIn("if (!readWorldAccess().public && !vouched(request))", access)
        self.assertIn("throw new PrivateWorldError();", access)
        # The old trusted-proxy header path must stay gone.
        self.assertNotIn("trusted-proxy", _text(FORK, "packages/client/src/access.ts"))

    def test_one_sign_in_door_and_host_only_owner_endpoint(self):
        sign_in = _text(FORK, "apps/web/app/sign-in/route.ts")
        owner = _text(FORK, "apps/web/app/owner/route.ts")
        self.assertIn("checkOwnerToken(data.code)", sign_in)
        self.assertIn("spendOwnerCode(data.code)", sign_in)
        self.assertIn("guestCookie(request, data.code)", sign_in)
        self.assertIn("clearedOwnerCookie(request)", sign_in)
        # The host endpoint takes the token, never a code, and sets no body.
        self.assertIn("checkOwnerToken(data.token)", owner)
        self.assertNotIn("spendOwnerCode", owner)
        self.assertIn("signInRefused(request)", owner)
        # Browsers (Origin set) cannot use it; only same-origin hosts can.
        session = _text(FORK, "apps/web/lib/auth/owner-session.ts")
        self.assertIn("if (!isSameOrigin(request))", session)
        self.assertIn('mode !== "public" || !ownerSignInEnabled()', session)

    def test_access_list_is_owner_only_and_codes_are_not_the_token(self):
        route = _text(FORK, "apps/web/app/access/route.ts")
        self.assertIn("requireMaintainer(request)", route)
        world = _text(FORK, "apps/web/lib/auth/world-access.ts")
        self.assertIn('export const GUEST_COOKIE = "kazusa_guest";', world)
        self.assertIn("z.strictObject({ public: z.boolean() })", world)
        self.assertIn('role: z.enum(["play", "view"])', _text(FORK, "packages/client/src/access.ts"))

    def test_owner_sign_in_cookie_is_lax_and_never_the_token(self):
        session = _text(FORK, "apps/web/lib/auth/owner-session.ts")
        self.assertIn('export const OWNER_COOKIE = "kazusa_owner";', session)
        self.assertIn('`${issued}.${sign(secret, issued)}`', session)
        cookies = _text(FORK, "apps/web/lib/auth/cookies.ts")
        self.assertIn('"SameSite=Lax"', cookies)
        self.assertIn('"HttpOnly"', cookies)


@unittest.skipUnless(_has_checkout(UPSTREAM), "upstream submodule not initialized")
class TestPinnedUpstreamContract(_CommonContract, unittest.TestCase):
    """The pinned submodule snapshot (arrival reference, not what runs)."""

    BASE = UPSTREAM
    PINNED = PIN

    def test_upstream_pin_matches_reviewed_contract(self):
        self.assertEqual(
            _head(UPSTREAM), PIN,
            "upstream moved: re-review RUNBOOK §8 before shipping a viewer link",
        )

    def test_owner_sign_in_cookie_is_strict_same_site_in_this_snapshot(self):
        session = _text(UPSTREAM, "apps/web/lib/auth/owner-session.ts")
        self.assertIn('if (process.env.KAZUSA_OWNER_SIGN_IN !== "1") return undefined;', session)
        self.assertIn('"SameSite=Strict"', session)


if __name__ == "__main__":
    unittest.main()
