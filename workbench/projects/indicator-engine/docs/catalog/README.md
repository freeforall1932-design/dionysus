# docs/catalog/ — CP-1 behaviour catalogue

One page per indicator, written from **using the product in our own session** and
from public documentation. Record what the UI contract is, not how someone's code
implements it.

## Template

```markdown
# <Indicator> — catalogue

- **Pane:** main chart / separate pane
- **Plots:** (name, style, colours as we describe them)
- **Inputs:** (title, control type, default, min/max, step)
- **Precision:** decimals shown in the legend / status line
- **Warm-up:** first bar that shows a value, for the defaults and for two other settings
- **Legend behaviour:** what appears when the cursor hovers a bar
- **Edge behaviour:** flat series, zero range, single bar, gap
- **Observed:** date, symbol, interval, plan tier
```

## Rules

- A number in the catalogue is a reading, not a guess: name the date, symbol and
  interval it was read at.
- "I think it's Wilder-smoothed" is not a catalogue entry. Either observe the
  difference or leave it in `docs/conventions.md` as an open question.
- No screenshots of their UI are committed. Describe the layout in words.
- The owner signs off the set when all Tier-1 pages exist (CP-1 gate).
