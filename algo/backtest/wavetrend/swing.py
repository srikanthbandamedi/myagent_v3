#!/usr/bin/env python3
"""WaveTrend swing trading, no intraday rule (user request 2026-11-30).
Daily WaveTrend 10/21 (same formula as run.py). A buy cross (wt1 crosses above wt2) at a day's close is a buy signal;
a sell cross (wt1 crosses below wt2) on a held stock is the exit. Orders fill at the NEXT day's open (signals are only
known after the close). 2 slots x $2,000: on days with more signals than free slots, take the 2 "strongest":
  oversold : lowest wt1 at the cross (deepest below zero; the indicator's own "strong buy" idea)
  spread   : largest wt1 - wt2 gap at the cross (sharpest turn)
Positions still open on the last day are marked at that day's close. No commissions; split-adjusted Robinhood daily bars.
Signals from Mar 2 2026, last day Nov 27 2026. usage: python3 swing.py [SLOTS]"""
import csv, os, sys
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run import wavetrend, DAILY, PICK, UNIV, OUT
SLOTS = int(sys.argv[1]) if len(sys.argv) > 1 else 2
BUY, START, END = 2000.0, '2026-03-02', '2026-11-27'


def load(s):
    rows = [dict(day=r['date'], o=float(r['open']), h=float(r['high']), l=float(r['low']), c=float(r['close']))
            for r in csv.DictReader(open(os.path.join(DAILY, s + '.csv')))]
    w1, w2 = wavetrend(rows)
    for i, r in enumerate(rows):
        ok = i > 0 and None not in (w1[i], w2[i], w1[i - 1], w2[i - 1])
        r['wt1'], r['wt2'] = w1[i], w2[i]
        r['buy'] = ok and w1[i] > w2[i] and w1[i - 1] <= w2[i - 1]
        r['sell'] = ok and w1[i] < w2[i] and w1[i - 1] >= w2[i - 1]
    return {r['day']: r for r in rows}


def run(D, syms, rank):
    days = sorted(d for d in set().union(*(D[s] for s in syms)) if START <= d <= END)
    pos, trades, pending_buy, pending_sell = {}, [], [], []
    for day in days:
        # fill yesterday's orders at today's open
        for s in pending_sell:
            p = pos.pop(s); px = D[s][day]['o'] if day in D[s] else p['last']
            trades.append(dict(symbol=s, buy_day=p['day'], sell_day=day, buy=p['px'], sell=px, why='WT sell cross',
                               days_held=p['n'], pnl_usd=round((px / p['px'] - 1) * BUY, 2)))
        for s in pending_buy:
            if len(pos) < SLOTS and s not in pos and day in D[s]:
                pos[s] = dict(day=day, px=D[s][day]['o'], last=D[s][day]['o'], n=0)
        pending_buy, pending_sell = [], []
        # today's close: update, then signals for tomorrow's open
        for s, p in pos.items():
            if day in D[s]:
                p['last'] = D[s][day]['c']; p['n'] += 1
                if D[s][day]['sell']:
                    pending_sell.append(s)
        free = SLOTS - len(pos) + len(pending_sell)
        if free > 0 and day < END:
            c = [s for s in syms if s not in pos and day in D[s] and D[s][day]['buy']]
            pending_buy = sorted(c, key=lambda s: rank(D[s][day]))[:free]
    for s, p in pos.items():
        trades.append(dict(symbol=s, buy_day=p['day'], sell_day=END, buy=p['px'], sell=p['last'], why='still open at end',
                           days_held=p['n'], pnl_usd=round((p['last'] / p['px'] - 1) * BUY, 2)))
    return trades


def stats(tr):
    w = [x['pnl_usd'] for x in tr]; n = len(w) or 1
    eq = pk = dd = 0.0
    for x in sorted(tr, key=lambda x: x['sell_day']):
        eq += x['pnl_usd']; pk = max(pk, eq); dd = min(dd, eq - pk)
    m = defaultdict(float)
    for x in tr:
        m[x['sell_day'][:7]] += x['pnl_usd']
    return dict(trades=len(w), win_rate=round(100 * sum(p > 0 for p in w) / n, 1), avg_return_pct=round(sum(w) / n / BUY * 100, 2),
                avg_days_held=round(sum(x['days_held'] for x in tr) / n, 1), total_pnl_usd=round(sum(w)),
                total_return_pct_on_cap=round(100 * sum(w) / (BUY * SLOTS), 1), max_drawdown_usd=round(dd),
                best=round(max(w, default=0)), worst=round(min(w, default=0)),
                months=' '.join('%s:%+d' % (k[5:], round(v)) for k, v in sorted(m.items())))


RANKS = {'oversold': lambda r: r['wt1'], 'spread': lambda r: -(r['wt1'] - r['wt2'])}


def main():
    rows = []
    for key, (label, fn, _) in UNIV.items():
        syms = open(os.path.join(PICK, fn)).read().split()
        D = {s: load(s) for s in syms}
        sig = sum(D[s][d]['buy'] for s in syms for d in D[s] if START <= d <= END)
        for name, rk in RANKS.items():
            tr = run(D, syms, rk)
            row = dict(universe=label, rank=name, start=START, end=END, slots=SLOTS, buy_signals_in_universe=sig, **stats(tr))
            rows.append(row); print(row, flush=True)
            with open(os.path.join(OUT, 'swing_%s_%s_%dslots.csv' % (key, name, SLOTS)), 'w', newline='') as fh:
                wr = csv.DictWriter(fh, fieldnames=list(tr[0])); wr.writeheader(); wr.writerows(tr)
    q = {r['date']: float(r['close']) for r in csv.DictReader(open(os.path.join(DAILY, 'QQQ.csv')))}
    qd = sorted(d for d in q if d < START)[-1]
    rows.append(dict(universe='QQQ buy and hold', rank='', start=START, end=END, slots='',
                     total_return_pct_on_cap=round(100 * (q[END] / q[qd] - 1), 1)))
    print(rows[-1])
    f = []
    for r in rows:
        f += [k for k in r if k not in f]
    with open(os.path.join(OUT, 'summary_swing_%dslots.csv' % SLOTS), 'w', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=f); wr.writeheader(); wr.writerows(rows)


if __name__ == '__main__':
    main()
