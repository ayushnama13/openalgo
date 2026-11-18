# Quant strategy library

Eleven published quantitative strategies written as backtest-engine strategies
(`Strategy` subclass with `init` / `on_bar`, see `services/backtest_engine.py`).
Each file is self-contained: paste it into the backtest editor, or load it by
path. Only `math`, `numpy` and `pandas` are used, all allowed in the strategy
sandbox.

## How they were chosen

Sources: arXiv q-fin (235 abstracts pulled via the arXiv API), plus the AQR,
SSRN/academic and Quantpedia canon, with Gemini used to extract and cross-check
rules. Selection rule: documented in a published source, stated positive
risk-adjusted performance, and implementable from OHLCV bars alone.

**Reported figures are quoted from the sources and are NOT verified here.**
Several decay out of sample or after costs. Treat them as a reason to test, not
as an expectation. Test with the engine's cost model on (`cost_preset`,
`spread_bps`, `impact_bps`).

## Strategies

| File | Idea | Source | Reported (unverified) | Bars / universe |
| --- | --- | --- | --- | --- |
| `tsmom_vol_target.py` | Sign of 12-month return, inverse-vol sized | Moskowitz, Ooi, Pedersen 2012 | Sharpe ~1.0 on 58 futures | daily, 2+ symbols |
| `trend_ewmac_ensemble.py` | Multi-speed EMA crossover forecast, vol scaled | Baz et al. 2015 (Man AHL); Carver | Sharpe ~1.0-1.2 gross | daily, 2+ symbols |
| `turtle_donchian.py` | 55/20 Donchian breakout, ATR sizing, 2N stop | Dennis/Eckhardt Turtles; Hurst et al. 2017 | modern Sharpe ~0.5-0.8 | daily, 1+ symbols |
| `kalman_trend.py` | Kalman local-linear-trend slope t-stat | Kalman 1960; Harvey 1989 | method, no canonical figure | daily, 1+ symbols |
| `xs_momentum_52wk_high.py` | Rank by 12-1 momentum + 52-week-high proximity | Jegadeesh-Titman 1993; George-Hwang 2004 | ~1.5%/mo W-L | daily, 10+ symbols |
| `short_term_reversal.py` | Long weekly losers, short winners | Jegadeesh 1990; Nagel 2012 | ~2%/mo pre-cost | daily, 10+ symbols |
| `pairs_trading_ou.py` | Cointegrated pair, OU z-score, half-life gate | Gatev et al. 2006; Avellaneda-Lee 2010 | ~11%/yr; Sharpe ~1.4 | daily/intraday, exactly 2 symbols |
| `vol_managed_portfolio.py` | Exposure scaled by 1/EWMA variance | Moreira-Muir 2017 | Sharpe 0.39 to 0.60 | daily, 1+ symbols |
| `risk_parity_trend_filter.py` | Inverse-vol weights + 200-bar trend filter | Asness et al. 2012; Faber 2007 | Sharpe ~0.6 vs 0.4 (60/40) | daily, multi-asset |
| `intraday_momentum.py` | First-30-min return predicts last 30 min | Gao, Han, Li, Zhou 2018 | ~6% alpha, Sharpe ~0.85 | intraday, index/ETF |
| `opening_range_breakout.py` | Break of first-15-min range, range stop, 2R target | Crabel 1990; Zarattini et al. 2024 | sample dependent | intraday, liquid names |

## Models and theorems used

- Ornstein-Uhlenbeck mean reversion: AR(1) phi gives kappa = -ln(phi), half-life = ln2/kappa (pairs).
- Cointegration via rolling OLS hedge ratio (Engle-Granger style residual spread).
- Kalman filter, minimum-variance causal estimator of a local linear trend.
- Variance targeting with persistent (EWMA / GARCH-like) volatility.
- Equal risk contribution (inverse-volatility is exact when correlations are equal).
- ATR-based fixed-fractional risk sizing (Turtles).

## Verifying

```
nice -n 19 taskset -c 0-3 uv run python strategies/quant_library/_harness.py [name ...]
```

Runs every strategy through the real `Engine` on synthetic data and checks that
it executes, trades, and is causal: changing all data after bar K does not change
any trade that closed before K. Synthetic returns are random, so the harness
proves the code runs and has no lookahead. It says nothing about profitability.

## Not covered

Options and volatility-carry strategies, market making, and ML models need
data or order-book features the OHLCV engine does not provide.
