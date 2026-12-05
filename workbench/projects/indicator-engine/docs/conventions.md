# Conventions — how the engine handles the edges

**Status: draft.** CP-3 fills this in. Each row must end up marked
`public-formula` (derived from published math), `dated-observation` (read from our
own session on a stated date) or `open-question` (not settled — the indicator using
it cannot be marked `verified`).

Nothing here is copied from anyone's source. Where public sources disagree, both
readings are listed and the deciding observation is named.

## 1. Seeding a smoothing chain

| Question | Current answer | Evidence |
|---|---|---|
| Does the first RMA value equal the SMA of the first *n* inputs, or the first input? | Both are defensible; the difference decays geometrically with α. Record the first value our session shows at a known bar for a known series. | open-question |
| Does EMA seed with SMA or with the first input? | Same question, α = 2/(n+1). | open-question |
| Is the seed point counted in warm-up? | Assume yes: the seed bar carries the first non-null value. | public-formula |

## 2. Warm-up and NaN policy

| Question | Current answer | Evidence |
|---|---|---|
| Representation of warm-up | `null`, never `0`, never back-filled. A probe asserts the null. | project rule |
| MACD warm-up | Signal smoothing starts from the first MACD value, so signal warm-up > MACD warm-up. Chain is the sum of both stages, not the larger. | public-formula |
| Bollinger warm-up | Same as its basis SMA length; the stdev window starts at the same bar. | public-formula |
| RSI warm-up when `length = 14` | First value exists once 15 closes are available (14 changes). | public-formula |

## 3. Volatility and range

| Question | Current answer | Evidence |
|---|---|---|
| True range on the first bar | `high - low` (no previous close). | public-formula |
| ATR smoothing | Wilder's RMA, not SMA. Confirm on a flat-then-spike series. | open-question |
| ATR with `high == low` | Contributes 0; series does not stall. | public-formula |

## 4. Session-sensitive series

> The artifacts show TV treats session/interval construction as its own layer
> (`studylib.sdk`: `SessionsSpec`, `IntradayBarBuilder`, `MultidayBarBuilder`,
> `BusinessDay`). We mirror that: session handling lives in
> [`src/bars.js`](../src/bars.js) (`E-6`, written up in
> [sessions-2026-12-02.md](sessions-2026-12-02.md)), and indicators receive bars
> plus an explicit session spec — they never guess.


| Question | Current answer | Evidence |
|---|---|---|
| Where does VWAP reset? | At `sessionResetIndex(bars, session)`: the first bar of each session, keyed by the day the session *opened* (an 18:00→17:00 window keys as the opening day). Exchange timezone, not UTC midnight, for equities; one reset, at the start, for a continuous market. DST-correct — asserted either side of both 2026 changes. | public-formula + `tests/bars.test.js` |
| Which session does a symbol use? | Supplied by the caller as a session spec; the module never infers one. `{ continuous: true }` for crypto spot, an exchange window for equities/futures. Choosing the set is `U-13`. | project rule (`E-6`) |
| Typical price for VWAP | Public variants: `(h+l+c)/3` and `(h+l+2c)/4`. Pick by observation on a known bar. | open-question |
| Zero-volume bars in VWAP | Skip the bar (held value) or extend the window with weight 0 — same number, different NaN behaviour. | open-question |

## 5. Structured indicators

| Question | Current answer | Evidence |
|---|---|---|
| ADX smoothing | Wilder RMA on DX; the first ADX appears after 2·n−1 bars. | public-formula |
| ADX when DI both zero | DX defined as 0, not NaN. | open-question |
| Ichimoku displacement | Default 26, plotted forward; the shifted cloud is a render offset, not a data shift. | public-formula |
| Supertrend flip rule | Flip when close crosses the band that is currently active (not both bands). | public-formula |

## 6. Gaps and irregular series

| Question | Current answer | Evidence |
|---|---|---|
| Missing bar inside a window | The engine consumes the bars it is given. A gap is a caller concern: reindex before calling, or accept that windows count bars, not time. `detectGaps` reports holes (count and whether they cross a session) and never fills them. | project rule + `tests/bars.test.js` |
| Duplicate timestamps | Rejected at load (`tests/contract.test.js`), not silently deduplicated. | project rule |
| Out-of-order bars | Rejected at load. | project rule |

## How to close an open question

1. Build two candidate implementations that differ **only** in the unknown.
2. Find a bar where they disagree by more than the display precision.
3. Read that bar's value in our own session; record symbol, interval, settings,
   date, tier here.
4. Keep the candidate that matches; delete the other; mark the row
   `dated-observation`.

That procedure is why CP-2 exists before CP-3: without probes, "resolve the
convention" is opinion.
