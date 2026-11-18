import math

# Volatility-managed portfolio (variance-scaled exposure)
# Source: Moreira & Muir (2017) "Volatility-Managed Portfolios", Journal of Finance;
# also Barroso & Santa-Clara (2015) for momentum, Harvey et al. (2018) "The Impact of Volatility
# Targeting".
# Reported (not verified here): lifts the market's Sharpe from ~0.39 to ~0.60 in long US samples;
# the effect is weaker out of sample and net of costs - this is a risk overlay, not a free lunch.
# Theory: volatility is persistent (GARCH/EWMA) but expected return does not rise one-for-one with
# variance, so scaling exposure by 1/variance improves risk-adjusted return.
# Holds each symbol long with weight = min(cap, target_var / forecast_var) / n_symbols.
class VolManaged(Strategy):
    params = {
        "target_vol": 0.12,   # annualised
        "ewma_lambda": 0.94,  # RiskMetrics decay
        "ann": 252,
        "cap": 1.5,           # max leverage multiple (1.0 = unlevered)
        "rebalance_every": 5,
        "band_pct": 3.0,
    }

    def init(self, ctx):
        p = self.params
        self.var = {}
        for s in ctx.symbols:
            r = np.log(ctx.data(s)["close"]).diff()
            self.var[s] = (r ** 2).ewm(alpha=1 - p["ewma_lambda"], adjust=False).mean().shift(0).to_numpy()
        self.last = -10**9

    def on_bar(self, ctx):
        p = self.params
        if ctx.bar_index - self.last < p["rebalance_every"]:
            return
        self.last = ctx.bar_index
        n = len(ctx.symbols)
        for s in ctx.symbols:
            if ctx.bar(s) is None or ctx.pending(s):
                continue
            v = self.var[s][ctx.i(s)] * p["ann"]
            if not (v == v and v > 0):
                continue
            lev = min(p["cap"], (p["target_vol"] ** 2) / v)
            w = lev / n * 100.0 * 0.98
            pos = ctx.position(s)
            cur = pos.qty * ctx.close_of(s) / ctx.equity * 100.0 if pos else 0.0
            if abs(w - cur) > p["band_pct"] / n:
                ctx.target_pct(s, w, tag="Vol-managed rebalance")
