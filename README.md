# india-day-trader

A Claude skill for Indian-market day trading: NSE stocks, Nifty / Bank Nifty / Fin Nifty / Sensex,
futures and options (including spreads). One script, ten commands: `hours`, `scan`, `orb`, `replay`,
`costs`, `size`, `options`, `bs`, `risk`, `ticket`.

**Education and tooling, not financial advice.** It never places an order. Most retail F&O traders lose
money. Replays are built from recent sessions, exclude costs and slippage, and are not predictions.
Not affiliated with NSE, Dhan, Angel One or Anthropic.

## Install
- Claude: download `india-day-trader.skill` from Releases (or zip the `india-day-trader/` folder) and add it under Settings > Skills.
- Claude Code: copy `india-day-trader/` into `~/.claude/skills/`.
- Standalone: `python3 india-day-trader/scripts/indiatrader.py --help` (Python 3.8+, standard library only).

## Quick start
```bash
export TRADER_DIR=./trader_in && mkdir -p $TRADER_DIR
cp india-day-trader/config.example.json $TRADER_DIR/config.json   # set YOUR limits
S="python3 india-day-trader/scripts/indiatrader.py"
$S orb NIFTY --write && $S replay --write
$S costs --segment futures --entry 24500 --exit 24560 --qty 75
```

## Test offline
```bash
python3 tests/make_fixtures.py        # synthetic Yahoo-format bars, no network
python3 india-day-trader/scripts/indiatrader.py orb NIFTY --offline tests/nifty5m.json --now "2026-11-27 16:00"
```

## Known gaps (PRs welcome)
- Only STT rows in `references/rates.json` are verified (rates from 1 Apr 2026). Verify the rest.
- Lot sizes, expiries, margins and holidays are intentionally not hardcoded; read them from the broker.
- Broker ticket field names (Dhan, Angel One SmartAPI) need checking against current docs.
- Yahoo 5-minute data is unofficial and delayed.
