import math

# Multi-horizon trend ensemble (EWMAC) with continuous forecast sizing
# Source: Baz, Granger, Harvey, Le Roux, Rattray (2015, Man AHL/Oxford-Man) "Dissecting
# Investment Strategies in the Cross Section and Time Series"; Carver "Systematic Trading".
# Reported (not verified here): Sharpe ~1.0-1.2 gross on diversified futures 1992-2015.
# Theory: exponentially-weighted MA crossover = a causal bandpass filter on log-price; averaging
# several speeds diversifies lookback risk. Forecast is scaled by price volatility.
class TrendEWMAC(Strategy):
    params = {
        "pairs": [[8, 32], [16, 64], [32, 128], [64, 256]],  # (fast, slow) EMA spans in bars
        "vol_window": 35,
        "target_vol": 0.12,
        "ann": 252,
        "forecast_cap": 20.0,   # clip combined forecast to +/-cap (avg abs forecast ~10)
        "max_leverage": 1.0,
        "band_pct": 2.0,
    }

    def init(self, ctx):
        p = self.params
        self.fc, self.vol = {}, {}
        for s in ctx.symbols:
            c = ctx.data(s)["close"]
            r = c.diff()
            sd = r.rolling(p["vol_window"]).std()
            f = 0.0
            for fast, slow in p["pairs"]:
                raw = (c.ewm(span=fast, adjust=False).mean() - c.ewm(span=slow, adjust=False).mean()) / sd
                # per-speed forecast scalar (causal expanding mean of |raw|) so every speed
                # contributes equal risk instead of the slowest dominating the sum
                f = f + raw * (10.0 / raw.abs().expanding(100).mean())
            f = f / len(p["pairs"])
            self.fc[s] = f.clip(-p["forecast_cap"], p["forecast_cap"]).to_numpy()
            self.vol[s] = (np.log(c).diff().rolling(p["vol_window"]).std() * math.sqrt(p["ann"])).to_numpy()

    def on_bar(self, ctx):
        p = self.params
        n = len(ctx.symbols)
        for s in ctx.symbols:
            if ctx.bar(s) is None or ctx.pending(s):
                continue
            j = ctx.i(s)
            f, v = self.fc[s][j], self.vol[s][j]
            if not (f == f and v == v and v > 0):
                continue
            w = (f / 10.0) * min(p["max_leverage"], p["target_vol"] / v / n) * 100.0
            pos = ctx.position(s)
            cur = pos.qty * ctx.close_of(s) / ctx.equity * 100.0 if pos else 0.0
            if abs(w - cur) > p["band_pct"]:
                ctx.target_pct(s, w, tag="EWMAC forecast")
