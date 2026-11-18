import math

# Inverse-volatility risk parity with a trend filter (tactical asset allocation)
# Sources: Asness, Frazzini, Pedersen (2012) "Leverage Aversion and Risk Parity", FAJ;
# Faber (2007) "A Quantitative Approach to Tactical Asset Allocation" (10-month SMA filter);
# Maillard, Roncalli, Teiletche (2010) for the equal-risk-contribution framework.
# Reported (not verified here): risk parity Sharpe ~0.6 vs ~0.4 for 60/40 over long US samples;
# the trend filter mainly cuts drawdowns (2008-type events).
# Theory: when assets have similar Sharpe and low correlation, equal risk contribution is close to
# the mean-variance optimum without needing return forecasts; weights ~ 1/sigma_i (exact ERC when
# correlations are equal). Use on a multi-asset basket (equity index, bonds, gold, ...), daily bars.
class RiskParityTrend(Strategy):
    params = {
        "vol_window": 63,
        "trend_window": 200,     # 0 disables the filter
        "rebalance_every": 21,
        "target_vol": 0.0,       # >0: scale the whole book to this annualised vol (cap by max_lev)
        "max_lev": 1.0,
        "ann": 252,
    }

    def init(self, ctx):
        p = self.params
        self.vol, self.up = {}, {}
        for s in ctx.symbols:
            c = ctx.data(s)["close"]
            self.vol[s] = np.log(c).diff().rolling(p["vol_window"]).std().to_numpy() * math.sqrt(p["ann"])
            self.up[s] = ((c > c.rolling(p["trend_window"]).mean()).to_numpy() if p["trend_window"]
                          else np.ones(len(c), dtype=bool))
        self.last = -10**9

    def on_bar(self, ctx):
        p = self.params
        if ctx.bar_index - self.last < p["rebalance_every"]:
            return
        inv = {}
        for s in ctx.symbols:
            if ctx.bar(s) is None:
                continue
            j = ctx.i(s)
            v = self.vol[s][j]
            if v == v and v > 0 and self.up[s][j]:
                inv[s] = 1.0 / v
        self.last = ctx.bar_index
        tot = sum(inv.values())
        w = {s: inv[s] / tot if tot > 0 and s in inv else 0.0 for s in ctx.symbols}
        scale = 1.0
        if p["target_vol"] > 0 and tot > 0:
            # book vol assuming correlation 1 (upper bound): never over-levers in a correlated crash
            bv = sum(w[s] * self.vol[s][ctx.i(s)] for s in inv)
            scale = min(p["max_lev"], p["target_vol"] / bv) if bv > 0 else 1.0
        else:
            scale = min(1.0, p["max_lev"])
        targets = {s: w[s] * scale * 100.0 * 0.98 for s in ctx.symbols if ctx.bar(s) is not None}
        for s in list(targets):
            if ctx.pending(s):          # a stale order is outstanding: cancel it so exits are not skipped
                ctx.cancel_all(s)
        def cur(s):
            q = ctx.position(s)
            return q.qty * ctx.close_of(s) / ctx.equity * 100.0 if q else 0.0

        for s, t in sorted(targets.items(), key=lambda kv: kv[1] - cur(kv[0])):   # reductions first
            if t == 0.0:
                if ctx.position(s):
                    ctx.close(s, tag="Risk parity: out (downtrend)")
            else:
                ctx.target_pct(s, t, tag="Risk parity rebalance")
