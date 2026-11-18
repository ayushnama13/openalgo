import math

# Kalman-filter local linear trend (state-space trend following)
# Sources: Kalman (1960); Harvey (1989) structural time-series models; commonly used by trend
# managers to cut whipsaw versus fixed moving averages (e.g. Winton, Man AHL white papers).
# Reported (not verified here): practitioner papers describe improved turnover-adjusted Sharpe vs
# MA crossover; no single canonical figure - treat as a method, verify with your own data.
# Theory: model log-price as level + slope with Gaussian noise
#   x_t = [level, slope],  x_t = F x_{t-1} + w (cov Q),  y_t = level + v (var R).
# The Kalman filter is the minimum-variance causal estimate of the slope. Go long when the slope is
# significantly positive (slope / sqrt(P_slope) > thresh), short when significantly negative.
class KalmanTrend(Strategy):
    params = {
        "q_level": 1e-5,    # process noise variance of the level (log-price units)
        "q_slope": 1e-9,    # process noise variance of the slope
        "r_obs": 1e-4,      # observation noise variance
        "thresh": 1.0,      # |t-stat of slope| needed to hold a position
        "vol_window": 60,
        "target_vol": 0.10,
        "ann": 252,
        "max_leverage": 1.0,
        "band_pct": 2.0,
        "allow_short": True,
    }

    def init(self, ctx):
        p = self.params
        F = np.array([[1.0, 1.0], [0.0, 1.0]])
        Q = np.diag([p["q_level"], p["q_slope"]])
        H = np.array([1.0, 0.0])
        self.tstat, self.vol = {}, {}
        for s in ctx.symbols:
            y = np.log(ctx.data(s)["close"].to_numpy())
            x = np.array([y[0], 0.0])
            P = np.eye(2) * 1e-2
            t = np.full(len(y), np.nan)
            for i in range(len(y)):
                x = F @ x
                P = F @ P @ F.T + Q
                S = H @ P @ H + p["r_obs"]
                K = (P @ H) / S
                x = x + K * (y[i] - H @ x)
                P = P - np.outer(K, H @ P)
                t[i] = x[1] / math.sqrt(max(P[1, 1], 1e-18))
            self.tstat[s] = t       # causal: only uses y[: i + 1]
            self.vol[s] = (pd.Series(y).diff().rolling(p["vol_window"]).std() * math.sqrt(p["ann"])).to_numpy()

    def on_bar(self, ctx):
        p = self.params
        n = len(ctx.symbols)
        for s in ctx.symbols:
            if ctx.bar(s) is None or ctx.pending(s):
                continue
            j = ctx.i(s)
            ts, v = self.tstat[s][j], self.vol[s][j]
            if not (ts == ts and v == v and v > 0) or j < 30:
                continue
            side = 1.0 if ts > p["thresh"] else (-1.0 if ts < -p["thresh"] else 0.0)
            if side < 0 and not p["allow_short"]:
                side = 0.0
            w = side * min(p["max_leverage"], p["target_vol"] / v / n) * 100.0 * 0.98
            pos = ctx.position(s)
            cur = pos.qty * ctx.close_of(s) / ctx.equity * 100.0 if pos else 0.0
            if side == 0.0 and pos:
                ctx.close(s, tag="Kalman: slope not significant")
            elif side != 0.0 and abs(w - cur) > p["band_pct"]:
                ctx.target_pct(s, w, tag="Kalman trend")
