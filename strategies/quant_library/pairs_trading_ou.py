import math

# Pairs trading / statistical arbitrage on an Ornstein-Uhlenbeck spread
# Sources: Gatev, Goetzmann, Rouwenhorst (2006) "Pairs Trading: Performance of a Relative-Value
# Arbitrage Rule"; Avellaneda & Lee (2010) "Statistical Arbitrage in the US Equities Market".
# Reported (not verified here): ~11%/yr excess for top pairs 1962-2002 (GGR); Sharpe ~1.4 for
# PCA stat-arb 2003-07 (A&L). Profits decayed after 2002, so use liquid, related pairs.
# Theory: if log-prices are cointegrated, the hedged spread is a mean-reverting OU process
#   dS = kappa (m - S) dt + sigma dW. The AR(1) coefficient phi gives kappa = -ln(phi) and
#   half-life = ln2 / kappa; trade only when the half-life is tradable, entering at |z| > entry.
# Pass exactly the two legs as symbols (first = Y, second = X). Daily or intraday bars.
class PairsOU(Strategy):
    params = {
        "beta_window": 120,    # rolling OLS window for the hedge ratio (log Y on log X)
        "z_window": 60,        # window for the spread mean/std
        "entry_z": 2.0,
        "exit_z": 0.5,
        "stop_z": 4.0,
        "min_half_life": 2,    # in bars
        "max_half_life": 60,
        "leg_pct": 40.0,       # notional per leg, % of equity
    }

    def init(self, ctx):
        p = self.params
        y_sym, x_sym = ctx.symbols[0], ctx.symbols[1]
        ys = ctx.data(y_sym).set_index(pd.to_datetime(ctx.data(y_sym)["timestamp"]))["close"]
        xs = ctx.data(x_sym).set_index(pd.to_datetime(ctx.data(x_sym)["timestamp"]))["close"]
        j = pd.concat([np.log(ys), np.log(xs)], axis=1, keys=["y", "x"]).dropna()
        w = p["beta_window"]
        cov = j["y"].rolling(w).cov(j["x"])
        beta = cov / j["x"].rolling(w).var()
        alpha = j["y"].rolling(w).mean() - beta * j["x"].rolling(w).mean()
        spread = j["y"] - alpha - beta * j["x"]          # uses only data up to t
        mu = spread.rolling(p["z_window"]).mean()
        sd = spread.rolling(p["z_window"]).std()
        z = (spread - mu) / sd
        lag = spread.shift(1)
        phi = spread.rolling(p["z_window"]).cov(lag) / lag.rolling(p["z_window"]).var()
        with np.errstate(all="ignore"):
            hl = np.where((phi > 0) & (phi < 1), -math.log(2) / np.log(phi.clip(1e-9, 0.999999)), np.inf)
        self.z = pd.Series(z.to_numpy(), index=j.index.strftime("%Y-%m-%d %H:%M:%S"))
        self.hl = pd.Series(hl, index=self.z.index)
        self.beta = pd.Series(beta.to_numpy(), index=self.z.index)
        self.state = 0   # +1 long spread (long Y, short X), -1 short spread

    def on_bar(self, ctx):
        p = self.params
        y_sym, x_sym = ctx.symbols[0], ctx.symbols[1]
        if ctx.bar(y_sym) is None or ctx.bar(x_sym) is None or ctx.pending():
            return
        t = ctx.time
        z, hl, b = self.z.get(t), self.hl.get(t), self.beta.get(t)
        if z is None or z != z or hl is None or b is None or b != b:
            return
        if self.state != 0:
            stop = abs(z) > p["stop_z"] and (z * self.state < 0)   # diverged against the position
            done = abs(z) < p["exit_z"]
            if done or stop:
                ctx.close(y_sym, tag="Pairs exit" if done else "Pairs stop")
                ctx.close(x_sym, tag="Pairs exit" if done else "Pairs stop")
                self.state = 0
            return
        if not (p["min_half_life"] <= hl <= p["max_half_life"]):
            return
        eq = ctx.equity
        py, px = ctx.close_of(y_sym), ctx.close_of(x_sym)
        qy = math.floor(eq * p["leg_pct"] / 100.0 / py)
        qx = math.floor(eq * p["leg_pct"] / 100.0 * min(abs(b), 3.0) / px)   # beta-weighted hedge leg
        if qy < 1 or qx < 1:
            return
        # spread = y - beta*x: long the spread is long Y and short beta*X (long X when beta < 0)
        x_long_spread = ctx.sell if b > 0 else ctx.buy
        x_short_spread = ctx.buy if b > 0 else ctx.sell
        if z < -p["entry_z"]:        # spread too low: Y cheap vs X
            ctx.buy(y_sym, qty=qy, tag="Pairs long spread")
            x_long_spread(x_sym, qty=qx, tag="Pairs long spread")
            self.state = 1
        elif z > p["entry_z"]:
            ctx.sell(y_sym, qty=qy, tag="Pairs short spread")
            x_short_spread(x_sym, qty=qx, tag="Pairs short spread")
            self.state = -1
