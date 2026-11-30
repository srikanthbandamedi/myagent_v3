"""Save one day's call/put snapshot for the list stocks.

Usage: python3 snap.py YYYY-MM-DD HH:MM [write] [intraday] < rows.txt
With `intraday` (user request 2026-11-10: snapshots at 7:45, 8:45, 12:45 CT) rows go to calls_puts_intraday.csv,
one row per date+time+symbol, plus a `signal` column (favor / skip / neutral / low-volume / pre-open).
rows.txt: one line per stock from the Robinhood preview_scan:
  SYM,last,pct_change,call_vol,put_vol,call_oi,put_oi,call_premium,put_premium,call_vol_avg10,put_vol_avg10,call_vol_avg20,put_vol_avg20,call_premium_7d,put_premium_7d
  (the last two added 2026-11-10: optionsDayPremium(callput, daysToExpUpTo=7), for the near/long term tabs)
Appends to options/calls_puts_daily.csv (one row per date+symbol, a later run that day replaces it),
copies it to the GitHub repo data/options_daily/, and with `write` commits and pushes.
"""
import sys, csv, os, shutil, subprocess, time, json

D = os.path.dirname(os.path.abspath(__file__))
INTRA = 'intraday' in sys.argv[3:]
OUT = os.path.join(D, 'calls_puts_intraday.csv' if INTRA else 'calls_puts_daily.csv')
REPO = '/home/claude/myagent_v3'
COLS = ['date', 'time_ct', 'symbol', 'last', 'pct_change', 'call_vol', 'put_vol', 'put_call_ratio',
        'call_oi', 'put_oi', 'oi_put_call_ratio', 'call_premium', 'put_premium', 'call_vol_avg10', 'put_vol_avg10', 'call_vol_avg20', 'put_vol_avg20', 'call_premium_7d', 'put_premium_7d'] + (['signal'] if INTRA else [])

def signal(cv, pv, ca, pa, tm):
    # Shadow filter only (not used for trading). Unusual = >=1,000 contracts and >=1.5x the 10-day average,
    # scaled to how much of the 8:30-3:00 CT session has passed.
    h, m = map(int, tm.split(':'))
    frac = min(max((h * 60 + m - 510) / 390, 0), 1)
    if frac == 0:
        return 'pre-open'
    tot, avg = cv + pv, (ca + pa) * frac
    if tot < 1000 or tot < 1.5 * avg:
        return 'low-volume'
    if pv >= 1.5 * max(cv, 1):
        return 'skip'
    if cv >= 2 * max(pv, 1):
        return 'favor'
    return 'neutral'

day, tm = sys.argv[1], sys.argv[2]
new = {}
for line in sys.stdin:
    p = [x.strip() for x in line.strip().split(',')]
    if len(p) == 11:
        p += ['', '']  # no 20-day averages (rows before 2026-11-10)
    if len(p) == 13:
        p += ['', '']  # no premium split by expiry (rows before 2026-11-10 close)
    if len(p) != 15:
        continue
    s, last, chg, cv, pv, coi, poi, cp, pp, ca, pa, ca20, pa20, cp7, pp7 = p
    f = lambda x: float(x) if x not in ('', 'None') else None
    cv, pv, coi, poi = f(cv), f(pv), f(coi), f(poi)
    r = dict(date=day, time_ct=tm, symbol=s, last=last, pct_change=round(float(chg) * 100, 3) if chg else '',
             call_vol=int(cv or 0), put_vol=int(pv or 0),
             put_call_ratio=round(pv / cv, 3) if cv else '',
             call_oi=int(coi or 0), put_oi=int(poi or 0),
             oi_put_call_ratio=round(poi / coi, 3) if coi else '',
             call_premium=round(f(cp) or 0), put_premium=round(f(pp) or 0),
             call_vol_avg10=round(f(ca) or 0, 1), put_vol_avg10=round(f(pa) or 0, 1),
             call_vol_avg20=round(f(ca20), 1) if f(ca20) is not None else '', put_vol_avg20=round(f(pa20), 1) if f(pa20) is not None else '',
             call_premium_7d=round(f(cp7)) if f(cp7) is not None else '', put_premium_7d=round(f(pp7)) if f(pp7) is not None else '')
    if INTRA:
        a20 = f(ca20) is not None and f(pa20) is not None
        r['signal'] = signal(cv or 0, pv or 0, f(ca20 if a20 else ca) or 0, f(pa20 if a20 else pa) or 0, tm)
    new[s] = r

rows = []
if os.path.exists(OUT):
    rows = [r for r in csv.DictReader(open(OUT)) if not (r['date'] == day and r['symbol'] in new and (not INTRA or r['time_ct'] == tm))]
rows += list(new.values())
rows.sort(key=lambda r: (r['date'], r['time_ct'].zfill(5), r['symbol']))
with open(OUT, 'w', newline='') as fh:
    w = csv.DictWriter(fh, COLS, restval='', extrasaction='ignore')
    w.writeheader()
    w.writerows(rows)
print('saved', len(new), 'rows for', day, '; total', len(rows))

