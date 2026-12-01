# src/indicators/ — one module per indicator

CP-6 fills this directory. The contract is fixed here so the parity harness and the
settings generator can be written against it:

```js
// src/indicators/rsi.js
import { assertBars, InputError } from "../index.js";

export default {
  id: "rsi",
  displayName: "Relative Strength Index",
  defaults: { length: 14, source: "close" },
  outputIds: ["rsi"],
  compute(bars, settings = {}) {
    assertBars(bars);
    const { length, source } = { ...this.defaults, ...settings };
    if (!Number.isInteger(length) || length < 1) throw new InputError("length must be a positive integer");
    // ... returns { rsi: (number|null)[] } aligned with bars
  },
};
```

Rules every module follows:

1. **Pure.** No clock, no network, no filesystem, no module-level mutable state.
2. **Aligned.** Returned arrays are exactly `bars.length` long; warm-up is `null`.
3. **Validated.** Call `assertBars` first, and throw `InputError` for a bad setting.
   Do not clamp silently.
4. **Spec-tied.** `id`, `defaults` and `outputIds` must equal the sibling spec's
   `indicator`, input defaults and outputs.
5. **No magic constants.** Anything unexplained is an `open-question` in
   `docs/conventions.md`, not a number in the code.

## Order of arrival

`sma.js` → `ema.js` → `atr.js` (needs `rma.js`) → `rsi.js` → `macd.js` →
`bb.js` (needs `stdev.js`) → `vwap.js`, then Tier 2. Shared primitives live in
`src/indicators/lib/` and are tested on their own.
