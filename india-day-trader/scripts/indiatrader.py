#!/usr/bin/env python3
"""india-day-trader: one CLI for Indian-market day trading (NSE stocks, index,
futures, options). Education and tooling, not advice. Never places an order.

Subcommands: hours, scan, orb, replay, costs, size, options, bs, risk, ticket
All times are IST. Work files live in $TRADER_DIR (default ./trader_in).
"""
import argparse, gzip, hashlib, json, math, os, random, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone, time as dtime

IST = timezone(timedelta(hours=5, minutes=30))
HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "references")
WORK = os.environ.get("TRADER_DIR", "trader_in")
SESSION_BARS = 75  # 9:15..15:30 in 5-minute bars
TICK = 0.05
ALIASES = {"NIFTY": "^NSEI", "NIFTY50": "^NSEI", "BANKNIFTY": "^NSEBANK",
           "FINNIFTY": "NIFTY_FIN_SERVICE.NS", "SENSEX": "^BSESN"}
DEFAULT_CFG = {"paper": True, "capital": 500000, "max_loss_per_trade": 1000,
               "daily_loss_limit": 3000, "max_trades_per_day": 3, "min_rr": 1.5,
               "max_lots": 2, "entry_window": ["09:30", "14:45"], "flat_by": "15:15",
               "allow_shorts": True, "allow_naked_option_selling": False,
               "cash_buffer_pct": 10}


# ---------- small helpers ----------
def die(msg, code=1):
    print(msg)
    sys.exit(code)

def load_json(path, default=None):
    try:
        with open(path, "rb") as f:
            raw = f.read()
        if path.endswith(".gz"):
            raw = gzip.decompress(raw)
        return json.loads(raw)
    except FileNotFoundError:
        return default

def save_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2, default=str)

def now_ist(s=None):
    if s:
        return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    return datetime.now(IST)

def hhmm(s):
    h, m = s.split(":")
    return dtime(int(h), int(m))

def fmt_t(dt):
    return dt.strftime("%I:%M %p").lstrip("0")

def round_tick(x, mode="nearest"):
    q = x / TICK
    q = math.floor(q + 1e-9) if mode == "down" else math.ceil(q - 1e-9) if mode == "up" else round(q)
    return round(q * TICK, 2)

def cfg_load():
    c = dict(DEFAULT_CFG)
    c.update(load_json(os.path.join(WORK, "config.json"), {}) or {})
    return c

def holidays():
    h = set()
    for path in (os.path.join(WORK, "holidays.json"), os.path.join(REF, "holidays.json")):
        h |= set((load_json(path, {}) or {}).get("holidays", []))
    return h

def session_status(now):
    d = now.date()
    if d.weekday() >= 5:
        return "closed", "weekend"
    if d.isoformat() in holidays():
        return "closed", "exchange holiday (from holidays.json)"
    t = now.time()
    if t < dtime(9, 0): return "closed", "before pre-open (opens 9:15 AM IST)"
    if t < dtime(9, 15): return "pre-open", "pre-open session, continuous trading from 9:15 AM"
    if t < dtime(15, 30): return "open", "continuous trading"
    if t < dtime(16, 0): return "closed", "closing session, no new intraday entries"
    return "closed", "after market hours"

def yf_symbol(s):
    s = s.strip().upper()
    if s in ALIASES: return ALIASES[s]
    if s.startswith("^") or "." in s: return s
    return s + ".NS"


# ---------- data ----------
def yahoo(symbol, rng, interval, offline=None):
    try:
        if offline:
            raw = load_json(offline)
        else:
            url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s"
                   % (urllib.parse.quote(symbol), rng, interval))
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            raw = json.loads(urllib.request.urlopen(req, timeout=15).read())
        r = raw["chart"]["result"][0]
        ts, q = r["timestamp"], r["indicators"]["quote"][0]
    except Exception as e:
        die("Could not get %s bars (%s). Yahoo is unofficial and may be blocked or lagging; "
            "retry, or pass --offline FILE." % (symbol, type(e).__name__))
    bars = []
    for i, t in enumerate(ts):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c): continue
        bars.append({"t": datetime.fromtimestamp(t, IST), "o": o, "h": h, "l": l, "c": c,
                     "v": (q.get("volume") or [0] * len(ts))[i] or 0})
    return bars

def by_day(bars):
    d = {}
    for b in bars: d.setdefault(b["t"].date(), []).append(b)
    return d

def is_full(day):
    return (len(day) == SESSION_BARS and day[0]["t"].time() == dtime(9, 15)
            and day[-1]["t"].time() == dtime(15, 25))

