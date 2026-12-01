# fixtures/ — committed probes

One JSON file per probe, validated by `schemas/probe.schema.json` (run
`python3 tools/validate_schemas.py`).

## Rules

1. **Every number names its origin.** `source.kind` is one of `binance-public`,
   `own-session-reading`, `engine-self`, `synthetic`. A fixture without a source
   is not evidence.
2. **`engine-self` never proves anything.** A value this engine produced can only
   round-trip; using it as ground truth would make the parity harness compare the
   engine with itself.
3. **`own-session-reading` needs `consented_by_owner: true` and a `plan_tier`.** It
   is a handful of reference points from our own licensed session, not a dataset.
4. **Nulls are assertions.** `value: null` says "the indicator has no value here";
   the contract test requires nulls to form a prefix (warm-up), never a hole in the
   middle.
5. **Tolerance is part of the claim.** `tolerance.absolute` is the largest error
   that still counts as a match; display precision is the usual value.

## Naming and shape

```
fixtures/<indicator>-<symbol>-<interval>-<theme>.json
```

`settings` keys must exist in the matching spec's `inputs[]`. `expected` entries
are per output series per bar, so a MACD probe carries `macd`, `signal` and `hist`.

## Re-deriving a probe

Public-feed probes should be re-fetchable, e.g. Binance spot klines:

```sh
curl -s "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1h&limit=200" \
  | python3 -c "import json,sys; [print(r[0], r[1], r[2], r[3], r[4], r[5]) for r in json.load(sys.stdin)]"
```

Keep the request parameters in `source.note` so the capture can be reproduced.
