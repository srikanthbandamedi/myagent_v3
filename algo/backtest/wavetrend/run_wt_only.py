#!/usr/bin/env python3
"""WaveTrend-only morning list (user request 2026-11-30): ignore the picker's liquidity / ADX / momentum steps and let
WaveTrend (10/21, daily, prior close) alone choose which universe stocks may be bought that day.
  wt_cross1 : wt1 crossed above wt2 at the prior close (the "cross" dot on Legend's Wave Trend with Crosses)
  wt_cross5 : wt1 crossed above wt2 in the last 5 sessions and is still above
No cap on list size: when more stocks signal than there are slots, the engine's usual ranking picks.
Same engine, period (Mar 16-Nov 27), sizing (2 x $2,000) and QQQ settings as run.py. The live picker is not touched.
usage: python3 run_wt_only.py [SLOTS]"""
import csv, os, sys
import run as B   # run.py: engine, data loaders, WaveTrend, stats

START = '2026-03-16'


def main():
    os.makedirs(B.OUT, exist_ok=True)
    vw = B.qqq_vwok()
    rows = []
    for key, (label, fn, use_qqq) in B.UNIV.items():
        syms = open(os.path.join(B.PICK, fn)).read().split()
        for s in syms:
            if s not in B.data:
                B.load_5min(s)
            if s not in B.WT:
                B.load_daily(s)
        days = sorted(d for d in set().union(*(B.data[s] for s in syms)) if START <= d <= B.END)
        B.g['VWOK'] = vw if use_qqq else {}
        B.g['START'], B.g['END'] = START, B.END
        for mode in ('cross1', 'cross5'):
            allow = {d: {s for s in syms if (B.wt_before(s, d) or {}).get(mode)} for d in days}
            B.g['ALLOW'] = allow
            tr = B.g['run'](syms, B.SLOTS)
            n = [len(v) for v in allow.values()]
            row = dict(universe=label, variant='wt_only_' + mode, start=START, end=B.END, slots=B.SLOTS, list_days=len(days),
                       avg_names_per_day=round(sum(n) / len(n), 1), days_with_no_names=sum(x == 0 for x in n),
                       **B.stats(tr, START, B.END))
            rows.append(row); print(row, flush=True)
            with open(os.path.join(B.OUT, 'trades_%s_wt_only_%s_%dslots.csv' % (key, mode, B.SLOTS)), 'w', newline='') as fh:
                wr = csv.DictWriter(fh, fieldnames=list(tr[0])); wr.writeheader(); wr.writerows(tr)
    with open(os.path.join(B.OUT, 'summary_wt_only_%dslots.csv' % B.SLOTS), 'w', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)


if __name__ == '__main__':
    main()
