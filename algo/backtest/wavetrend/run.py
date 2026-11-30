#!/usr/bin/env python3
"""WaveTrend (10/21) on top of the 7:30 AM picker (user request 2026-11-30).

Each morning, for each universe (S&P 500 ranks 201-300, Nasdaq 100, S&P 100), rebuild the picker list exactly like
picker/build_lists.py: 20-day avg daily volume x last close > $500M, top 20 by 20-day avg 5-min ADX, top 10 of those by
20-day return. Then trade the live T-V3 rule (same engine and fill model as sp_mid/run.py / ndx100_test.py) on:
  picker      : the 10 names only
  wt_state    : only the picker names whose daily WaveTrend is in buy state (wt1 > wt2) at yesterday's close
  wt_cross5   : only the picker names whose wt1 crossed above wt2 in the last 5 sessions and is still above
WaveTrend (LazyBear / Robinhood Legend "Wave Trend with Crosses"): ap = hlc3, esa = EMA(ap,10), d = EMA(|ap-esa|,10),
ci = (ap-esa)/(0.015 d), wt1 = EMA(ci,21), wt2 = SMA(wt1,4). Daily bars from Robinhood (wavetrend/daily, Aug 2025 on,
so the EMAs are warm by March). Only data through the prior close is used for each morning's list and filter.
Bars: data/bars_5min (Feb 23-Nov 27 2026). $2,000 per buy, 2 slots (money cap $4,050) unless SLOTS given.
QQQ-above-VWAP filter follows the profile configs: on for Nasdaq 100 (dry_ndx), off for S&P 201-300 and S&P 100.
usage: python3 run.py [SLOTS]"""
import csv, os, sys
from collections import defaultdict
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.abspath(__file__))
BT = os.path.dirname(HERE); ALGO = os.path.dirname(BT); REPO = os.path.dirname(ALGO)
BARS = os.path.join(REPO, 'data', 'bars_5min'); DAILY = os.path.join(HERE, 'daily'); OUT = os.path.join(HERE, 'results')
PICK = os.path.join(ALGO, 'picker')
SLOTS = int(sys.argv[1]) if len(sys.argv) > 1 else 2
END = '2026-11-27'
UNIV = {'sp201_300': ('S&P 201-300', 'universe_sp201_300.txt', False),
        'ndx100': ('Nasdaq 100', 'universe_ndx100.txt', True),
        'sp100': ('S&P 1-100', 'universe_sp100.txt', False)}
MIN_DOLLAR_VOL = 500e6

# --- reuse the backtest engine (run / summ) from ndx100_test.py without its data loading ---
src = open(os.path.join(BT, 'ndx100', 'ndx100_test.py')).read()
head = src.split('\n\n\nNEW = ')[0]
body = 'def run(' + src.split('def run(', 1)[1].split('import sys as _s')[0]
body = body.replace("            if cands and not VWOK.get(t, True):",
                    "            cands = [c for c in cands if ALLOW is None or c[0] in ALLOW.get(day, ())]\n"
                    "            if cands and not VWOK.get(t, True):")
g = {'__file__': os.path.join(BT, 'ndx100', 'ndx100_test.py'), 'ALLOW': None}
exec(head, g)
R, ct = g['R'], g['ct']
data, OL = {}, {}
g.update(data=data, OL=OL, VWOK={})
exec(body, g)


def load_5min(s):
    by = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(BARS, s + '.csv'))):
        if r.get('session', 'reg') != 'reg':
            continue
        t = ct(r['begins_at_utc'])
        if not (8 * 60 + 30 <= t.hour * 60 + t.minute < 15 * 60):
            continue
        by[t.strftime('%Y-%m-%d')].append(dict(t=t, h=float(r['high']), l=float(r['low']), c=float(r['close']), v=float(r['volume'])))
        OL[(s, t)] = (float(r['open']), float(r['low']))
    data[s] = dict(sorted(by.items()))


def qqq_vwok():
    cum, ok = defaultdict(lambda: [0.0, 0.0]), {}
    for r in csv.DictReader(open(os.path.join(BARS, 'QQQ.csv'))):
        if r.get('session', 'reg') != 'reg':
            continue
        t = ct(r['begins_at_utc']); c = cum[t.strftime('%Y-%m-%d')]
        h, l, cl, v = float(r['high']), float(r['low']), float(r['close']), float(r['volume'])
        c[0] += (h + l + cl) / 3 * v; c[1] += v
        ok[t] = cl > c[0] / c[1] if c[1] else True
    return ok


