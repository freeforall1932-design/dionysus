# Offline checks for the Kazusa Dionysus-side prototype.
# Usage: make check   (or: bash scripts/bootstrap.sh for a fresh clone)
.PHONY: check adapter-check overlay-check story-check smoke-check quest-check bootstrap

check: adapter-check overlay-check story-check smoke-check quest-check
	@echo "All Kazusa offline checks passed."

smoke-check:
	@echo "==> Public-view smoke mock tests"
	node --test scripts/public_view_smoke.test.mjs

quest-check:
	@echo "==> Quest and event bench tests"
	cd quest-bench && npm test

adapter-check:
	@echo "==> Python adapter tests"
	python3 -m unittest discover -s adapter/tests

overlay-check:
	@echo "==> TS overlay typecheck + tests"
	cd overlay && npm run typecheck && npm test

story-check:
	@echo "==> Story-overlay file-call tests"
	node --experimental-strip-types story-overlay/file-calls.test.ts

bootstrap:
	bash scripts/bootstrap.sh
