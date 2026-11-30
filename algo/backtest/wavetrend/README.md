# WaveTrend (10/21) on top of the 7:30 AM picker

Request 2026-11-30: keep only the picker names that also pass WaveTrend, backtest March to today, and say whether WT helps.

`python3 run.py [SLOTS]` (default 2). It rebuilds each morning's picker list (same steps as `picker/build_lists.py`) and
trades the live T-V3 rule with the engine from `ndx100/ndx100_test.py` (same as `sp_mid/run.py`), $2,000 per buy, 2 slots.
QQQ-above-VWAP filter as in the profile configs: on for Nasdaq 100, off for S&P 201-300 and S&P 1-100.

WaveTrend: LazyBear / Robinhood Legend "Wave Trend with Crosses", channel 10, average 21, wt2 = 4-bar SMA of wt1, on
daily bars (`daily/`, Robinhood, Aug 2025 on). Each morning uses the prior close only.
- `wt_state`: wt1 > wt2
- `wt_cross5`: wt1 crossed above wt2 in the last 5 sessions and is still above
- oversold cross (cross with wt1 <= -53): about 0.02-0.08 picker names a day, too rare to trade.

## Results, Mar 16 - Nov 27 2026, 2 slots

| Universe | Variant | Picks removed | Trades | Win % | Avg/trade | Total P&L | Max DD |
|---|---|---|---|---|---|---|---|
| S&P 201-300 | picker | 0% | 1168 | 35.8 | +0.057% | +$1,331 | -$637 |
| | + WT state | 45% | 760 | 34.9 | +0.066% | +$1,004 | -$859 |
| | + WT cross 5d | 72% | 462 | 32.7 | +0.062% | +$576 | -$876 |
| Nasdaq 100 | picker | 0% | 900 | 36.0 | +0.094% | +$1,689 | -$436 |
| | + WT state | 40% | 636 | 36.3 | +0.113% | +$1,433 | -$391 |
| | + WT cross 5d | 69% | 388 | 35.6 | +0.060% | +$468 | -$485 |
| S&P 1-100 | picker | 0% | 1182 | 34.0 | +0.073% | +$1,718 | -$552 |
| | + WT state | 40% | 814 | 35.9 | +0.077% | +$1,259 | -$590 |
| | + WT cross 5d | 68% | 493 | 37.9 | +0.122% | +$1,206 | -$345 |

Total return on the $4,000 deployed (2 x $2,000): picker 33% / 42% / 43%; WT state 25% / 36% / 31%; WT cross 14% / 12% / 30%.

Verdict: WT lowers total P&L in all three universes. Per-trade averages move by a few hundredths of a percent, which is
inside one standard error (about 0.04-0.07% per trade), and the direction is not consistent (cross helps S&P 1-100 per
trade, hurts Nasdaq 100). It mostly cuts the number of trades.

Limits: current index membership used for the whole period (survivorship); TRI has 5-min bars only from May 4; Nov 27
was a half day; liquidity uses Robinhood daily-bar volume instead of the scanner's 20-day average; the $100 daily loss
limit is not modelled (same as earlier backtests).

`ingest_5min.py` merges saved Robinhood 5-min results into `data/bars_5min` (used to backfill 68 S&P 100 names to Feb 23
and add Nov 27 for every picker stock).

## WaveTrend alone, no picker (`run_wt_only.py`)

Request 2026-11-30: ignore the picker's liquidity / ADX / momentum steps; any universe stock with a WaveTrend buy cross
may be bought that day. Same engine, period, 2 x $2,000 and QQQ settings. No list cap (the engine's usual ranking
chooses when more stocks signal than there are slots).

| Universe | Variant | Names/day | Trades | Win % | Avg/trade | Total P&L | Max DD |
|---|---|---|---|---|---|---|---|
| S&P 201-300 | picker (from above) | 10 | 1168 | 35.8 | +0.057% | +$1,331 | -$637 |
| | WT cross yesterday | 7.7 | 876 | 32.1 | -0.030% | -$517 | -$838 |
| | WT cross in last 5 days | 29.2 | 1697 | 30.3 | -0.023% | -$793 | -$1,660 |
| Nasdaq 100 | picker (from above) | 10 | 900 | 36.0 | +0.094% | +$1,689 | -$436 |
| | WT cross yesterday | 7.6 | 665 | 31.4 | -0.021% | -$281 | -$715 |
| | WT cross in last 5 days | 28.5 | 1168 | 33.1 | -0.006% | -$137 | -$806 |
| S&P 1-100 | picker (from above) | 10 | 1182 | 34.0 | +0.073% | +$1,718 | -$552 |
| | WT cross yesterday | 7.8 | 886 | 34.7 | +0.015% | +$259 | -$464 |
| | WT cross in last 5 days | 30.0 | 1567 | 32.0 | -0.017% | -$531 | -$1,219 |

Verdict: replacing the picker with WaveTrend crosses loses money in 5 of 6 runs and trails the picker by $1,400-$2,100
in every universe. The ADX + momentum picker is what makes the intraday rule profitable.

## WaveTrend swing trading, no intraday rule (`swing.py`)

Request 2026-11-30: buy when WaveTrend turns buy (wt1 crosses above wt2 at the daily close), sell when it turns red
(wt1 crosses below wt2), and take only the 2 strongest signals instead of every cross. Orders fill at the next day's open.
2 slots x $2,000, Mar 2 - Nov 27 2026, open positions marked at the Nov 27 close. "Strongest" was tested two ways:
`oversold` = lowest wt1 at the cross, `spread` = largest wt1 - wt2 gap. Each universe had about 1,400-1,460 buy crosses.

| Universe | Strongest by | Trades | Win % | Avg/trade | Avg days held | Total P&L | Return on $4k | Max DD |
|---|---|---|---|---|---|---|---|---|
| S&P 201-300 | oversold | 51 | 39.2 | +0.89% | 7.3 | +$907 | 23% | -$605 |
| | spread | 58 | 34.5 | +0.22% | 6.4 | +$250 | 6% | -$1,196 |
| Nasdaq 100 | oversold | 53 | 30.2 | -0.28% | 7.0 | -$301 | -8% | -$1,155 |
| | spread | 49 | 42.9 | +0.91% | 7.6 | +$889 | 22% | -$812 |
| S&P 1-100 | oversold | 51 | 35.3 | +0.60% | 7.4 | +$615 | 15% | -$924 |
| | spread | 57 | 43.9 | +0.31% | 6.6 | +$355 | 9% | -$579 |

Reference: intraday picker (Mar 16 - Nov 27) +$1,331 / +$1,689 / +$1,718 with -$637 / -$436 / -$552 drawdown.
QQQ buy and hold Mar 2 - Nov 27: +7.2%. With 5 slots instead of 2 the swing results get worse (-$1,069 to +$914).

Verdict: below the intraday picker in every universe, with larger drawdowns. Only about 50 trades per run, and the
best "strongest" ranking flips between universes (oversold wins on S&P 201-300, loses on Nasdaq 100), so the
positive runs look like luck in which 2 of ~8 daily crosses were taken, not a reliable edge.
