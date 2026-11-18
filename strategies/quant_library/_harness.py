"""Run a quant_library strategy through the real backtest engine on synthetic data.

    nice -n 19 taskset -c 0-3 uv run python strategies/quant_library/_harness.py [name ...]

Checks: runs without error, produces trades, and is causal (trades closed before a
cut-off bar are identical when all later data is changed).
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "services"))
import _strategy_runner as sr  # noqa: E402
import backtest_engine as be  # noqa: E402

LIB = os.path.dirname(os.path.abspath(__file__))
INTRADAY = {"intraday_momentum", "opening_range_breakout"}


def daily_bars(n_sym=12, n=1500, seed=7):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-01", periods=n)
    mkt = rng.normal(0.0004, 0.01, n)
    out = {}
    for k in range(n_sym):
        trend = np.sin(np.arange(n) / (80 + 30 * k)) * 0.0006
        r = 0.8 * mkt + rng.normal(0, 0.01 + 0.002 * k, n) + trend
        c = 100 * np.exp(np.cumsum(r))
        o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.002, n))
        h = np.maximum(o, c) * (1 + abs(rng.normal(0, 0.004, n)))
        lo = np.minimum(o, c) * (1 - abs(rng.normal(0, 0.004, n)))
        out[f"NSE:S{k}"] = pd.DataFrame({"timestamp": idx, "open": o, "high": h, "low": lo,
                                        "close": c, "volume": rng.integers(100000, 1000000, n).astype(float)})
    # S1 is cointegrated with S0 (mean-reverting AR(1) spread) for the pairs strategy
    s0 = out["NSE:S0"]["close"].to_numpy()
    spread = np.zeros(n)
    for t in range(1, n):
        spread[t] = 0.9 * spread[t - 1] + rng.normal(0, 0.01)
    c1 = s0 * 0.8 * np.exp(spread)
    out["NSE:S1"] = pd.DataFrame({"timestamp": idx, "open": c1, "high": c1 * 1.002, "low": c1 * 0.998,
                                  "close": c1, "volume": out["NSE:S1"]["volume"]})
    return out


def intraday_bars(days=120, seed=11):
    rng = np.random.default_rng(seed)
    out = {}
    for sym in ("NSE:I0", "NSE:I1"):
        frames, px = [], 1000.0
        for d in pd.bdate_range("2024-01-01", periods=days):
            ts = pd.date_range(d + pd.Timedelta(hours=9, minutes=15), periods=75, freq="5min")
            drift = rng.normal(0, 0.0004)
            r = rng.normal(drift / 10, 0.0012, 75)
            c = px * np.exp(np.cumsum(r))
            o = np.r_[px, c[:-1]]
            frames.append(pd.DataFrame({"timestamp": ts, "open": o, "high": np.maximum(o, c) * 1.0004,
                                        "low": np.minimum(o, c) * 0.9996, "close": c,
                                        "volume": rng.integers(10000, 100000, 75).astype(float)}))
            px = c[-1]
        out[sym] = pd.concat(frames, ignore_index=True)
    return out


def load(name, bars, params=None):
    code = open(os.path.join(LIB, name + ".py")).read()
    from openalgo import ta
    cfg = be.EngineConfig(initial_capital=1_000_000, sizing_type="percent_equity", sizing_value=10,
                          max_positions=50, allow_short=True, product_type="CNC",
                          interval="5m" if name in INTRADAY else "1d", params=params or {})
    strat = sr._build_strategy(code, bars, cfg, list(bars), pd, np, ta, be)
    return be.Engine(bars, cfg, strat).run()


def run(name):
    bars = intraday_bars() if name in INTRADAY else daily_bars()
    if name == "pairs_trading_ou":
        bars = {k: bars[k] for k in ("NSE:S0", "NSE:S1")}
    res = load(name, bars)
    eq = pd.DataFrame(res.equity)
    ecol = "equity" if "equity" in eq.columns else eq.columns[-1]
    ret = eq[ecol].iloc[-1] / eq[ecol].iloc[0] - 1 if len(eq) else float("nan")
    # causality: perturb the last 40% of data; trades closed before the cut must not change
    first = next(iter(bars.values()))
    cut = int(len(first) * 0.6)
    rng = np.random.default_rng(3)
    b2 = {}
    for s, df in bars.items():
        d = df.copy()
        for c_ in ("open", "high", "low", "close"):
            d.loc[cut:, c_] = d.loc[cut:, c_].to_numpy() * np.exp(rng.normal(0, 0.05, len(d) - cut).cumsum())
        d["high"] = d[["open", "high", "low", "close"]].max(axis=1)
        d["low"] = d[["open", "high", "low", "close"]].min(axis=1)
        b2[s] = d
    res2 = load(name, b2)
    t_cut = str(first["timestamp"].iloc[cut])

    def key(r):
        return [(t["symbol"], str(t["entry_time"]), str(t["exit_time"]), round(float(t["quantity"]), 6))
                for t in r.trades if str(t["exit_time"]) < t_cut]

    causal = key(res) == key(res2)
    print(f"{name:26s} trades={len(res.trades):5d} ret={ret * 100:8.1f}% causal={causal} rej={dict(res.rejections)}")
    return len(res.trades) > 0 and causal


if __name__ == "__main__":
    names = sys.argv[1:] or sorted(f[:-3] for f in os.listdir(LIB) if not f.startswith("_") and f.endswith(".py"))
    ok = True
    for n in names:
        try:
            ok &= bool(run(n))
        except Exception as e:  # noqa: BLE001
            import traceback

            traceback.print_exc()
            print(f"{n}: FAIL {type(e).__name__}: {e}")
            ok = False
    sys.exit(0 if ok else 1)
