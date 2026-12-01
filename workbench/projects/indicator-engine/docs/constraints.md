# Constraints — the rulebook for this project

Every later step obeys this page. If a task conflicts with it, this page wins.

## 1. Scope

**Allowed inputs**

- Human-written observation notes and our own DevTools/console probes made on
  our own account, in our own browser, in a normal (non-automated, non-bulk)
  session.
- Public mathematics: published indicator definitions, papers, textbooks, and
  public documentation of the formulas.
- Public exchange market data (e.g. Binance public `kline` REST/WebSocket).
- This repository's own fixtures and specs.

**Not used as inputs**

- TradingView bundles, minified or unminified source, decompiled output, `.asar`
  contents, or extracted JS read out of their packages.
- TradingView network/WebSocket payloads replayed as a data source, bulk scraping,
  bots/macros/agents driving the site, or DevTools automation at scale.
- Closed-source community scripts (their source is not readable to us, and their
  output is not ours to redistribute).
- TradingView text, icons, CSS, layout assets, name, logo, or a visual clone of
  their product.

## 2. Access rules

- Reading values that are displayed to us in our own session is fine (that is just
  using the product). Recording those readings as probe fixtures is fine for
  **private** validation.
- Anything that involves defeating an access control, circumventing a paywall, or
  automating the site is out. No exceptions, no "temporary" exceptions.
- Nothing in this project is built to run against TradingView's servers. The
  engine is offline and deterministic: bars in, series out.

## 3. Data handling

- Committed fixtures are **our own data or public data**: Binance public candles,
  and values computed by this engine. They are re-derivable by anyone who runs the
  tools in `tools/`.
- Readings captured from a licensed session may be committed **only** as small,
  consented reference points whose provenance is named (symbol, interval, capture
  date, plan tier). They are not a dataset, not a feed, and not a redistribution
  of their product. If the owner wants them out, they come out.

## 4. Licensing

- This project ships under the repository's own licence terms; nothing from
  TradingView is relicensed.
- "TradingView" is used only nominatively, to say what we are compatible with.
  No logo, no icon set, no copied CSS, no product-lookalike UI, no claim of
  affiliation.

## 5. Fidelity gate (replaces "100% parity by copying")

An indicator passes when, on the committed fixture set:

1. every probe value matches to the display precision TradingView shows it at, and
2. `specs/<indicator>.md` documents the conventions that produce that match
   (seeding, warm-up, NaN policy, session reset), and
3. the difference table in the parity report is either empty or every remaining
   difference is an explicitly accepted one with a reason.

If we cannot find a formula that reproduces an observed value from public math and
observation, the indicator stays **unshipped** and the open question is logged.
We do not fill the gap with someone else's code.

## 6. Agent stop condition

- If a task needs a prohibited input, the agent stops, says which input is needed,
  and proposes the legal substitute (probe harder, publish the math, ask the owner
  for a consented reading).
- The agent never treats "delete the constraint" as the resolution.
- Human sign-off is required at CP-1, CP-2, CP-3 and CP-8. Those are not the
  agent's to check off.
