import math

# Time-Series Momentum with volatility targeting
# Source: Moskowitz, Ooi, Pedersen (2012) "Time Series Momentum", JFE; AQR.
# Reported (not verified here): Sharpe ~1.0-1.15 across 58 liquid futures, 1985-2009.
# Theory: serial correlation in returns from under-reaction/herding; each asset is sized by
# inverse realised volatility so every position contributes equal risk (vol targeting).
# Use on daily bars with 2+ symbols (futures, indices, ETFs). Long/short.
class TSMOM(Strategy):
    params = {
        "lookback": 252,     # signal horizon in bars (12 months of daily bars)
        "vol_window": 60,    # realised-vol window
        "target_vol": 0.10,  # annualised portfolio vol target
        "ann": 252,          # bars per year
        "max_leverage": 1.0, # cap on gross exposure per symbol, as fraction of equity
        "band_pct": 2.0,     # only trade when |target - current| exceeds this (% of equity)
    }

    def init(self, ctx):
        p = self.params
        self.sig, self.vol = {}, {}
        for s in ctx.symbols:
            c = ctx.data(s)["close"]
            self.sig[s] = np.sign(c / c.shift(p["lookback"]) - 1.0).to_numpy()
            self.vol[s] = (np.log(c).diff().rolling(p["vol_window"]).std() * math.sqrt(p["ann"])).to_numpy()

    def on_bar(self, ctx):
        p = self.params
        n = len(ctx.symbols)
        for s in ctx.symbols:
            if ctx.bar(s) is None or ctx.pending(s):
                continue
            j = ctx.i(s)
            sg, v = self.sig[s][j], self.vol[s][j]
            if not (sg == sg and v == v and v > 0):
                continue
            w = sg * min(p["max_leverage"], p["target_vol"] / v / n) * 100.0
            pos = ctx.position(s)
            cur = pos.qty * ctx.close_of(s) / ctx.equity * 100.0 if pos else 0.0
            if abs(w - cur) > p["band_pct"]:
                ctx.target_pct(s, w, tag="TSMOM rebalance")