def drop_open_bar(bars, now):
    return [b for b in bars if b["t"] + timedelta(minutes=5) <= now]


# ---------- ORB logic (long and short) ----------
def orb_signal(day, or_min=15, last_entry=dtime(14, 45), vol_mult=0, side="both"):
    n = or_min // 5
    if len(day) < n: return None
    hi, lo = max(b["h"] for b in day[:n]), min(b["l"] for b in day[:n])
    avg_v = sum(b["v"] for b in day[:n]) / n
    for i in range(n, len(day)):
        b = day[i]
        if b["t"].time() > last_entry: break
        if vol_mult and avg_v and b["v"] < vol_mult * avg_v: continue
        if b["c"] > hi and side in ("both", "long"):
            return {"side": "long", "idx": i, "or_high": hi, "or_low": lo, "entry": b["c"], "bar": b}
        if b["c"] < lo and side in ("both", "short"):
            return {"side": "short", "idx": i, "or_high": hi, "or_low": lo, "entry": b["c"], "bar": b}
    return {"side": None, "or_high": hi, "or_low": lo, "n_bars": len(day)}

def make_plan(sig, stop_rule, r_mult, stop_price=None):
    e, hi, lo, long_ = sig["entry"], sig["or_high"], sig["or_low"], sig["side"] == "long"
    mid = (hi + lo) / 2
    if stop_price: s = stop_price
    elif stop_rule == "range": s = lo if long_ else hi
    else: s = mid
    s = round_tick(s, "down" if long_ else "up")
    e = round_tick(e)
    risk = e - s if long_ else s - e
    if risk <= 0: return None
    tgt = round_tick(e + r_mult * risk if long_ else e - r_mult * risk)
    return {"entry": e, "stop": s, "target": tgt, "risk": round(risk, 2), "target_r": r_mult}

def walk(bars, start, end, side, stop, target):
    for i in range(start + 1, end + 1):
        b = bars[i]
        if side == "long":
            if b["l"] <= stop: return "stop", i
            if b["h"] >= target: return "target", i
        else:
            if b["h"] >= stop: return "stop", i
            if b["l"] <= target: return "target", i
    return "neither", end

