# Option strategy presets (pass to `options --legs`)

Replace strikes, premiums and qty (units = lots x lot size, get lot size from the
broker's instrument master). Premiums are what you actually see in the option chain.

All JSON is one line in the shell: `--legs '[...]'` or a path to a `.json` file.

| Strategy | Risk | Legs |
| --- | --- | --- |
| Long call / long put | premium paid | one buy leg |
| Bull call spread | defined | buy lower CE, sell higher CE |
| Bear put spread | defined | buy higher PE, sell lower PE |
| Long straddle | premium paid | buy CE + buy PE, same strike |
| Long strangle | premium paid | buy OTM CE + buy OTM PE |
| Iron condor | defined | sell OTM PE, buy further PE, sell OTM CE, buy further CE |
| Short straddle/strangle | UNDEFINED | sell CE + sell PE (blocked by `risk` by default) |

Example, bull call spread:
`[{"side":"buy","type":"CE","strike":24500,"premium":120,"qty":75},{"side":"sell","type":"CE","strike":24700,"premium":50,"qty":75}]`

Reading the output: max profit/loss and breakevens are at EXPIRY. A day trade exits
earlier, when time value and implied volatility still matter: use `bs` to see delta
and theta/day, and expect IV to fall after events (IV crush).

Gate it: put `"max_loss"` (positive rupees) and `"defined_risk": true` in `order.json`
for spreads; `risk` then judges max_loss against your per-trade limit.
