# T-V3 trading bot (current setup, updated 2026-11-29)

A 5-minute intraday trend bot for Robinhood. It is in **DRY RUN** now: it places no real orders. It goes live only when the
user says so and names the list. The dated change history from Oct 17 to Oct 29 is in `README_history_oct2026.md`.

## Daily schedule (Central time, weekdays)

| Time | Job | Instructions |
|---|---|---|
| 7:30 AM | Morning picker: builds the stock lists, pushes new 5-min bars to GitHub, sets up the day's dry-run job | `morning_lists_prompt.txt` |
| 8:35 AM - 3:05 PM, every 5 min | Dry-run pass for two lists side by side (S&P 201-300 and Nasdaq 100) | `dry_step_prompt.txt` (wrapper `dry_pass.sh`) |
| Hourly 7:45 AM - 3:45 PM | Options calls vs puts snapshot (info only, never changes a trade) | `options/intraday_prompt.txt` |
| First pass after 3:00 PM | Options close snapshot | `dry_step_prompt.txt` step 6b |
| 3:45 PM | Options "info icon" analysis for the website | `options/analysis_prompt.txt` |
| When live | Live pass (same rule, real orders) | `live_step_prompt.txt` |

## Picking the stocks (`picker/`)

Each morning `picker/build_lists.py` ranks three universes using the bars through the previous day:
- **S&P 500 ranks 201-300** (`universe_sp201_300.txt`), dry-run profile `dry_sp/`. The QQQ rule is OFF.
- **Nasdaq 100** (`universe_ndx100.txt`), dry-run profile `dry_ndx/`. The QQQ rule is ON.
- **S&P 100** (`universe_sp100.txt`). This one is a list only and is not traded.

Picker method, "ADX then momentum": take the top 20 by average 5-min ADX over the last 20 days, then the top 10 of those by
20-day return. There is a dollar-volume liquidity filter (`avgvol.json`). The output goes to `lists.json` and
`lists_history.csv` and is written into each profile's `config.json` `symbols`. `publish_lists.py` puts the lists on the
website and `push_bars.py` pushes the new bars to `data/bars_5min/`.

## The trading rule (`trend_rule_v3.py`, run by `tv3_live.py`)

Indicators on 5-min regular-hours bars: MACD(12,26,9), +DI/-DI(14), ADX(14), ATR(14), session VWAP, and the opening range
(8:30-8:45 high and low).

**Buy** at a bar close, from 8:50 AM until the last buy at 2:55 PM, when all of these hold:
- Trend up: MACD > signal AND +DI > -DI AND ADX >= 20.
- Score >= 70. Points: MACD > signal +30, MACD > 0 +10, +DI > -DI +30, ADX >= 20 +10 (>= 25 +20). The RSI part was removed on Oct 27.
- Close > VWAP AND close > opening-range high.
- There is no open position in that stock.
- Nasdaq profile only: QQQ is above its own intraday VWAP (`market_filter`).

Also buy on a double-bottom breakout: two lows within 0.3% of each other, a neckline 1%+ above them, and the close above
the neckline and above VWAP.

When several stocks signal on the same bar, they are ranked on ADX, relative volume and closeness to VWAP in ATRs. The
best ones are bought while the slots allow.

**Size:** 2 slots of $2,000 each (`buy_usd` 2000, `money_cap` 4050), whole shares. There is a $100 daily loss limit
(realized plus open). Hitting it sells everything and stops buying for the day.

**Sell** at a bar close when any of these hold:
- Trend fade: the MACD histogram has fallen 2 bars in a row AND ADX < 25.
- Profit protect: the close is 1%+ above the buy AND more than 1.5 x ATR below the highest close since the buy.
- Close < VWAP, or close < opening-range low.
- Stop: buy price - 2 x ATR(14), kept between 0.5% and 2% below the buy. A resting stop-market order is placed with every buy.

The stop trails the highest close at its starting distance, but only once the highest close is 1% above the buy
(`trail_start_pct`). It never moves down.

Positions are held overnight. There is no end-of-day sell-off.

## Files

- `tv3_live.py`: one 5-minute step per profile (`TV3_HOME=<profile folder>`). It also holds the commands `need`, `add-json`,
  `add-bars`, `step`, `call`, `stop-placed`, `stop-filled` and `fill`.
- `trend_rule_v3.py`: the rule and indicators. `MODES['regular_hold']` is the one in use.
- `config.json`: the main (live) bot config. `mode` is `dry_run` and must not be switched to `live` without the user's message.
- `dry_sp/`, `dry_ndx/`: dry-run profiles, each with `config.json`, `state.json`, per-day logs and call logs.
- `site_log.py`: writes each pass to the website log (`logs/YYYY-MM-DD.txt` in the myagent_v3 repo).
- `options/`: the calls vs puts snapshot scripts (`snap.py`, `wide.py`, `analyze.py`, `grab.py`). Options data is info
  only and is never used as a trade filter.
- `backtest/`: every backtest script and report behind the rule choices. The 5-min bars themselves are in the repo's
  `data/bars_5min/`.
- `charts/`: trade chart pages. The style the user picked is 5-min candles + VWAP + opening range + stop + markers, then MACD, then ADX/DI.

## Safety rules

- Robinhood agentic account only. Never touch options positions. In dry run, no order tools at all.
- Kill switch: create `KILL` (live) or `STOP_DRY` (dry runs) in this folder.
- Copy on GitHub: `sync_github.py` copies the code, configs, prompts, states and logs to the `algo/` folder of the
  myagent_v3 repo. Account numbers are masked there and bar data is excluded.