def split(r):
    # Near term = expiring within 7 days (Robinhood's scanner can only split premium by expiry, max 7 days);
    # long term = the rest. Ratio = call premium / put premium (user request 2026-11-10).
    if not r.get('call_premium_7d') or r.get('put_premium_7d') in (None, ''):
        return {}
    cp, pp = float(r['call_premium'] or 0), float(r['put_premium'] or 0)
    cn, pn = float(r['call_premium_7d']), float(r['put_premium_7d'])
    cl, pl = max(cp - cn, 0), max(pp - pn, 0)
    ratio = lambda c, p: round(c / p, 2) if p else None
    return dict(near=dict(call_premium=round(cn), put_premium=round(pn), ratio=ratio(cn, pn)),
                long=dict(call_premium=round(cl), put_premium=round(pl), ratio=ratio(cl, pl)))

def site_json(day):
    # Website Options tab (user request 2026-11-10): every snapshot of the day in logs/options/<day>.json.
    snaps = {}
    for name, label in (('calls_puts_intraday.csv', None), ('calls_puts_daily.csv', 'close')):
        fp = os.path.join(D, name)
        if not os.path.exists(fp):
            continue
        for r in csv.DictReader(open(fp)):
            if r['date'] != day:
                continue
            key = (r['time_ct'], label)
            cv, pv = int(r['call_vol'] or 0), int(r['put_vol'] or 0)
            use20 = bool(r.get('call_vol_avg20')) and bool(r.get('put_vol_avg20'))
            ca, pa = (float(r['call_vol_avg20']), float(r['put_vol_avg20'])) if use20 else (float(r['call_vol_avg10'] or 0), float(r['put_vol_avg10'] or 0))
            tmx = r['time_ct'] if label is None else '15:00'
            snaps.setdefault(key, []).append(dict(
                symbol=r['symbol'], last=float(r['last'] or 0), pct_change=float(r['pct_change'] or 0) if r['pct_change'] else None,
                call_vol=cv, put_vol=pv, calls_to_puts=round(cv / pv, 2) if pv else None,
                call_oi=int(r['call_oi'] or 0), put_oi=int(r['put_oi'] or 0),
                avg=round(ca + pa), avg_days=20 if use20 else 10, signal=r.get('signal') or signal(cv, pv, ca, pa, tmx),
                **split(r)))
    lists = {}
    try:
        L = json.load(open(os.path.join(os.path.dirname(D), 'picker', 'lists.json')))
        if L.get('day') == day:
            for k, nm in (('sp201_300', 'S&P 201-300'), ('ndx100', 'NDX'), ('sp100', 'S&P 100')):
                for sym in L.get(k, {}).get('list', []):
                    lists.setdefault(sym, []).append(nm)
    except Exception:
        pass
    out = []
    for (t, label), rs in sorted(snaps.items(), key=lambda kv: int(kv[0][0].split(':')[0]) * 60 + int(kv[0][0].split(':')[1])):
        for r in rs:
            r['lists'] = lists.get(r['symbol'], [])
        rs.sort(key=lambda r: -(r['call_vol'] + r['put_vol']))
        out.append(dict(time=t, label=label or 'intraday', rows=rs))
    dst = os.path.join(REPO, 'logs', 'options')
    os.makedirs(dst, exist_ok=True)
    jp = os.path.join(dst, day + '.json')
    keep = {}
    try:
        keep = {k: v for k, v in json.load(open(jp)).items() if k == 'wide'}  # top 50 lists from wide.py
    except Exception:
        pass
    json.dump(dict(day=day, snapshots=out, **keep), open(jp, 'w'), indent=1)
    subprocess.run(['python3', 'scripts/build_index.py'], cwd=REPO, capture_output=True)

if os.path.isdir(REPO):
    site_json(day)
    dst = os.path.join(REPO, 'data', 'options_daily')
    os.makedirs(dst, exist_ok=True)
    shutil.copy(OUT, os.path.join(dst, os.path.basename(OUT)))
    readme = os.path.join(dst, 'README.md')
    if not os.path.exists(readme):
        open(readme, 'w').write(
            '# Daily calls vs puts\n\nOne row per stock per trading day, saved right after the 3:00 PM CT close from '
            'Robinhood\'s options scanner (all expirations added up).\n\n'
            '- call_vol / put_vol: contracts traded that day\n- put_call_ratio: put_vol / call_vol\n'
            '- call_oi / put_oi: open interest\n- call_premium / put_premium: dollars traded\n'
            '- call_vol_avg10 / put_vol_avg10: Robinhood\'s 10-day average volume\n\n'
            'Stocks: the bot\'s S&P 201-300 and Nasdaq 100 lists for that day. Started 2026-11-09.\n')
    if len(sys.argv) > 3 and sys.argv[3] == 'write':
        g = lambda *a: subprocess.run(['git', '-C', REPO, *a], capture_output=True, text=True)
        g('add', 'data/options_daily', 'logs')
        c = g('commit', '-m', f'Options calls vs puts {"intraday " + tm + " " if INTRA else ""}snapshot {day}\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01LujE8ZZx9RDXJsZUgq3oaQ')
        print(c.stdout.strip()[:200] or c.stderr.strip()[:200])
        for i in range(5):
            br = g('rev-parse', '--abbrev-ref', 'HEAD').stdout.strip()
            pr = g('push', '-u', 'origin', br)
            if pr.returncode == 0:
                print('pushed'); break
            g('pull', '--rebase', 'origin', br)
            time.sleep(2 ** (i + 1))
        else:
            print('push failed:', pr.stderr[:300])
