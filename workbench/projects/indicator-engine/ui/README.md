# ui/ — the chart that feels like a trading terminal

A zero-dependency Node server plus a browser page. The page is a static shell;
all market data arrives through the server's own endpoints.

```sh
node ui/server.mjs     # http://0.0.0.0:4173
```

| Path | What |
|---|---|
| `index.html` | the layout: toolbar · chart · legend · status bar |
| `static/style.css` | our palette and spacing (five CSS variables decide the look) |
| `src/chart.js` | chart construction, series, crosshair→legend, indicator add/remove |
| `src/indicators.js` | 20 studies + the primitives they share (sma/ema/rma/stdev/tr/sum) |
| `src/settings.js` | modal editor generated from each study's input schema |
| `src/drawings.js` | horizontal line + trendline on an SVG layer, re-projected on pan/zoom |
| `src/data.js` | klines → chart bars, and the interval mapping |
| `server.mjs` | static files, `/api/klines`, and a **UDF data feed** (`/udf/*`) |
| `vendor/` | `lightweight-charts` 4.2.3, Apache-2.0, with its licence text |

## Licensing boundary

`vendor/` is TradingView's own chart renderer under Apache-2.0 — vendored, with
the licence kept beside it, and named in the README. Nothing else in `ui/` comes
from TradingView: the CSS, the layout, the indicator code and the server are
ours. Do not add their icons, fonts, colours-as-files, or the proprietary
`charting_library` build here.

## How the pieces talk

```
browser ──/api/klines──► server ──► api.binance.com (public, no key)
browser ──/udf/*──────► server ──► same candles, TV's documented column format
```

The UDF endpoints exist so the identical data source can drive either our chart
or TradingView's widget without a second adapter. See
[`../docs/ui-recipe-2026-11-30.md`](../docs/ui-recipe-2026-11-30.md).

## Data sources

| Reachable? | Source | Flag |
|---|---|---|
| yes | Binance public `/api/v3/klines` via `/api/klines` | `synthetic:false` → status says `live Binance` |
| no | `fixtures/synthetic-btc-like-1h.json` (600 deterministic bars) | `synthetic:true` → `SYNTH` badge, status says `not a quote` |

## Known gaps

- v4 of lightweight-charts has no multi-pane API; oscillators render in a second
  chart whose time scale is synced both ways (see the recipe, §2/§8).
- Settings dialogs are not generated yet — indicators run on defaults.
- No live stream yet; `/udf/history` is request/response only.