# --- WaveTrend on daily bars ---
def ema_tv(x, n):   # TradingView ta.ema: seeded with the SMA of the first n values
    out, a, prev = [None] * len(x), 2 / (n + 1), None
    for i, v in enumerate(x):
        if v is None:
            continue
        if prev is None:
            w = [y for y in x[max(0, i - n + 1):i + 1] if y is not None]
            if len(w) < n:
                continue
            prev = sum(w) / n
        else:
            prev = a * v + (1 - a) * prev
        out[i] = prev
    return out


def wavetrend(rows, n1=10, n2=21):
    ap = [(r['h'] + r['l'] + r['c']) / 3 for r in rows]
    esa = ema_tv(ap, n1)
    dev = ema_tv([abs(a - e) if e is not None else None for a, e in zip(ap, esa)], n1)
    ci = [(a - e) / (0.015 * d) if e is not None and d else None for a, e, d in zip(ap, esa, dev)]
    wt1 = ema_tv(ci, n2)
    wt2 = [sum(wt1[i - 3:i + 1]) / 4 if i >= 3 and None not in wt1[i - 3:i + 1] else None for i in range(len(wt1))]
    return wt1, wt2


DAILY_ROWS, WT = {}, {}


def load_daily(s):
    rows = [dict(day=r['date'], h=float(r['high']), l=float(r['low']), c=float(r['close']), v=float(r['volume']))
            for r in csv.DictReader(open(os.path.join(DAILY, s + '.csv')))]
    DAILY_ROWS[s] = rows
    wt1, wt2 = wavetrend(rows)
    st = {}
    for i, r in enumerate(rows):
        if wt1[i] is None or wt2[i] is None:
            continue
        cross = [k for k in range(max(1, i - 4), i + 1)
                 if None not in (wt1[k], wt2[k], wt1[k - 1], wt2[k - 1]) and wt1[k] > wt2[k] and wt1[k - 1] <= wt2[k - 1]]
        st[r['day']] = dict(wt1=wt1[i], wt2=wt2[i], state=wt1[i] > wt2[i], cross5=bool(cross) and wt1[i] > wt2[i],
                            cross1=i in cross, os_cross=bool(cross) and wt1[i] > wt2[i] and min(wt1[k] for k in cross) <= -53)
    WT[s] = st


def wt_before(s, day):   # WaveTrend at the last daily close before `day` (what a 7:30 AM run would see)
    ks = [k for k in WT[s] if k < day]
    return WT[s][max(ks)] if ks else None


def avg_dollar_vol(s, day):
    rows = [r for r in DAILY_ROWS[s] if r['day'] < day][-20:]
    return sum(r['v'] for r in rows) / len(rows) * rows[-1]['c'] if len(rows) >= 15 else None


# --- picker replay ---
def build_lists(syms):
    closes, dadx = {}, {}
    for s in syms:
        full = {k: v for k, v in data[s].items() if len(v) > 60}
        closes[s] = {k: v[-1]['c'] for k, v in full.items()}
        ks = sorted(full)
        for p_, k_ in zip(ks, ks[1:]):
            d_ = R.build_day(full[p_], full[k_], R.LIVE_MODE)
            x_ = [v for v in d_['adx'][d_['k0']:] if v is not None]
            if x_:
                dadx.setdefault(s, {})[k_] = sum(x_) / len(x_)
    days = sorted(set().union(*(data[s] for s in syms)))
    lists, ranked = {}, {}
    for day in days:
        info = {}
        for s in syms:
            c = [closes[s][k] for k in sorted(closes[s]) if k < day][-21:]
            a = [dadx.get(s, {})[k] for k in sorted(dadx.get(s, {})) if k < day][-20:]
            m = c[-1] / c[0] - 1 if len(c) >= 15 else None
            ax = sum(a) / len(a) if len(a) >= 14 else None
            dv = avg_dollar_vol(s, day)
            if m is not None and ax is not None and dv is not None and dv > MIN_DOLLAR_VOL:
                info[s] = (m, ax)
        top = sorted(sorted(info, key=lambda s: -info[s][1])[:20], key=lambda s: -info[s][0])[:10]
        if len(top) == 10:
            lists[day] = top; ranked[day] = len(info)
    return lists, ranked


