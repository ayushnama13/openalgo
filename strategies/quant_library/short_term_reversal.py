# Short-term reversal (weekly), market-neutral cross-sectional
# Sources: Jegadeesh (1990) "Evidence of Predictable Behavior of Security Returns"; Lehmann (1990);
# Nagel (2012) "Evaporating Liquidity" (reversal profits are compensation for liquidity provision).
# Reported (not verified here): ~2%/month before costs in 1934-87 US data (Jegadeesh); the premium
# is concentrated in small/illiquid names and shrinks sharply after costs - test with costs on.
# Theory: temporary price pressure from liquidity demand mean-reverts. Buy last week's losers,
# short last week's winners, equal weight, rebalance weekly. Needs a universe of 10+ symbols.
class ShortTermReversal(Strategy):
    params = {
        "lookback": 5,          # bars of past return used for ranking
        "skip": 1,              # bars skipped before the ranking window
        "min_universe": 10,     # ranking a handful of names is noise, not a factor
        "hold": 5,              # rebalance frequency in bars
        "frac": 0.2,            # long bottom 20%, short top 20%
        "gross_pct": 100.0,     # gross exposure per side, % of equity
        "long_only": False,
    }

    def init(self, ctx):
        p = self.params
        k = p["skip"]   # skip the latest bar(s) to avoid bid-ask bounce / lead-lag contamination
        self.ret = {s: (ctx.data(s)["close"].shift(k) / ctx.data(s)["close"].shift(p["lookback"] + k) - 1.0).to_numpy()
                    for s in ctx.symbols}
        self.last = -10**9

    def on_bar(self, ctx):
        p = self.params
        if ctx.bar_index - self.last < p["hold"]:
            return
        r = {s: self.ret[s][ctx.i(s)] for s in ctx.symbols if ctx.bar(s) is not None}
        r = {s: v for s, v in r.items() if v == v}
        if len(r) < p["min_universe"]:
            return
        self.last = ctx.bar_index
        order = sorted(r, key=r.get)
        k = max(1, int(len(order) * p["frac"]))
        longs, shorts = set(order[:k]), (set() if p["long_only"] else set(order[-k:]))
        targets = {}
        for s in ctx.symbols:
            if ctx.bar(s) is None or ctx.pending(s):
                continue
            targets[s] = (p["gross_pct"] * 0.98 / k if s in longs
                          else -p["gross_pct"] * 0.98 / k if s in shorts else 0.0)
        def cur(s):
            q = ctx.position(s)
            return q.qty * ctx.close_of(s) / ctx.equity * 100.0 if q else 0.0

        for s, w in sorted(targets.items(), key=lambda kv: kv[1] - cur(kv[0])):   # reductions first
            if w == 0.0:
                if ctx.position(s):
                    ctx.close(s, tag="Reversal exit")
            else:
                ctx.target_pct(s, w, tag="Reversal rebalance")
