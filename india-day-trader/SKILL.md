---
name: india-day-trader
description: >-
  Day-trading toolkit for the Indian market (NSE/BSE): stocks, Nifty / Bank Nifty / Fin Nifty / Sensex index, futures and options including spreads. Scans charts, times opening-range breakouts (long and short), replays a plan 10,000 times against the symbol's own recent 5-minute sessions, calculates full Indian costs (brokerage, STT at the April 2026 rates, exchange charges, stamp duty, GST), sizes trades by lots and max loss, analyses option strategies (payoff, breakevens, Black-Scholes Greeks), enforces a risk gate, and prints order tickets for Dhan or Angel One without ever placing them. Use whenever the user mentions Nifty, Bank Nifty, Sensex, NSE, BSE, intraday or MIS trading in India, F&O, lot size, option strategies like straddle, strangle, iron condor or bull call spread, STT or Indian brokerage charges, Dhan, Angel One or Zerodha order tickets, or asks for trading setups, possibilities or odds on any Indian stock or index, even if they do not name this skill.
---

# india-day-trader

One skill, ten tools, one script: `scripts/indiatrader.py`. Everything is IST. It
is education and tooling, not advice. Most retail F&O traders lose money
(SEBI's own studies say so); a good-looking replay does not change that.
It **never places an order**.

`${CLAUDE_SKILL_DIR}` is this skill's folder. Work files go in `$TRADER_DIR`
(default `./trader_in`): `config.json`, `plan.json`, `order.json`,
`journal.json`, `holidays.json`, `watchlist.json`.

```bash
S="python3 ${CLAUDE_SKILL_DIR}/scripts/indiatrader.py"
$S hours                                   # is NSE open? minutes to close
$S scan --symbols NIFTY,BANKNIFTY,RELIANCE # daily setups -> watchlist.json
$S orb NIFTY --write                       # opening-range breakout, long or short -> plan.json
$S replay --until 15:15 --write            # 10,000 replays + real history of the same rule
$S costs --segment futures --entry 24500 --exit 24560 --qty 75
$S size --entry 24500 --stop 24440 --lot-size 75 --margin-per-lot 120000
$S options --legs '[{"side":"buy","type":"CE","strike":24500,"premium":120,"qty":75}]'
$S bs --type CE --spot 24500 --strike 24500 --days 7 --iv 14
$S risk                                    # PASS / BLOCK order.json against config.json
$S ticket --broker dhan --security-id 13   # only prints after a risk PASS today
```

Flags worth knowing: `--now "2026-11-30 10:15"` pins the clock (IST),
`--offline FILE` reads a saved Yahoo chart JSON, `--seed` (default 19) makes a
replay repeatable, `--stop-rule mid|range`, `--r 2`, `--or-minutes 15`,
`--side long|short|both`.

## Workflow

1. **Setup once.** Copy `config.example.json` to `$TRADER_DIR/config.json` and
   ask the user for capital, max loss per trade, daily loss limit. Do not
   invent these: the defaults are deliberately small. Keep `holidays.json`
   (`{"holidays": ["2026-12-25"]}`) current; the NSE holiday list is not built in.
2. **Find.** `hours`, then `scan` (daily bars) to list charts matching a rule.
   A scan is a list of charts, not a list to buy.
3. **Time.** `orb SYMBOL --write` watches 5-minute bars. States: WAITING (with
   distance to the range), TRIGGERED (side, entry, stop, target) or refuses.
4. **Replay.** `replay --write`. Report in this order: four odds, price range
   at the end, average R, the real-history line, the verdict line exactly as
   printed, and the seed. Say once it is built from recent sessions and is not
   a prediction. If the verdict is a coin flip or break-even, say so plainly.
   If history and replay disagree, say that too.
5. **Cost it.** Run `costs` for the instrument. Always show how many points
   per unit the trade must move just to break even. Intraday index futures and
   options lose a large share of small targets to STT, brokerage and GST.
6. **Size it.** `size` in lots, never fractions. If one lot risks more than the
   max loss it REFUSES; do not shrink the stop or invent a smaller order.
   Suggest a defined-risk spread or a smaller instrument instead.
7. **Gate it.** Write `order.json`, run `risk`. BLOCK reasons are final for that
   order; fix the order, do not argue with the gate.
8. **Ticket.** `ticket --broker dhan|angel`. Show it, get an explicit "yes" for
   that one order in chat, and only then use the broker's own tool, which must
   still show its Allow card. Setup is in `references/broker-dhan-angel.md`.

## Instruments (read references before answering detail questions)

| User says | Do |
| --- | --- |
| stock intraday (MIS) | `orb`/`scan` on `SYMBOL.NS`, `costs --segment equity_intraday` |
| Nifty / Bank Nifty / Sensex "possibilities" | Index has no price you can trade: plan in index points with `orb NIFTY`, then trade via futures (`costs --segment futures`) or options. Say this. |
| futures | lot-size sizing, `--segment futures` costs, margin from the broker, not guessed |
| buying options | `options` payoff, `bs` Greeks, theta decay, `costs --segment options` |
| spreads, straddle, strangle, iron condor | `options --legs ...`; presets in `references/options-strategies.md`; defined-risk spreads pass the gate with `max_loss` and `defined_risk: true` |
| selling naked options | Warn about unlimited risk. `risk` blocks unless the user set `allow_naked_option_selling` themselves. |

## Facts that change: look them up, do not recall them

Lot sizes, weekly/monthly expiry weekdays, margin and MIS leverage, ban list,
holidays and the Dhan/Angel API field names all change. Get them from the
broker's instrument master (Dhan `api-scrip-master.csv`, Angel
`OpenAPIScripMaster.json`), the NSE site or a web search, and say where the
number came from. Only the STT rows in `references/rates.json` are verified
(rates from 1 April 2026: futures 0.05 %, options premium 0.15 %, intraday
equity 0.025 %, delivery 0.1 %). Exchange, stamp and SEBI rows are typical
values to confirm against the broker's brokerage calculator.

## Rules

- Every number comes from a run. Never round a coin flip up into an edge.
- Repeat the verdict and refusal lines the tool prints; do not soften them.
- Free Yahoo data is unofficial, delayed and 5-minute bars only. Index volume
  is usually zero, so `--vol-mult` does not work on indices.
- Replays and history exclude costs, slippage and gaps through the stop.
- Intraday positions must be flat before the broker's auto square-off
  (about 3:15-3:25 PM), which carries a penalty charge.
- Taxes: F&O is non-speculative business income and intraday equity is
  speculative income in India; both are reported as business income and may
  need an audit. Point the user to a chartered accountant; do not compute tax.
- Never place orders, never store broker keys in chat, never set an order tool
  to "Always allow". Paper trading first.

## What it never does

Place, modify or cancel an order; give a target or a tip; claim an edge;
size a position it has not risk-checked; hide costs.
