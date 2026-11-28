# Indian market notes (verify anything dated before trading)

- Session IST: pre-open 9:00-9:15, continuous 9:15-15:30. Index and stock F&O follow
  the same hours. Intraday (MIS) is auto squared-off by brokers around 15:15-15:25.
- Weekends and exchange holidays are closed; a special Muhurat session can exist.
  Holidays are NOT built in: keep `holidays.json` current from the NSE list.
- Lot sizes are set by the exchange and revised periodically. Expiry weekdays for
  weekly and monthly contracts were changed by SEBI/NSE in recent years. Read both
  from the broker's instrument master or NSE, never from memory.
- Stocks in the F&O ban period (open interest over 95% of the limit) allow only
  position-reducing trades. Check NSE's daily ban list before any stock F&O idea.
- Circuit limits apply to stocks (and index-wide halts exist). A stop is not
  guaranteed in a circuit or a gap; the tool's replay counts a gap as -1R, a real fill can be worse.
- Short selling intraday is allowed in cash equity (MIS) and futures; for options
  you buy a put instead. Short options carry margin and, if naked, undefined risk.
- Costs (see `rates.json`): brokerage, STT, exchange transaction charges, SEBI fee,
  stamp duty (buy side), GST on brokerage + exchange + SEBI. STT rates from
  1 April 2026 are verified: equity intraday 0.025% sell, delivery 0.1% both,
  futures 0.05% sell, options premium 0.15% sell, exercised options 0.15%.
- Tax: F&O = non-speculative business income; intraday equity = speculative business
  income. Loss carry-forward and tax-audit thresholds apply. Use a chartered accountant.