def stats(tr, start, end):
    w = [x['pnl_usd'] for x in tr]
    r = [x['pnl_usd'] / 2000 * 100 for x in tr]
    eq = pk = dd = 0.0
    for x in sorted(tr, key=lambda x: x['sell_at']):
        eq += x['pnl_usd']; pk = max(pk, eq); dd = min(dd, eq - pk)
    n = len(w) or 1
    m = defaultdict(float)
    for x in tr:
        m[x['sell_at'][:7]] += x['pnl_usd']
    return dict(trades=len(w), win_rate=round(100 * sum(p > 0 for p in w) / n, 1), avg_return_pct=round(sum(r) / n, 3),
                total_pnl_usd=round(sum(w)), total_return_pct_on_cap=round(100 * sum(w) / (2000 * SLOTS), 1),
                max_drawdown_usd=round(dd), best=round(max(w, default=0)), worst=round(min(w, default=0)),
                months=' '.join('%s:%+d' % (k[5:], round(v)) for k, v in sorted(m.items())))


def main():
    os.makedirs(OUT, exist_ok=True)
    vw = qqq_vwok()
    rows, lists_out = [], []
    for key, (label, fn, use_qqq) in UNIV.items():
        syms = open(os.path.join(PICK, fn)).read().split()
        for s in syms:
            if s not in data:
                load_5min(s)
            if s not in WT:
                load_daily(s)
        lists, ranked = build_lists(syms)
        start = min(lists)
        allow = {'picker': {d: set(v) for d, v in lists.items()}}
        for mode in ('state', 'cross5', 'os_cross'):
            allow['wt_' + mode] = {d: {s for s in v if (wt_before(s, d) or {}).get(mode)} for d, v in lists.items()}
        for d in sorted(lists):
            lists_out.append(dict(day=d, universe=key, picker=' '.join(lists[d]),
                                  wt_state=' '.join(s for s in lists[d] if s in allow['wt_state'][d]),
                                  wt_cross5=' '.join(s for s in lists[d] if s in allow['wt_cross5'][d])))
        g['VWOK'] = vw if use_qqq else {}
        g['START'], g['END'] = start, END
        used = sorted(set().union(*lists.values()))
        base_tr = None
        for name, al in allow.items():
            if name == 'wt_os_cross':   # oversold crosses are reported as a count only (too rare to trade)
                continue
            g['ALLOW'] = al
            tr = g['run'](used, SLOTS)
            if name == 'picker':
                base_tr = tr
            kept = sum(len(v) for v in al.values()); tot = sum(len(v) for v in lists.values())
            row = dict(universe=label, variant=name, start=start, end=END, slots=SLOTS, list_days=len(lists),
                       avg_names_per_day=round(kept / len(lists), 2), picks_removed_pct=round(100 * (1 - kept / tot), 1),
                       **stats(tr, start, END))
            rows.append(row); print(row, flush=True)
            with open(os.path.join(OUT, 'trades_%s_%s_%dslots.csv' % (key, name, SLOTS)), 'w', newline='') as fh:
                wr = csv.DictWriter(fh, fieldnames=list(tr[0])); wr.writeheader(); wr.writerows(tr)
        # split the picker-only trades by the WaveTrend state on the buy day (same trades, no knock-on slot effects)
        for mode in ('state', 'cross5'):
            for flag in (True, False):
                sub = [x for x in base_tr if bool((wt_before(x['symbol'], x['buy_at'][:10]) or {}).get(mode)) == flag]
                row = dict(universe=label, variant='picker trades where wt_%s=%s' % (mode, 'yes' if flag else 'no'),
                           start=start, end=END, slots=SLOTS, **stats(sub, start, END))
                rows.append(row); print(row, flush=True)
        oc = sum(len(v) for v in allow['wt_os_cross'].values())
        rows.append(dict(universe=label, variant='wt oversold cross (<= -53) picks, count only', start=start, end=END,
                         slots=SLOTS, list_days=len(lists), avg_names_per_day=round(oc / len(lists), 2)))
    fields = []
    for r in rows:
        fields += [k for k in r if k not in fields]
    with open(os.path.join(OUT, 'summary_%dslots.csv' % SLOTS), 'w', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=fields); wr.writeheader(); wr.writerows(rows)
    with open(os.path.join(OUT, 'daily_lists.csv'), 'w', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=list(lists_out[0])); wr.writeheader(); wr.writerows(lists_out)


if __name__ == '__main__':
    main()
