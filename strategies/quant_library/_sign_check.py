"""Sign sanity check: on data with persistent per-symbol drift, trend/momentum strategies must
profit and the reversal strategy must lose. Catches inverted long/short logic.

    nice -n 19 taskset -c 0-3 uv run python strategies/quant_library/_sign_check.py
"""
import sys

import numpy as np
import pandas as pd

import _harness as h


def drift_bars(n_sym=12, n=1500, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-01", periods=n)
    out = {}
    for k in range(n_sym):
        r = rng.normal((k - n_sym / 2) * 0.0006, 0.008, n)
        c = 100 * np.exp(np.cumsum(r))
        o = np.r_[c[0], c[:-1]]
        out[f"NSE:D{k}"] = pd.DataFrame({"timestamp": idx, "open": o, "high": np.maximum(o, c) * 1.002,
                                         "low": np.minimum(o, c) * 0.998, "close": c,
                                         "volume": np.full(n, 5e5)})
    return out


def ret(name):
    res = h.load(name, drift_bars())
    eq = pd.DataFrame(res.equity)["equity"]
    return eq.iloc[-1] / eq.iloc[0] - 1


if __name__ == "__main__":
    must_win = ["tsmom_vol_target", "trend_ewmac_ensemble", "kalman_trend", "xs_momentum_52wk_high", "turtle_donchian"]
    must_lose = ["short_term_reversal"]
    bad = 0
    for n in must_win + must_lose:
        r = ret(n)
        ok = r > 0 if n in must_win else r < 0
        bad += not ok
        print(f"{n:26s} ret={r * 100:8.1f}%  expected={'profit' if n in must_win else 'loss'}  {'OK' if ok else 'WRONG SIGN'}")
    sys.exit(1 if bad else 0)
