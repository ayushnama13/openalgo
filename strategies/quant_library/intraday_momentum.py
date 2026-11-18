import math

# Market intraday momentum: the first-30-minute return predicts the last-30-minute return
# Source: Gao, Han, Li, Zhou (2018) "Market Intraday Momentum", Journal of Financial Economics.
# Reported (not verified here): ~6.6% R^2 for the SPY last half-hour regression; a timing rule
# earned roughly 6-7% annualised alpha, Sharpe well above buy-and-hold (US ETFs, 1993-2013).
# Theory: infrequent portfolio rebalancing and late-day informed trading make the early move
# persist into the close. Trade the index or a liquid index ETF/future on intraday bars.
# Bar timestamps are interpreted as local exchange time (NSE: 09:15-15:30).
class IntradayMomentum(Strategy):
    params = {
        "open_min": 9 * 60 + 15,
        "close_min": 15 * 60 + 30,
        "first_minutes": 30,      # signal window after the open
        "last_minutes": 30,       # hold window before the close
        "exit_buffer": 10,        # flatten this many minutes before the close
        "min_move_pct": 0.1,      # ignore tiny opening moves
        "size_pct": 50.0,         # % of equity per trade
        "allow_short": True,
    }

    def init(self, ctx):
        self.day = None
        self.day_open = {}
        self.sig = {}

    @staticmethod
    def _mins(t):
        return int(t[11:13]) * 60 + int(t[14:16])

    def on_bar(self, ctx):
        p = self.params
        t = ctx.time
        d, m = t[:10], self._mins(t)
        if d != self.day:
            self.day, self.day_open, self.sig = d, {}, {}
        for s in ctx.symbols:
            b = ctx.bar(s)
            if b is None:
                continue
            if s not in self.day_open:
                self.day_open[s] = b.open
            if s not in self.sig and m >= p["open_min"] + p["first_minutes"]:
                r = (b.close / self.day_open[s] - 1.0) * 100.0   # bar closes at/after the 30-min mark
                self.sig[s] = 0 if abs(r) < p["min_move_pct"] else (1 if r > 0 else -1)
            pos = ctx.position(s)
            if pos:
                if m >= p["close_min"] - p["exit_buffer"] and not ctx.pending(s):
                    ctx.close(s, tag="Intraday momentum exit")
                continue
            if ctx.pending(s) or s not in self.sig or self.sig[s] == 0:
                continue
            if p["close_min"] - p["last_minutes"] <= m < p["close_min"] - p["exit_buffer"]:
                if self.sig[s] < 0 and not p["allow_short"]:
                    continue
                qty = math.floor(ctx.equity * p["size_pct"] / 100.0 / ctx.close_of(s))
                if qty >= 1:
                    (ctx.buy if self.sig[s] > 0 else ctx.sell)(s, qty=qty, tag="Intraday momentum")
                    self.sig[s] = 0   # one trade per day; only once an order was actually placed