def until_index(until):
    mins = (until.hour * 60 + until.minute) - (9 * 60 + 15)
    return max(0, min(SESSION_BARS - 1, mins // 5 - 1))


def cmd_orb(a):
    now = now_ist(a.now)
    st, why = session_status(now)
    bars = drop_open_bar(yahoo(yf_symbol(a.symbol), "5d", "5m", a.offline), now)
    days = by_day(bars)
    if not days: die("No 5-minute bars returned for %s." % a.symbol)
    d = max(days)
    day = days[d]
    print("%s  %s IST  market %s (%s)" % (a.symbol.upper(), now.strftime("%Y-%m-%d %H:%M"), st, why))
    if d != now.date():
        print("Latest bars are from %s, not today: not live. Showing that session." % d)
    nor = a.or_minutes // 5
    if len(day) < nor:
        die("Opening range (%d min) not complete yet: %d bar(s) so far." % (a.or_minutes, len(day)))
    sig = orb_signal(day, a.or_minutes, hhmm(a.last_entry), a.vol_mult, a.side)
    print("Opening range %d min: %.2f to %.2f" % (a.or_minutes, sig["or_low"], sig["or_high"]))
    if not sig["side"]:
        last = day[-1]["c"]
        dist_hi, dist_lo = sig["or_high"] - last, last - sig["or_low"]
        print("WAITING. Last close %.2f: %.2f below the range high, %.2f above the range low." %
              (last, dist_hi, dist_lo))
        return
    plan = make_plan(sig, a.stop_rule, a.r, a.stop_price)
    if not plan: die("TRIGGERED but the stop is not beyond the entry; refusing (no valid plan).")
    t_end = sig["bar"]["t"] + timedelta(minutes=5)
    plan.update({"symbol": a.symbol.upper(), "yf": yf_symbol(a.symbol), "date": d.isoformat(),
                 "side": sig["side"], "entry_idx": sig["idx"], "entry_time": fmt_t(t_end),
                 "or_high": sig["or_high"], "or_low": sig["or_low"], "or_minutes": a.or_minutes,
                 "stop_rule": a.stop_rule if not a.stop_price else "price"})
    print("TRIGGERED %s at %s: entry %.2f, stop %.2f (%s), target %.2f (%.1fR), risk %.2f/unit." %
          (plan["side"].upper(), plan["entry_time"], plan["entry"], plan["stop"], plan["stop_rule"],
           plan["target"], plan["target_r"], plan["risk"]))
    if a.write:
        save_json(os.path.join(WORK, "plan.json"), plan)
        print("Saved %s/plan.json" % WORK)
    print("Index plans are in index points. You trade them through futures/options; see `size` and `options`.")


# ---------- replay (Monte Carlo + real history) ----------
def cmd_replay(a):
    plan = load_json(a.plan or os.path.join(WORK, "plan.json"))
    if not plan: die("No plan found. Run `orb --write` first or pass --plan FILE.")
    now = now_ist(a.now)
    bars = drop_open_bar(yahoo(plan["yf"], "60d", "5m", a.offline), now)
    days = by_day(bars)
    pdate = datetime.strptime(plan["date"], "%Y-%m-%d").date()
    past = [(d, days[d]) for d in sorted(days) if d < pdate and is_full(days[d])]
    if len(past) < 20:
        die("Only %d full past sessions in the data; need at least 20. Refusing." % len(past))
    # per-bar-index ratio pools (o,h,l,c over previous close)
    pool = [[] for _ in range(SESSION_BARS)]
    prev = None
    for d, day in past:
        for i, b in enumerate(day):
            pc = prev if i == 0 and prev else (day[i - 1]["c"] if i else b["o"])
            pool[i].append((b["o"] / pc, b["h"] / pc, b["l"] / pc, b["c"] / pc))
        prev = day[-1]["c"]
    side, entry, stop, tgt = plan["side"], plan["entry"], plan["stop"], plan["target"]
    sgn = 1 if side == "long" else -1
    risk = abs(entry - stop)
    if risk <= 0 or (side == "long" and not stop < entry < tgt) or (side == "short" and not tgt < entry < stop):
        die("Plan does not make sense (stop/entry/target out of order). Refusing.")
    ei, ui = plan["entry_idx"], until_index(hhmm(a.until))
    if ui <= ei: die("--until %s is not after the entry bar." % a.until)
    cands = []
    for i in range(SESSION_BARS):
        c = []
        for j in range(max(0, i - a.window), min(SESSION_BARS - 1, i + a.window) + 1): c += pool[j]
        cands.append(c)
    rnd = random.Random(a.seed)
    cnt = {"target": 0, "stop": 0, "neither": 0}; green = 0; rs = []; finals = []
    for _ in range(a.replays):
        p = entry; res = "neither"
        for i in range(ei + 1, ui + 1):
            ro, rh, rl, rc = rnd.choice(cands[i])
            h, l, c = p * rh, p * rl, p * rc
            if side == "long":
                if l <= stop: res = "stop"; break
                if h >= tgt: res = "target"; break
            else:
                if h >= stop: res = "stop"; break
                if l <= tgt: res = "target"; break
            p = c
        cnt[res] += 1
        if res == "stop": p = stop
        elif res == "target": p = tgt
        r = -1 if res == "stop" else plan["target_r"] if res == "target" else sgn * (p - entry) / risk
        rs.append(r); finals.append(p)
        if res == "target" or (res == "neither" and sgn * (p - entry) > 0): green += 1
    n = a.replays
    finals.sort()
    pct = lambda q: finals[min(n - 1, int(q * n))]
    print("%d replays of the rest of the session, bar %d to %s IST, seed %d." % (n, ei + 1, a.until, a.seed))
    print("  target first %5.1f %%" % (100 * cnt["target"] / n))
    print("  stop first   %5.1f %%" % (100 * cnt["stop"] / n))
    print("  neither      %5.1f %%   still open at %s" % (100 * cnt["neither"] / n, a.until))
    print("  green        %5.1f %%" % (100 * green / n))
    print("  Price at %s: median %.2f, 90 %% of replays between %.2f and %.2f." %
          (a.until, pct(.5), pct(.05), pct(.95)))
    print("  Average R: %+.3f" % (sum(rs) / n))
    # real history of the same rule
    h = {"target": 0, "stop": 0, "neither": 0}; hr = []
    for d, day in past:
        sig = orb_signal(day, plan["or_minutes"], hhmm(a.last_entry), 0, side)
        if not sig or sig["side"] != side: continue
        pl = make_plan(sig, plan["stop_rule"] if plan["stop_rule"] != "price" else "mid", plan["target_r"])
        if not pl or sig["idx"] >= ui: continue
        res, i = walk(day, sig["idx"], ui, side, pl["stop"], pl["target"])
        h[res] += 1
        hr.append(-1 if res == "stop" else pl["target_r"] if res == "target"
                  else sgn * (day[ui]["c"] - pl["entry"]) / pl["risk"])
    fired = sum(h.values())
    print("History: the same rule on %d real past sessions fired %d times: %d target, %d stop, %d neither.%s" %
          (len(past), fired, h["target"], h["stop"], h["neither"],
           " Average R %+.3f." % (sum(hr) / fired) if fired else ""))
    hit = cnt["target"] + cnt["stop"]
    if hit:
        be = 1 / (1 + plan["target_r"]); share = cnt["target"] / hit; diff = share - be
        lean = "target" if diff > 0 else "stop"
        if abs(diff) < .05:
            v = "Close to a coin flip" if abs(plan["target_r"] - 1) < 1e-9 else "Close to break-even"
        elif abs(diff) < .15: v = "Leans toward the %s" % lean
        else: v = "Strongly toward the %s" % lean
        print("%s: target first %.1f %% vs stop first %.1f %% (break-even at %.0f %% of decided replays, got %.0f %%)." %
              (v, 100 * cnt["target"] / n, 100 * cnt["stop"] / n, 100 * be, 100 * share))
    if cnt["neither"] / n > .4:
        print("%.0f %% of replays hit neither by %s; the price then decides those." % (100 * cnt["neither"] / n, a.until))
    print("Built from the last %d sessions of this symbol. Not a prediction; news, results and "
          "expiry-day moves can do what those sessions never did. Costs are NOT included: run `costs`." % len(past))
    if a.write:
        save_json(os.path.join(WORK, "replay.json"), {"plan": plan, "odds": cnt, "history": h, "seed": a.seed})


# ---------- scan ----------
def rsi(closes, n=14):
    if len(closes) <= n: return None
    g = l = 0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]; g += max(d, 0); l += max(-d, 0)
    g /= n; l /= n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        g = (g * (n - 1) + max(d, 0)) / n; l = (l * (n - 1) + max(-d, 0)) / n
    return 100 if l == 0 else 100 - 100 / (1 + g / l)

def cmd_scan(a):
    if a.symbols: syms = [s for s in a.symbols.split(",") if s.strip()]
    else:
        path = a.watchlist or os.path.join(REF, "watchlist.example.txt")
        syms = [l.strip() for l in open(path) if l.strip() and not l.startswith("#")]
    hits, failed = [], []
    for s in syms:
        try:
            bars = yahoo(yf_symbol(s), "6mo", "1d", a.offline)
        except SystemExit:
            failed.append(s); continue
        if len(bars) < 30: failed.append(s); continue
        c = [b["c"] for b in bars]; v = [b["v"] for b in bars]; last = bars[-1]
        tags = []
        if c[-1] > max(c[-21:-1]): tags.append("20d closing-high breakout")
        if c[-1] < min(c[-21:-1]): tags.append("20d closing-low breakdown")
        r = rsi(c)
        if r is not None and r < 30: tags.append("oversold RSI %.0f" % r)
        if r is not None and r > 70: tags.append("overbought RSI %.0f" % r)
        av = sum(v[-21:-1]) / 20
        if av and v[-1] > 2 * av: tags.append("volume %.1fx 20d avg" % (v[-1] / av))
        if tags:
            hits.append({"symbol": s.upper(), "close": round(c[-1], 2), "date": last["t"].date().isoformat(),
                         "chg_pct": round(100 * (c[-1] / c[-2] - 1), 2), "tags": tags})
        time.sleep(0 if a.offline else 0.3)
    print("Scanned %d, %d match, %d failed." % (len(syms), len(hits), len(failed)))
    for h in hits:
        print("  %-12s %9.2f  %+5.2f%%  %s" % (h["symbol"], h["close"], h["chg_pct"], "; ".join(h["tags"])))
    print("A scan is a list of charts matching a rule, not a list to buy.")
    save_json(os.path.join(WORK, "watchlist.json"), {"mode": "daily", "hits": hits, "failed": failed})


# ---------- costs ----------
def charges(seg, buy_val, sell_val, rates, flat=None, pct=None, orders=2):
    s = rates["segments"][seg]; b = rates["brokerage"][seg]
    flat = b["flat"] if flat is None else flat
    pct = b["pct"] if pct is None else pct
    per = lambda val: min(flat, pct * val) if (flat and pct) else (flat if flat else pct * val)
    brokerage = (per(buy_val) if buy_val else 0) + (per(sell_val) if sell_val else 0)
    stt = s["stt_sell"] * sell_val + s["stt_buy"] * buy_val
    txn = s["txn"] * (buy_val + sell_val)
    sebi = rates["sebi_per_crore"] / 1e7 * (buy_val + sell_val)
    stamp = s["stamp_buy"] * buy_val
    gst = rates["gst"] * (brokerage + txn + sebi)
    return {"brokerage": brokerage, "stt": stt, "exchange_txn": txn, "sebi": sebi,
            "stamp": stamp, "gst": gst, "total": brokerage + stt + txn + sebi + stamp + gst}

def cmd_costs(a):
    rates = load_json(os.path.join(REF, "rates.json"))
    seg = a.segment
    if a.side == "long": bv, sv = a.entry * a.qty, a.exit * a.qty
    else: bv, sv = a.exit * a.qty, a.entry * a.qty
    ch = charges(seg, bv, sv, rates, a.brokerage_flat, a.brokerage_pct)
    gross = (a.exit - a.entry) * a.qty * (1 if a.side == "long" else -1)
    print("%s %s, qty %d, entry %.2f exit %.2f (turnover buy %.0f, sell %.0f)" %
          (seg, a.side, a.qty, a.entry, a.exit, bv, sv))
    for k in ("brokerage", "stt", "exchange_txn", "sebi", "stamp", "gst"):
        print("  %-13s %10.2f" % (k, ch[k]))
    print("  %-13s %10.2f" % ("TOTAL costs", ch["total"]))
    print("Gross P&L %.2f -> net P&L %.2f. Costs eat %.2f per unit: the price must move that far just to break even." %
          (gross, gross - ch["total"], ch["total"] / a.qty))
    if seg == "options":
        print("Held to expiry and exercised in the money, STT is 0.15 % of the settlement value, not of the premium.")
    print("STT rows verified for rates from 1 Apr 2026; other rows are typical values. Check your broker's calculator.")


# ---------- sizing ----------
def cmd_size(a):
    cfg = cfg_load()
    max_loss = a.max_loss or cfg["max_loss_per_trade"]
    per_unit = abs(a.entry - a.stop)
    if per_unit <= 0: die("Stop equals entry. Refusing.")
    lot = a.lot_size
    per_lot = per_unit * lot
    by_loss = int(max_loss // per_lot)
    limits = {"max loss per trade (Rs %.0f)" % max_loss: by_loss}
    limits["max lots (config %d)" % cfg["max_lots"]] = cfg["max_lots"]
    if a.margin_per_lot:
        cash = (a.capital or cfg["capital"]) * (1 - cfg["cash_buffer_pct"] / 100)
        limits["margin after %d%% buffer (Rs %.0f)" % (cfg["cash_buffer_pct"], cash)] = int(cash // a.margin_per_lot)
    lots = min(limits.values())
    why = [k for k, v in limits.items() if v == lots][0]
    print("Risk per unit %.2f; one lot of %d risks Rs %.2f at the stop." % (per_unit, lot, per_lot))
    for k, v in limits.items(): print("  limit: %-40s %d lot(s)" % (k, v))
    if lots < 1:
        die("REFUSED: %s allows 0 lots. One lot risks Rs %.2f, over your limit. Tighten the stop, "
            "use a smaller instrument or a defined-risk spread; do not oversize." % (why, per_lot))
    print("Size: %d lot(s) = %d units, risk at stop Rs %.2f. Decided by: %s." % (lots, lots * lot, lots * per_lot, why))
    if not a.margin_per_lot:
        print("Margin not checked. Get it from the broker's margin calculator and pass --margin-per-lot.")


# ---------- options ----------
def cmd_options(a):
    legs = json.loads(a.legs) if not a.legs.endswith(".json") else load_json(a.legs)
    for l in legs:
        l["sign"] = 1 if l["side"].lower() == "buy" else -1
        l["type"] = l["type"].upper()
    def pay(S):
        t = 0
        for l in legs:
            iv = max(S - l["strike"], 0) if l["type"] == "CE" else max(l["strike"] - S, 0)
            t += l["sign"] * (iv - l["premium"]) * l["qty"]
        return t
    ks = sorted({l["strike"] for l in legs})
    pts = [0] + ks
    top = ks[-1]
    slope = (pay(top + 1) - pay(top)) / 1
    vals = [pay(p) for p in pts]
    maxp = "unlimited" if slope > 1e-9 else "%.2f" % max(vals)
    maxl = "unlimited" if slope < -1e-9 else "%.2f" % min(vals)
    # unlimited downside on puts can't happen below 0; calls above top handled by slope
    bes = []
    for i in range(len(pts) - 1):
        y0, y1 = vals[i], vals[i + 1]
        if y0 == 0: bes.append(pts[i])
        elif y0 * y1 < 0: bes.append(pts[i] - y0 * (pts[i + 1] - pts[i]) / (y1 - y0))
    if abs(slope) > 1e-9:
        r = top - vals[-1] / slope
        if r > top: bes.append(r)
    net = sum(l["sign"] * -1 * l["premium"] * l["qty"] for l in legs) * -1
    print("Legs:")
    for l in legs: print("  %-4s %s %s @ %.2f x %d" % (l["side"].upper(), l["strike"], l["type"], l["premium"], l["qty"]))
    print("Net premium: Rs %.2f %s" % (abs(net), "DEBIT (you pay)" if net > 0 else "CREDIT (you receive)"))
    print("Max profit at expiry: %s   Max loss at expiry: %s" % (maxp, maxl))
    print("Breakevens at expiry: %s" % (", ".join("%.2f" % b for b in sorted(set(round(x, 2) for x in bes))) or "none"))
    if maxl == "unlimited":
        print("WARNING: undefined risk (naked short). `risk` blocks this unless allow_naked_option_selling is true.")
    else:
        print("Defined risk: yes. Put the max loss in the order as `max_loss` and set defined_risk true.")
    rates = load_json(os.path.join(REF, "rates.json"))
    bv = sum(l["premium"] * l["qty"] for l in legs if l["sign"] > 0)
    sv = sum(l["premium"] * l["qty"] for l in legs if l["sign"] < 0)
    ch = charges("options", bv + sv, bv + sv, rates)  # exit at entry premium, both directions
    print("Round-trip cost estimate if you exit at the entry premiums: Rs %.2f (use `costs` per leg for exact)." % ch["total"])
    print("Margin for short legs: use the broker's margin calculator; spreads need less than naked.")

def norm_cdf(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))

def cmd_bs(a):
    S, K, T, s, r = a.spot, a.strike, a.days / 365.0, a.iv / 100.0, a.rate / 100.0
    if T <= 0 or s <= 0: die("days and iv must be positive.")
    d1 = (math.log(S / K) + (r + s * s / 2) * T) / (s * math.sqrt(T)); d2 = d1 - s * math.sqrt(T)
    pdf = math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
    if a.type.upper() == "CE":
        price = S * norm_cdf(d1) - K * math.exp(-r * T) * norm_cdf(d2); delta = norm_cdf(d1)
        theta = -S * pdf * s / (2 * math.sqrt(T)) - r * K * math.exp(-r * T) * norm_cdf(d2)
    else:
        price = K * math.exp(-r * T) * norm_cdf(-d2) - S * norm_cdf(-d1); delta = norm_cdf(d1) - 1
        theta = -S * pdf * s / (2 * math.sqrt(T)) + r * K * math.exp(-r * T) * norm_cdf(-d2)
    print("%s %.0f, spot %.2f, %d days, IV %.1f%%, rate %.1f%%" % (a.type.upper(), K, S, a.days, a.iv, a.rate))
    print("  price %.2f  delta %.3f  gamma %.5f  theta/day %.2f  vega per 1%% IV %.2f" %
          (price, delta, pdf / (S * s * math.sqrt(T)), theta / 365, S * pdf * math.sqrt(T) / 100))
    print("Model value (no dividends, spot not forward). Real quotes differ; compare with the broker's option chain.")


# ---------- risk gate + ticket ----------
def order_hash(o):
    core = {k: o.get(k) for k in ("symbol", "side", "qty", "entry", "stop", "target", "segment")}
    return hashlib.sha1(json.dumps(core, sort_keys=True).encode()).hexdigest()[:12]

def cmd_risk(a):
    cfg = cfg_load(); now = now_ist(a.now)
    o = load_json(a.order or os.path.join(WORK, "order.json"))
    if not o: die("No order. Write %s/order.json (see references/broker-dhan-angel.md) or pass --order." % WORK)
    jp = os.path.join(WORK, "journal.json")
    jr = load_json(jp, {"trades": []})
    today = now.date().isoformat()
    todays = [t for t in jr["trades"] if t["date"] == today and t["verdict"] == "PASS"]
    why = []
    qty, e, s, t = o["qty"], o["entry"], o.get("stop"), o.get("target")
    long_ = o["side"].lower() == "buy"
    h = order_hash(o)
    closing = bool(o.get("closing"))
    st, sw = session_status(now)
    if closing:
        print("Closing order: day limits do not block getting out.")
        jr["trades"].append({"date": today, "hash": h, "verdict": "PASS", "max_loss": 0, "closing": True})
        save_json(jp, jr); print("PASS (exit)"); return
    maxloss = o.get("max_loss")
    if maxloss is None:
        if s is None: why.append("no stop and no defined max_loss")
        elif long_ and s >= e: why.append("stop %.2f is not below the entry %.2f" % (s, e))
        elif not long_ and s <= e: why.append("stop %.2f is not above the entry %.2f" % (s, e))
        else: maxloss = abs(e - s) * qty
    if maxloss is not None and maxloss > cfg["max_loss_per_trade"]:
        why.append("loss at stop Rs %.0f > max per trade Rs %.0f" % (maxloss, cfg["max_loss_per_trade"]))
    if t is not None and s is not None and abs(e - s) > 0:
        rr = abs(t - e) / abs(e - s)
        if rr < cfg["min_rr"]: why.append("reward:risk %.2f < minimum %.2f" % (rr, cfg["min_rr"]))
    committed = sum(x["max_loss"] for x in todays)
    if maxloss is not None and committed + maxloss > cfg["daily_loss_limit"]:
        why.append("today's risk Rs %.0f + this Rs %.0f > daily limit Rs %.0f" % (committed, maxloss, cfg["daily_loss_limit"]))
    if len([x for x in todays if not x.get("closing")]) >= cfg["max_trades_per_day"]:
        why.append("already %d trades today (limit %d)" % (len(todays), cfg["max_trades_per_day"]))
    if any(x.get("hash") == h for x in todays): why.append("duplicate of an order already passed today")
    if st != "open": why.append("market is %s (%s)" % (st, sw))
    elif not (hhmm(cfg["entry_window"][0]) <= now.time() <= hhmm(cfg["entry_window"][1])):
        why.append("outside entry window %s-%s IST" % tuple(cfg["entry_window"]))
    seg = o.get("segment", "equity")
    if seg == "option" and not long_ and not o.get("defined_risk") and not cfg["allow_naked_option_selling"]:
        why.append("naked option selling (undefined risk); use a defined-risk spread")
    if not long_ and seg == "equity" and not cfg["allow_shorts"]: why.append("short selling is off in config")
    lots = qty / o.get("lot_size", 1)
    if lots > cfg["max_lots"]: why.append("%.0f lots > max %d" % (lots, cfg["max_lots"]))
    if o.get("margin") and o["margin"] > cfg["capital"] * (1 - cfg["cash_buffer_pct"] / 100):
        why.append("margin Rs %.0f exceeds capital after buffer" % o["margin"])
    if not o.get("margin"): print("Note: margin not checked; use the broker's margin calculator and add `margin` to the order.")
    if cfg["paper"]: print("Config: paper trading.")
    if why:
        print("BLOCK:"); [print("  - " + w) for w in why]
        jr["trades"].append({"date": today, "hash": h, "verdict": "BLOCK", "max_loss": 0})
    else:
        print("PASS: loss at stop Rs %.0f, today's committed risk becomes Rs %.0f of Rs %.0f." %
              (maxloss, committed + maxloss, cfg["daily_loss_limit"]))
        jr["trades"].append({"date": today, "hash": h, "verdict": "PASS", "max_loss": maxloss, "order": o})
    save_json(jp, jr)
    print("Flat by %s IST: brokers auto square-off intraday positions around 3:15-3:25 PM and charge for it." % cfg["flat_by"])
    sys.exit(1 if why else 0)

def cmd_ticket(a):
    o = load_json(a.order or os.path.join(WORK, "order.json"))
    if not o: die("No order file.")
    jr = load_json(os.path.join(WORK, "journal.json"), {"trades": []})
    now = now_ist(a.now); h = order_hash(o)
    if not any(t["hash"] == h and t["verdict"] == "PASS" and t["date"] == now.date().isoformat() for t in jr["trades"]):
        die("REFUSED: no `risk` PASS for this exact order today. Run `risk` first. Nothing printed.")
    buy = o["side"].lower() == "buy"; fo = o.get("segment", "equity") != "equity"
    sid = a.security_id or "<securityId from Dhan scrip master>"
    if a.broker == "dhan":
        base = {"dhanClientId": "<DHAN_CLIENT_ID from env, never paste in chat>", "correlationId": h,
                "transactionType": "BUY" if buy else "SELL", "exchangeSegment": "NSE_FNO" if fo else "NSE_EQ",
                "productType": "INTRADAY", "orderType": "LIMIT", "validity": "DAY",
                "securityId": sid, "quantity": o["qty"], "price": o["entry"], "triggerPrice": 0}
        out = {"entry_order": base}
        if o.get("stop") and o.get("target"):
            out["or_super_order_variant"] = dict(base, targetPrice=o["target"], stopLossPrice=o["stop"], trailingJump=0)
    else:
        tok = a.token or "<symboltoken from Angel scrip master>"; ts = a.tradingsymbol or "<tradingsymbol e.g. SBIN-EQ>"
        ex = "NFO" if fo else "NSE"
        common = {"exchange": ex, "tradingsymbol": ts, "symboltoken": tok, "producttype": "INTRADAY", "duration": "DAY"}
        out = {"entry_order": dict(common, variety="NORMAL", transactiontype="BUY" if buy else "SELL",
                                   ordertype="LIMIT", price=str(o["entry"]), squareoff="0", stoploss="0", quantity=str(o["qty"]))}
        if o.get("stop"):
            out["protective_stop_after_fill"] = dict(common, variety="STOPLOSS", transactiontype="SELL" if buy else "BUY",
                                                     ordertype="STOPLOSS_LIMIT", triggerprice=str(o["stop"]),
                                                     price=str(o["stop"]), quantity=str(o["qty"]))
        if o.get("target"):
            out["target_after_fill"] = dict(common, variety="NORMAL", transactiontype="SELL" if buy else "BUY",
                                            ordertype="LIMIT", price=str(o["target"]), quantity=str(o["qty"]))
    print("TICKET for %s (%s). Field names follow the broker docs as last checked; verify against the current API docs." % (a.broker, h))
    print(json.dumps(out, indent=2))
    print("Nothing was sent. Reply with an explicit yes for this one order; the broker tool must still ask you to Allow.")


def cmd_hours(a):
    now = now_ist(a.now); st, why = session_status(now)
    print("%s IST: market %s (%s)" % (now.strftime("%a %Y-%m-%d %H:%M"), st, why))
    if st == "open":
        left = datetime.combine(now.date(), dtime(15, 30), IST) - now
        print("%d minutes to the close; intraday squares off ~3:15-3:25 PM." % (left.total_seconds() // 60))
    print("Exchange holidays come from holidays.json (not built in): keep it updated from the NSE holiday list.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    def add(name, fn, **kw):
        sp = sub.add_parser(name); sp.set_defaults(fn=fn); sp.add_argument("--now"); return sp
    add("hours", cmd_hours)
    sp = add("scan", cmd_scan); sp.add_argument("--symbols"); sp.add_argument("--watchlist"); sp.add_argument("--offline")
    sp = add("orb", cmd_orb); sp.add_argument("symbol"); sp.add_argument("--or-minutes", type=int, default=15)
    sp.add_argument("--side", default="both", choices=["both", "long", "short"])
    sp.add_argument("--stop-rule", default="mid", choices=["mid", "range"]); sp.add_argument("--stop-price", type=float)
    sp.add_argument("--r", type=float, default=2.0); sp.add_argument("--vol-mult", type=float, default=0)
    sp.add_argument("--last-entry", default="14:45"); sp.add_argument("--write", action="store_true"); sp.add_argument("--offline")
    sp = add("replay", cmd_replay); sp.add_argument("--plan"); sp.add_argument("--replays", type=int, default=10000)
    sp.add_argument("--seed", type=int, default=19); sp.add_argument("--window", type=int, default=2)
    sp.add_argument("--until", default="15:15"); sp.add_argument("--last-entry", default="14:45")
    sp.add_argument("--write", action="store_true"); sp.add_argument("--offline")
    sp = add("costs", cmd_costs); sp.add_argument("--segment", required=True, choices=["equity_intraday", "equity_delivery", "futures", "options"])
    sp.add_argument("--side", default="long", choices=["long", "short"])
    sp.add_argument("--entry", type=float, required=True); sp.add_argument("--exit", type=float, required=True)
    sp.add_argument("--qty", type=int, required=True)
    sp.add_argument("--brokerage-flat", type=float); sp.add_argument("--brokerage-pct", type=float)
    sp = add("size", cmd_size); sp.add_argument("--entry", type=float, required=True); sp.add_argument("--stop", type=float, required=True)
    sp.add_argument("--lot-size", type=int, default=1); sp.add_argument("--max-loss", type=float)
    sp.add_argument("--margin-per-lot", type=float); sp.add_argument("--capital", type=float)
    sp = add("options", cmd_options); sp.add_argument("--legs", required=True, help="JSON list or path to .json")
    sp = add("bs", cmd_bs); sp.add_argument("--type", required=True, choices=["CE", "PE", "ce", "pe"])
    sp.add_argument("--spot", type=float, required=True); sp.add_argument("--strike", type=float, required=True)
    sp.add_argument("--days", type=float, required=True); sp.add_argument("--iv", type=float, required=True)
    sp.add_argument("--rate", type=float, default=6.5)
    sp = add("risk", cmd_risk); sp.add_argument("--order")
    sp = add("ticket", cmd_ticket); sp.add_argument("--order"); sp.add_argument("--broker", required=True, choices=["dhan", "angel"])
    sp.add_argument("--security-id"); sp.add_argument("--token"); sp.add_argument("--tradingsymbol")
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
