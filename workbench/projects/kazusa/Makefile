# Offline checks for the Kazusa Dionysus-side prototype.
# Usage: make check   (or: bash scripts/bootstrap.sh for a fresh clone)
.PHONY: check adapter-check overlay-check story-check bootstrap

check: adapter-check overlay-check story-check
	@echo "All Kazusa offline checks passed."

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
