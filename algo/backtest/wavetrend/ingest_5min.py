#!/usr/bin/env python3
"""Merge saved get_equity_historicals 5-minute results into the repo's data/bars_5min/<SYM>.csv (regular hours only,
interpolated bars dropped, existing rows kept). usage: python3 ingest_5min.py FILE..."""
import csv, json, os, sys
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'data', 'bars_5min')
COLS = ['begins_at_utc', 'open', 'high', 'low', 'close', 'volume', 'session']
for f in sys.argv[1:]:
    for r in json.load(open(f))['data']['results']:
        s = r['symbol']; p = os.path.join(OUT, s + '.csv'); d = {}
        if os.path.exists(p):
            d = {x['begins_at_utc']: x for x in csv.DictReader(open(p))}
        n0 = len(d)
        for b in r.get('bars') or []:
            if b.get('interpolated') or b.get('session', 'reg') != 'reg':
                continue
            k = b['begins_at'].replace('+00:00', 'Z')
            if k not in d:
                d[k] = dict(begins_at_utc=k, open='%.6f' % float(b['open_price']), high='%.6f' % float(b['high_price']),
                            low='%.6f' % float(b['low_price']), close='%.6f' % float(b['close_price']), volume=b['volume'], session='reg')
        with open(p, 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=COLS, extrasaction='ignore'); w.writeheader(); [w.writerow(d[k]) for k in sorted(d)]
        print(s, '+%d' % (len(d) - n0), min(d)[:10], max(d)[:10])
