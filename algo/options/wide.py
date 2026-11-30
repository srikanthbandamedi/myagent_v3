"""Top 50 calls-vs-puts lists across S&P 500 ranks 1-300 + Nasdaq 100 (user request 2026-11-10).

Not a filter of the 7:30 AM picker lists: the whole universe in wide_universe.json is ranked.
Near term = options expiring within 7 days, long term = the rest (Robinhood only splits dollar
premium by expiry, max 7 days). Ranked by call $ / put $; calls-only first, no-trades excluded.

Usage: python3 wide.py YYYY-MM-DD H:MM intraday|close SCAN1.json SCAN2.json [write]
SCANn.json = saved preview_scan results for batch1 / batch2 of wide_universe.json, columns
CP, PP, CP7, PP7 (optionsDayPremium C/P, and with daysToExpUpTo=7), COI, POI plus the defaults
(Total call volume, Total put volume, % Change, Last).
Writes D/options/wide/<day>.csv (all stocks, every run) and the top 50 per term into the repo's
logs/options/<day>.json under "wide" (snap.py keeps that key), then with `write` commits and pushes.
"""
import sys, os, json, csv, subprocess, time

D = os.path.dirname(os.path.abspath(__file__))
REPO = '/home/claude/myagent_v3'
day, tm, label = sys.argv[1], sys.argv[2], sys.argv[3]
files = [a for a in sys.argv[4:] if a != 'write']
U = json.load(open(os.path.join(D, 'wide_universe.json')))
sp = open(os.path.join(D, 'universe_sp1_300.txt')).read().split()
ndx = set(open(os.path.join(D, 'universe_ndx_live.txt')).read().split())
sprank = {s: i + 1 for i, s in enumerate(sp)}

f = lambda x: float(x) if x not in (None, '', 'None') else None
rows = {}
for fp in files:
    d = json.load(open(fp))
    for r in d['data']['result']['results']:
        c = r['columns']
        cp, pp, cp7, pp7 = f(c.get('CP')) or 0, f(c.get('PP')) or 0, f(c.get('CP7')) or 0, f(c.get('PP7')) or 0
        cv, pv = int(f(c.get('Total call volume')) or 0), int(f(c.get('Total put volume')) or 0)
        ratio = lambda a, b: round(a / b, 2) if b else None
        cl, pl = max(cp - cp7, 0), max(pp - pp7, 0)
        s = r['ticker']
        lists = ([f'S&P #{sprank[s]}'] if s in sprank else []) + (['NDX'] if s in ndx else [])
        rows[s] = dict(symbol=s, lists=lists, last=f(c.get('Last')),
                       pct_change=round(f(c['% Change']) * 100, 3) if f(c.get('% Change')) is not None else None,
                       call_vol=cv, put_vol=pv, calls_to_puts=ratio(cv, pv),
                       call_oi=int(f(c.get('COI')) or 0), put_oi=int(f(c.get('POI')) or 0),
                       near=dict(call_premium=round(cp7), put_premium=round(pp7), ratio=ratio(cp7, pp7)),
                       long=dict(call_premium=round(cl), put_premium=round(pl), ratio=ratio(cl, pl)))
want = set(U['batch1']) | set(U['batch2'])
missing = sorted(want - set(rows))
print('stocks', len(rows), 'of', len(want), 'missing', missing[:20])

def key(x):
    if not x['call_premium'] and not x['put_premium']:
        return None
    return float('inf') if not x['put_premium'] else x['ratio']

def top(term, n=50):
    rs = [r for r in rows.values() if key(r[term]) is not None]
    rs.sort(key=lambda r: (-key(r[term]), -r[term]['call_premium']))
    return [dict(r, rank=i + 1) for i, r in enumerate(rs[:n])]

snap = dict(time=tm, label=label, universe=len(rows), near=top('near'), long=top('long'))

# Full table for later study.
os.makedirs(os.path.join(D, 'wide'), exist_ok=True)
out = os.path.join(D, 'wide', day + '.csv')
cols = ['date', 'time_ct', 'label', 'symbol', 'lists', 'last', 'pct_change', 'call_vol', 'put_vol', 'call_oi', 'put_oi',
        'call_premium_7d', 'put_premium_7d', 'call_premium_later', 'put_premium_later']
old = [r for r in csv.DictReader(open(out))] if os.path.exists(out) else []
old = [r for r in old if not (r['time_ct'] == tm and r['label'] == label)]
for r in sorted(rows.values(), key=lambda r: r['symbol']):
    old.append(dict(date=day, time_ct=tm, label=label, symbol=r['symbol'], lists=' '.join(r['lists']), last=r['last'],
                    pct_change=r['pct_change'], call_vol=r['call_vol'], put_vol=r['put_vol'], call_oi=r['call_oi'], put_oi=r['put_oi'],
                    call_premium_7d=r['near']['call_premium'], put_premium_7d=r['near']['put_premium'],
                    call_premium_later=r['long']['call_premium'], put_premium_later=r['long']['put_premium']))
with open(out, 'w', newline='') as fh:
    w = csv.DictWriter(fh, cols)
    w.writeheader()
    w.writerows(old)

if os.path.isdir(REPO):
    jp = os.path.join(REPO, 'logs', 'options', day + '.json')
    os.makedirs(os.path.dirname(jp), exist_ok=True)
    J = json.load(open(jp)) if os.path.exists(jp) else dict(day=day, snapshots=[])
    W = [s for s in J.get('wide', []) if not (s['time'] == tm and s['label'] == label)] + [snap]
    W.sort(key=lambda s: (s['label'] == 'close', int(s['time'].split(':')[0]) * 60 + int(s['time'].split(':')[1])))
    J['wide'] = W
    json.dump(J, open(jp, 'w'), indent=1)
    dst = os.path.join(REPO, 'data', 'options_daily', 'wide')
    os.makedirs(dst, exist_ok=True)
    subprocess.run(['cp', out, dst])
    subprocess.run(['python3', 'scripts/build_index.py'], cwd=REPO, capture_output=True)
    print('top near', [r['symbol'] for r in snap['near'][:10]])
    print('top long', [r['symbol'] for r in snap['long'][:10]])
    if 'write' in sys.argv[4:]:
        g = lambda *a: subprocess.run(['git', '-C', REPO, *a], capture_output=True, text=True)
        g('add', 'logs', 'data/options_daily')
        c = g('commit', '-m', f'Options top 50 (S&P 1-300 + NDX) {tm} {day}\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01LujE8ZZx9RDXJsZUgq3oaQ')
        print(c.stdout.strip()[:120] or c.stderr.strip()[:200])
        for i in range(5):
            br = g('rev-parse', '--abbrev-ref', 'HEAD').stdout.strip()
            pr = g('push', '-u', 'origin', br)
            if pr.returncode == 0:
                print('pushed'); break
            g('pull', '--rebase', 'origin', br)
            time.sleep(2 ** (i + 1))
        else:
            print('push failed:', pr.stderr[:300])
