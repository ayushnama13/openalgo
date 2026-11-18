import math

# Opening Range Breakout (ORB) with range-based stop, 2R target and end-of-day flatten
# Sources: Toby Crabel (1990) "Day Trading with Short Term Price Patterns and Opening Range
# Breakout"; Zarattini, Barbon, Aziz (2024) "A Profitable Day Trading Strategy For The U.S. Equity
# Market" (SSRN; 5-minute ORB on liquid stocks).
# Reported (not verified here): Zarattini et al. report a large positive net return/Sharpe on
# stocks-in-play 2016-2023 in their sample; results are strongly sample- and universe-dependent
# and fall on index instruments - validate on your own data with realistic costs.
# Theory: the first minutes absorb overnight information; a break of that range with volume
# signals directional order flow. Risk is the opposite side of the range (defined risk).
class ORB(Strategy):
    params = {
        "open_min": 9 * 60 + 15,
        "range_minutes": 15,
        "flatten_min": 15 * 60 + 15,
        "last_entry_min": 14 * 60 + 30,
        "reward_r": 2.0,         # target as a multiple of the range risk
        "risk_pct": 0.5,         # % of equity risked per trade
        "max_pos_pct": 50.0,
        "allow_short": True,
    }

    def init(self, ctx):
        self.day = None
        self.rng = {}
        self.done = {}

    @staticmethod
    def _mins(t):
        return int(t[11:13]) * 60 + int(t[14:16])

    def on_bar(self, ctx):
        p = self.params
        t = ctx.time
        d, m = t[:10], self._mins(t)
        if d != self.day:
            self.day, self.rng, self.done = d, {}, {}
        end = p["open_min"] + p["range_minutes"]
        for s in ctx.symbols:
            b = ctx.bar(s)
            if b is None:
                continue
            if m < end:                                   # still building the opening range
                hi, lo = self.rng.get(s, (b.high, b.low))
                self.rng[s] = (max(hi, b.high), min(lo, b.low))
                continue
            pos = ctx.position(s)
            if pos:
                if m >= p["flatten_min"] and not ctx.pending(s):
                    ctx.close(s, tag="ORB EOD flatten")
                continue
            if ctx.pending(s) or self.done.get(s) or s not in self.rng or m > p["last_entry_min"]:
                continue
            hi, lo = self.rng[s]
            c = b.close
            if c > hi:
                risk = c - lo           # actual distance from the entry reference to the stop
            elif c < lo:
                risk = hi - c
            else:
                continue
            if risk <= 0:
                continue
            qty = math.floor(min(ctx.equity * p["risk_pct"] / 100.0 / risk,
                                 ctx.equity * p["max_pos_pct"] / 100.0 / c))
            if qty < 1:
                continue
            if c > hi:
                ctx.buy(s, qty=qty, sl_price=lo, tp_price=c + p["reward_r"] * risk, tag="ORB long")
                self.done[s] = True
            elif c < lo and p["allow_short"]:
                ctx.sell(s, qty=qty, sl_price=hi, tp_price=c - p["reward_r"] * risk, tag="ORB short")
                self.done[s] = True
