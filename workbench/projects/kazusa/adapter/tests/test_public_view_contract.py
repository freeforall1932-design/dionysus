"""Offline contract guard for the RUNBOOK §8 shareable live-view link.

This does not reimplement Kazusa's auth or viewer UI — upstream already ships
`npm run public`, visitor=`observe`, `/kazusa/events` SSE and HMAC owner
sign-in. It statically checks that the *pinned* upstream checkout still matches
the security promise our RUNBOOK makes, so a submodule bump or local edit
cannot silently turn a viewer-only link into a writable one.

Skipped when `upstream/` has not been initialized; run `scripts/bootstrap.sh`.
The owner-machine browser smoke test remains task B2 on the post-P3 board.
"""

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / "upstream"
RUNBOOK = ROOT / "RUNBOOK.md"
PIN = "158ef70454b8beaa323fa1bcc02884b465de5d8a"


def upstream_text(rel: str) -> str:
    return (UPSTREAM / rel).read_text(encoding="utf-8")


@unittest.skipUnless((UPSTREAM / "package.json").is_file(), "upstream submodule not initialized")
class TestPublicViewContract(unittest.TestCase):
    def test_upstream_pin_matches_reviewed_contract(self):
        head = subprocess.run(
            ["git", "-C", str(UPSTREAM), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        self.assertEqual(head, PIN, "upstream moved: re-review RUNBOOK §8 before shipping a viewer link")

    def test_public_script_clamps_role_and_enables_owner_sign_in(self):
        pkg = upstream_text("package.json")
        self.assertIn('"public": "node scripts/dev.mjs --public"', pkg)
        dev = upstream_text("scripts/dev.mjs")
        self.assertIn('KAZUSA_AUTH_MODE: "public"', dev)
        self.assertIn('KAZUSA_OWNER_SIGN_IN: "1"', dev)
        self.assertIn('cloudflared tunnel --url ${url}', dev)
        # Non-public dev must not enable public auth mode.
        compact = " ".join(dev.split())
        self.assertIn(
            '...(PUBLIC ? { KAZUSA_AUTH_MODE: "public", KAZUSA_OWNER_SIGN_IN: "1" } : {})',
            compact,
        )
        # Gateway stays loopback with local auth; only the frontend is public.
        self.assertIn('...(PUBLIC ? { KAZUSA_AUTH_MODE: "local" } : {})', compact)

    def test_visitor_is_observe_only_and_unknown_auth_mode_fails_closed(self):
        access = upstream_text("packages/client/src/access.ts")
        self.assertIn('visitor: ["observe"]', access)
        self.assertIn('owner: ["observe", "play", "manage"]', access)
        self.assertIn('return mode === "local" ? "owner" : "visitor";', access)
        self.assertIn('AuthModeSchema = z.enum(["local", "public", "trusted-proxy"])', access)
        self.assertIn('value === undefined ? "local" : value', access)

    def test_403_matrix_clamps_public_mode_to_visitor(self):
        helpers = upstream_text("apps/kazusa/plugins/kazusa/src/http/helpers.ts")
        self.assertIn('const role = mode === "public" ? "visitor" : parsed.data;', helpers)
        self.assertIn('if (!hasPermission(role, policy.permission)) {', helpers)
        self.assertIn("sendJson(res, 403, {", helpers)
        self.assertIn('return !hasPermission(role, "play");', helpers)

    def test_owner_cookie_is_hmac_signed_and_never_contains_the_token(self):
        session = upstream_text("apps/web/lib/auth/owner-session.ts")
        self.assertIn('KAZUSA_OWNER_SIGN_IN !== "1"', session)
        self.assertIn('OPENCLAW_GATEWAY_TOKEN?.trim()', session)
        self.assertIn('createHmac("sha256", secret)', session)
        self.assertIn('timingSafeEqual', session)
        self.assertIn('The cookie never holds the token', session)

    def test_sse_filters_to_observed_events_for_watchers(self):
        messaging = upstream_text("apps/kazusa/plugins/kazusa/src/messaging/http.ts")
        self.assertIn("route(\"events\", \"GET\"", messaging)
        self.assertIn("const watching = watchesOnly(role);", messaging)
        self.assertIn('type: "observed"', messaging)
        self.assertIn("player: null,", messaging)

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


if __name__ == "__main__":
    unittest.main()
