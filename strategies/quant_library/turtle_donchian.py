import math

# Turtle / Donchian channel breakout with ATR ("N") position sizing and 2N stop
# Source: Richard Dennis / William Eckhardt Turtle rules (Faith, "Way of the Turtle");
# Donchian-channel trend following studied in Hurst, Ooi, Pedersen (AQR 2017).
# Reported (not verified here): the original 1983-88 Turtle cohort compounded very high annual
# returns; modern studies show positive but far lower Sharpe (~0.5-0.8) on diversified futures.
# Theory: breakouts of rolling extremes are a trend proxy; risk is fixed per trade via ATR.
class Turtle(Strategy):
    params = {
        "entry": 55,        # long-term system; use 20 for the short-term system
        "exit": 20,         # exit on a 20-bar opposite extreme (10 for the 20-bar system)
        "atr_window": 20,
        "risk_pct": 0.5,    # % of equity risked per unit (1N = ATR)
        "stop_atr": 2.0,    # protective stop distance in ATRs
        "max_pos_pct": 20.0,  # cap on a single position's notional, % of equity
        "allow_short": True,
    }

    def init(self, ctx):
        p = self.params
        self.hi, self.lo, self.xhi, self.xlo, self.atr = {}, {}, {}, {}, {}
        for s in ctx.symbols:
            d = ctx.data(s)
            self.hi[s] = d["high"].rolling(p["entry"]).max().shift(1).to_numpy()
            self.lo[s] = d["low"].rolling(p["entry"]).min().shift(1).to_numpy()
            self.xhi[s] = d["high"].rolling(p["exit"]).max().shift(1).to_numpy()
            self.xlo[s] = d["low"].rolling(p["exit"]).min().shift(1).to_numpy()
            tr = pd.concat([d["high"] - d["low"], (d["high"] - d["close"].shift()).abs(),
                            (d["low"] - d["close"].shift()).abs()], axis=1).max(axis=1)
            # Wilder smoothing (alpha = 1/N) as in the Turtle rules; min_periods gives a clean warm-up
            self.atr[s] = tr.ewm(alpha=1.0 / p["atr_window"], adjust=False,
                                 min_periods=p["atr_window"]).mean().to_numpy()

    def on_bar(self, ctx):
        p = self.params
        for s in ctx.symbols:
            if ctx.bar(s) is None or ctx.pending(s):
                continue
            j = ctx.i(s)
            c, a = ctx.close_of(s), self.atr[s][j]
            if not (a == a and a > 0 and self.hi[s][j] == self.hi[s][j]):
                continue
            pos = ctx.position(s)
            if pos:
                if pos.qty > 0 and c < self.xlo[s][j]:
                    ctx.close(s, tag="Turtle exit long")
                elif pos.qty < 0 and c > self.xhi[s][j]:
                    ctx.close(s, tag="Turtle exit short")
                continue
            qty = math.floor(min(ctx.equity * p["risk_pct"] / 100.0 / a,
                                 ctx.equity * p["max_pos_pct"] / 100.0 / c))
            if qty < 1:
                continue
            if c > self.hi[s][j]:
                ctx.buy(s, qty=qty, sl_price=c - p["stop_atr"] * a, tag="Donchian breakout up")
            elif p["allow_short"] and c < self.lo[s][j]:
                ctx.sell(s, qty=qty, sl_price=c + p["stop_atr"] * a, tag="Donchian breakout down")
