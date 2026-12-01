# parity/ — CP-7 harness

Compares the engine against the committed probes and writes
`parity-report.json` (validated by `schemas/parity-report.schema.json`).

## Contract

```
python3 parity/run.py --fixtures fixtures --out parity/parity-report.json
```

- Exit 0 only when **every** probe matches within its declared tolerance and the
  unaccepted-difference count is 0.
- `--allow-accepted` keeps a run green when every remaining difference has
  `accepted: true` and a written `reason`. An accepted difference is a debt with a
  name, not a pass.
- The report records the engine version and the git commit so a green run can be
  reproduced.

## What the harness must never do

- Compare the engine with itself (`source.kind: engine-self` fixtures are excluded
  from the verdict).
- Skip a probe because the indicator is unimplemented — that is `no-probes` /
  `blocked` in the report, visible, never silent.
- Loosen tolerance to reach green. Tolerance lives in the fixture, not in the
  harness, and a tolerance widened after seeing a failure is a note in the diff.

## Report shape

Per indicator: `status`, `checked`, `matched`, `max_abs_error`, `differences[]`.
Per difference: `probe`, `output`, `t`, `expected`, `actual`, `delta`,
`accepted`, `reason`. The summary carries `verdict: "pass" | "fail"`.

The harness itself is CP-7 work; this page fixes the contract so CP-6 tests and
CP-8 sign-off have something to agree with.
