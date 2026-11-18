# Cross-sectional momentum (12-1) blended with 52-week-high proximity
# Sources: Jegadeesh & Titman (1993) momentum; George & Hwang (2004) "The 52-Week High and
# Momentum Investing"; Asness, Moskowitz, Pedersen (2013) "Value and Momentum Everywhere".
# Reported (not verified here): ~1.5%/month for winners-minus-losers (1965-89); the 52wk-high
# measure adds ~0.45%/month over plain momentum.
# Theory: anchoring/under-reaction. Rank the universe monthly and hold the top quantile.
# Needs a universe of 10+ symbols on daily bars. Long-only by default (long/short if allowed).
class XSMomentum(Strategy):
    params = {
        "mom_lookback": 252,
        "skip": 21,            # skip the most recent month (short-term reversal)
        "w_mom": 0.5,          # weight of 12-1 momentum rank; remainder is 52wk-high rank
        "top_frac": 0.2,
        "rebalance_every": 21,
        "long_short": False,   # also short the bottom quantile
        "gross_pct": 100.0,    # total long exposure as % of equity
    }

    def init(self, ctx):
        p = self.params
        self.mom, self.nearhi = {}, {}
        for s in ctx.symbols:
            c = ctx.data(s)["close"]
            self.mom[s] = (c.shift(p["skip"]) / c.shift(p["mom_lookback"]) - 1.0).to_numpy()
            self.nearhi[s] = (c / c.rolling(252).max()).to_numpy()
        self.last = -10**9

    def on_bar(self, ctx):
        p = self.params
        if ctx.bar_index - self.last < p["rebalance_every"]:
            return
        rows = []
        for s in ctx.symbols:
            if ctx.bar(s) is None:
                continue
            j = ctx.i(s)
            m, h = self.mom[s][j], self.nearhi[s][j]
            if m == m and h == h:
                rows.append((s, m, h))
        k = max(1, int(len(rows) * p["top_frac"]))
        if len(rows) < 5:
            return
        self.last = ctx.bar_index
        rm = pd.Series({s: m for s, m, _ in rows}).rank(pct=True)
        rh = pd.Series({s: h for s, _, h in rows}).rank(pct=True)
        score = (p["w_mom"] * rm + (1 - p["w_mom"]) * rh).sort_values(ascending=False)
        longs = set(score.index[:k])
        shorts = set(score.index[-k:]) if p["long_short"] else set()
        side = p["gross_pct"] / (2.0 if p["long_short"] else 1.0)   # gross_pct is TOTAL gross exposure
        targets = {}
        for s in ctx.symbols:
            if ctx.bar(s) is None or ctx.pending(s):
                continue
            targets[s] = side / k if s in longs else (-side / k if s in shorts else 0.0)
        # sells/reductions first so the cash they free is available to the buys that follow
        def cur(s):
            q = ctx.position(s)
            return q.qty * ctx.close_of(s) / ctx.equity * 100.0 if q else 0.0

        for s, w in sorted(targets.items(), key=lambda kv: kv[1] - cur(kv[0])):
            if w == 0.0:
                if ctx.position(s):
                    ctx.close(s, tag="XS momentum drop")
            else:
                ctx.target_pct(s, w * 0.98, tag="XS momentum")  # 2% buffer for costs/slippage
