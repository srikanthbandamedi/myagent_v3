"""Info-icon analysis for every ticker on the website's options tabs (user request 2026-11-19).

For each ticker that appeared in any options tab that day, explains what is likely driving the
elevated calls or puts, modeled on the AMGN Nov 19 write-up: totals vs normal, where the volume sits
(expiry, strikes, in/out of the money, volume vs open interest), catalysts (dividend, earnings, price
move) and what it suggests. Deep strike tables need deep/<SYM>.json (from grab.py dump).

Usage:
  python3 analyze.py pick DAY            -> prints the tickers that get a strike-level breakdown
  python3 analyze.py build DAY [write]   -> writes repo logs/options/analysis/DAY.json (+ commit/push)
Inputs in D/options/analysis/DAY/: context.json (preview_scan: Ex-dividend date, Earnings date,
Implied volatility, chg5, rvol, coi10, poi10, dps), close_b1.json/close_b2.json (the close wide scans
with avg10/avg20 columns), deep/<SYM>.json.
"""
import sys, os, json, glob, datetime as dt, subprocess, time
D = os.path.dirname(os.path.abspath(__file__))
REPO = '/home/claude/myagent_v3'
cmd, day = sys.argv[1], sys.argv[2]
A = os.path.join(D, 'analysis', day)
f = lambda x: float(x) if x not in (None, '', 'None') else None
today = dt.date.fromisoformat(day)

opts = json.load(open(f'{REPO}/logs/options/{day}.json'))
# tab rows: last snapshot each ticker appeared in, per tab
tabs = {}   # sym -> {tab: (time, row)}
for s in opts.get('snapshots', []):
    for r in s['rows']:
        for t in ('near', 'long'):
            if r.get(t): tabs.setdefault(r['symbol'], {})[f'Options: {t} term'] = (s['time'], r)
for s in opts.get('wide', []):
    for t in ('near', 'long'):
        for r in s.get(t, []):
            tabs.setdefault(r['symbol'], {})[f'Top 50 options: {t} term'] = (s['time'], r)

ctx = {}
if os.path.exists(f'{A}/context.json'):
    for r in json.load(open(f'{A}/context.json'))['data']['result']['results']: ctx[r['ticker']] = r['columns']
avg = {}
for fp in glob.glob(f'{A}/close_b*.json'):
    for r in json.load(open(fp))['data']['result']['results']: avg[r['ticker']] = r['columns']
for _s, _c in ctx.items(): avg.setdefault(_s, _c)   # context scan also carries Call/Put avg20 (daily job)

def ymd(x):
    x = f(x)
    if not x: return None
    s = str(int(round(x)))
    try: return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except ValueError: return None

def bdays(a, b):  # trading days from a to b (b>a), weekdays only
    n, d = 0, a
    step = 1 if b >= a else -1
    while d != b:
        d += dt.timedelta(days=step)
        if d.weekday() < 5: n += step
    return n

def latest_row(sym):
    best = None
    for tab, (tm, r) in tabs[sym].items():
        if best is None or tm >= best[0]: best = (tm, r)
    return best[1]

def pick():
    """Strike-level breakdown for the stocks that matter most: in each tab, the top 10 by calls/puts $
    and the 3 most put-heavy, keeping those whose busier side traded >= 1,000 contracts and >= 1.5x its
    20-day average, and whose busier side has at least 2x the other side's dollars. Capped at 12 a day (biggest premium first)."""
    out = {}
    close_w = [s for s in opts.get('wide', []) if s.get('label') == 'close'] or opts.get('wide', [])[-1:]
    close_m = [s for s in opts.get('snapshots', []) if s.get('label') == 'close'] or opts.get('snapshots', [])[-1:]
    groups = []
    for t in ('near', 'long'):
        if close_w: groups.append([(r, r[t]) for r in close_w[-1][t]])
        if close_m: groups.append([(r, r.get(t)) for r in close_m[-1]['rows'] if r.get(t)])
    def rk(x):
        if not x or (not x['call_premium'] and not x['put_premium']): return None
        return 1e9 if not x['put_premium'] else x['ratio']
    for g in groups:
        g = [z for z in g if rk(z[1]) is not None]
        g.sort(key=lambda z: -rk(z[1]))
        for r, x in g[:10] + g[-3:]:
            s = r['symbol']; a = avg.get(s, {})
            calls = x['call_premium'] >= x['put_premium']
            v = r['call_vol'] if calls else r['put_vol']
            a20 = f(a.get('Call avg20' if calls else 'Put avg20')) or f(a.get('Call avg10' if calls else 'Put avg10'))
            big, small_ = (x['call_premium'], x['put_premium']) if calls else (x['put_premium'], x['call_premium'])
            if v >= 1000 and (not a20 or v >= 1.5 * a20) and big >= 2 * small_:
                prem = x['call_premium'] if calls else x['put_premium']
                out[s] = max(out.get(s, (0, ''))[0], prem), ('call' if calls else 'put')
    best = sorted(out.items(), key=lambda kv: -kv[1][0])[:12]
    return {s: side for s, (p, side) in best}

def money(n):
    if n is None: return '–'
    return f'${n/1e6:.1f}M' if n >= 1e6 else f'${n/1e3:.0f}K' if n >= 1e3 else f'${n:.0f}'
def num(n): return '–' if n is None else f'{int(round(n)):,}'
def ddate(d): return d.strftime('%b %-d')

def deep_read(sym, px, side, ctxinfo):
    fp = f'{A}/deep/{sym}.json'
    if not os.path.exists(fp) or not px: return None
    rows = [r for r in json.load(open(fp)) if r['type'] == side and r.get('volume')]
    if not rows: return None
    tot = sum(r['volume'] for r in rows)
    by_exp = {}
    for r in rows:
        e = by_exp.setdefault(r['expiry'], [0, 0.0]); e[0] += r['volume']; e[1] += r['volume'] * 100 * float(r['mark_price'] or 0)
    exps = sorted(by_exp.items(), key=lambda kv: -kv[1][0])
    top = sorted(rows, key=lambda r: -r['volume'])[:6]
    def mny(r):
        k = r['strike']; d = (k - px) / px * 100
        itm = (k < px) if side == 'call' else (k > px)
        if abs(d) < 1.5: return 'at the money'
        return f'{abs(d):.0f}% in the money' if itm else f'{abs(d):.0f}% out of the money'
    deepitm = sum(r['volume'] for r in rows if abs(float(r['delta'] or 0)) >= 0.8)
    otm = sum(r['volume'] for r in rows if abs(float(r['delta'] or 0)) < 0.45)
    newpos = [r for r in top if r['open_interest'] and r['volume'] > r['open_interest']]
    table = dict(cols=['Expiry', 'Strike', 'Volume', 'Open interest', 'Price', 'vs stock'],
                 rows=[[ddate(dt.date.fromisoformat(r['expiry'])), f"{r['strike']:g} {side[0].upper()}", num(r['volume']), num(r['open_interest']),
                        f"${float(r['mark_price'] or 0):.2f}", mny(r)] for r in top])
    return dict(total=tot, exps=exps, top=top, deepitm=deepitm, otm=otm, newpos=newpos, table=table)

def analyze(sym):
    r = latest_row(sym); c = ctx.get(sym, {}); a = avg.get(sym, {})
    px = r.get('last') or f(c.get('Last'))
    cv, pv = r.get('call_vol') or 0, r.get('put_vol') or 0
    near, long_ = r.get('near') or {}, r.get('long') or {}
    cp = (near.get('call_premium') or 0) + (long_.get('call_premium') or 0)
    pp = (near.get('put_premium') or 0) + (long_.get('put_premium') or 0)
    calls = cp >= pp if (cp or pp) else cv >= pv
    side = 'call' if calls else 'put'
    sv, ov = (cv, pv) if calls else (pv, cv)
    a20 = f(a.get('Call avg20' if calls else 'Put avg20'))
    a10 = f(a.get('Call avg10' if calls else 'Put avg10'))
    base = a20 or a10
    mult = sv / base if base else None
    oi = r.get('call_oi' if calls else 'put_oi'); oi10 = f(c.get('coi10' if calls else 'poi10'))
    chg = r.get('pct_change'); chg5 = f(c.get('chg5')); rvol = f(c.get('rvol')); iv = f(c.get('Implied volatility'))
    exd, erd, dps = ymd(c.get('Ex-dividend date')), ymd(c.get('Earnings date')), f(c.get('dps'))
    near_share = (near.get('call_premium' if calls else 'put_premium') or 0) / ((cp if calls else pp) or 1)
    facts, catalysts, reads = [], [], []

    # totals vs normal
    facts.append(f"{num(cv)} calls vs {num(pv)} puts traded today; {money(cp)} of call premium vs {money(pp)} of puts." +
                 (f" {side.capitalize()} volume was {mult:.1f}x its 20-day average ({num(base)})." if mult else ''))
    if cp or pp:
        facts.append(f"{near_share*100:.0f}% of the {side} dollars were in contracts expiring within 7 days" +
                     (" (short-dated, so this is about the next few days)." if near_share >= 0.6 else
                      ", so most of the money went to later expiries." if near_share <= 0.3 else '.'))
    if px is not None:
        facts.append(f"Stock {money(px) if px < 1000 else f'${px:,.0f}'}"
                     f"{(', flat today' if abs(chg) < 0.05 else f', {chg:+.1f}% today') if chg is not None else ''}{f', {chg5*100:+.1f}% over 5 days' if chg5 is not None else ''}"
                     f"{f', share volume {rvol:.1f}x normal' if rvol else ''}{f', implied volatility {iv*100:.0f}%' if iv else ''}.")
    if oi and oi10:
        ch = (oi - oi10) / oi10 * 100
        facts.append(f"{side.capitalize()} open interest {num(oi)} vs a 10-day average of {num(oi10)} ({ch:+.0f}%)" +
                     (", so new positions have been building." if ch >= 15 else ", so positions are being closed out." if ch <= -15 else '.'))

    # catalysts
    exdays = bdays(today, exd) if exd else None
    erdays = bdays(today, erd) if erd else None
    div_eve = exd is not None and 0 <= exdays <= 1
    if exd and -1 <= exdays <= 5:
        when = 'today' if exdays == 0 else 'tomorrow' if exdays == 1 else 'yesterday' if exdays == -1 else f'in {exdays} trading days'
        catalysts.append(f"Ex-dividend {when} ({ddate(exd)}){f', ${dps/4:.2f} a share if paid quarterly' if dps else ''}.")
    if erd and 0 <= erdays <= 15:
        catalysts.append(f"Earnings {'today' if erdays == 0 else f'in {erdays} trading days'} ({ddate(erd)}).")
    elif erd and -3 <= erdays < 0:
        catalysts.append(f"Earnings were just reported ({ddate(erd)}).")
    if chg is not None and abs(chg) >= 3:
        catalysts.append(f"Big price move today ({chg:+.1f}%), which usually pulls in option traders.")
    if chg5 is not None and abs(chg5) >= 0.08:
        catalysts.append(f"The stock {'fell' if chg5 < 0 else 'rose'} {abs(chg5)*100:.1f}% over the last 5 days, so traders may be {'hedging or betting on more downside' if chg5 < 0 else 'chasing the rally or hedging gains'}.")
    if not catalysts:
        catalysts.append("No dividend or earnings date in the next couple of weeks, and no big price move today."
                         + (f" Next earnings {ddate(erd)}." if erd and erdays and erdays > 0 else ''))

    deep = deep_read(sym, px, side, c)
    small = sv + ov < 500
    if small:
        reads.append(f"Very few contracts traded ({num(sv+ov)} in all), so a handful of trades set this ratio. Treat it as noise, not a signal.")
    if deep:
        e0, (ev, eprem) = deep['exps'][0]
        if len(deep['exps']) == 1:
            facts.append(f"I broke down the {ddate(dt.date.fromisoformat(e0))} expiry strike by strike: {num(ev)} {side}s.")
        else:
            facts.append(f"I broke down {num(deep['total'])} {side}s across {len(deep['exps'])} expiries strike by strike; the busiest was {ddate(dt.date.fromisoformat(e0))} with {num(ev)}.")
        di, ot = deep['deepitm'] / deep['total'], deep['otm'] / deep['total']
        if div_eve and calls and di >= 0.4:
            reads.append(f"About {di*100:.0f}% of the calls were deep in the money with the stock going ex-dividend {('tomorrow' if exdays == 1 else 'today')}. "
                         "That is the usual sign of dividend trades: deep in-the-money calls act like stock, and traders trade them to collect the "
                         "dividend from holders who don't exercise in time. Not a bullish bet.")
        elif di >= 0.5:
            reads.append(f"About {di*100:.0f}% of the {side}s were deep in the money. Those behave like {'owning' if calls else 'shorting'} the stock, "
                         "so this looks more like stock replacement, a spread or a roll than a fresh directional bet.")
        elif ot >= 0.5:
            bias = ('bullish bets on a move up' if calls else 'protection or bearish bets on a drop')
            reads.append(f"About {ot*100:.0f}% of the {side}s were out of the money, the cheap contracts that pay off only on a move. That reads as {bias}"
                         + (f", likely aimed at the {ddate(erd)} earnings." if erd and erdays is not None and 0 <= erdays <= 15 else '.'))
        else:
            reads.append(f"The {side}s were spread near the stock price, a mix of in and out of the money, so no single clear purpose.")
        if deep['newpos']:
            reads.append(f"At {', '.join(f'{x['strike']:g}' for x in deep['newpos'][:3])}, volume beat open interest, so these look like new positions, not closing trades.")
        elif deep['top']:
            reads.append("At the busiest strikes volume stayed below open interest, so a good part of it may be closing or rolling existing positions.")
    elif not small:
        if div_eve and calls and near_share >= 0.5:
            reads.append("Short-dated call money right before the ex-dividend date fits the usual dividend trade (deep in-the-money calls "
                         "traded to capture the dividend). That is not a bullish bet. Strike detail wasn't pulled for this stock, so this is a likely cause, not a confirmed one.")
        elif erd and erdays is not None and 0 <= erdays <= 15:
            reads.append(f"Most likely positioning for earnings on {ddate(erd)}." +
                         (" Calls lead, so traders lean toward a beat or a move up." if calls else " Puts lead, so traders are hedging or bracing for a drop."))
        elif chg is not None and abs(chg) >= 3:
            reads.append(("Calls following a jump" if chg > 0 and calls else "Puts following a drop" if chg < 0 and not calls else
                          "Options against today's move") + ": traders are reacting to the move rather than to a scheduled event.")
        elif mult and mult >= 2:
            reads.append(f"{side.capitalize()} volume is well above normal with no scheduled event, which can mean a large trader positioning or news that isn't in this data.")
        elif mult and mult < 1:
            reads.append(f"{side.capitalize()} volume is actually below its normal level. The stock is on the list because the other side was even quieter, not because {side}s are elevated.")
        else:
            reads.append(f"{side.capitalize()}s are moderately above normal with no clear trigger in this data, so this reads as routine positioning.")
    headline = reads[0].split('. ')[0].rstrip('.') + '.' if reads else ''
    gaps = []
    if not deep: gaps.append("Strike-by-strike detail is pulled only for the busiest stocks each day; this one is based on totals, dates and the price move.")
    gaps.append("News isn't checked automatically, so a headline could also explain it.")
    return dict(symbol=sym, side=side, headline=headline, facts=facts, catalysts=catalysts, reads=reads,
                table=deep['table'] if deep else None, gaps=gaps, tabs=sorted(tabs[sym]), as_of=day)

if cmd == 'tickers':
    print(json.dumps(sorted(tabs)))
elif cmd == 'pick':
    print(json.dumps(pick()))
elif cmd == 'plan':
    # picked stocks + 3 expiries to pull (next 2 Fridays after DAY, and the monthly 3rd Friday at least 14 days out)
    fri = [today + dt.timedelta(days=(4 - today.weekday()) % 7 or 7)]
    if today.weekday() == 3: fri = [today + dt.timedelta(days=1)]
    fri.append(fri[0] + dt.timedelta(days=7))
    m = today + dt.timedelta(days=14)
    while True:
        d1 = dt.date(m.year, m.month, 1); third = d1 + dt.timedelta(days=(4 - d1.weekday()) % 7 + 14)
        if third >= today + dt.timedelta(days=14): break
        m = (d1 + dt.timedelta(days=32)).replace(day=1)
    exps = ','.join(sorted({d.isoformat() for d in fri + [third]}))
    for s, side in pick().items():
        px = latest_row(s).get('last') or f(ctx.get(s, {}).get('Last'))
        print(s, side, px, exps)
else:
    out = {s: analyze(s) for s in sorted(tabs)}
    os.makedirs(f'{REPO}/logs/options/analysis', exist_ok=True)
    json.dump(dict(day=day, built=time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime()), tickers=out),
              open(f'{REPO}/logs/options/analysis/{day}.json', 'w'), indent=1)
    print('analysis', len(out), 'tickers,', sum(1 for v in out.values() if v['table']), 'with strike detail')
    if 'write' in sys.argv:
        subprocess.run(['git', '-C', REPO, 'add', f'logs/options/analysis/{day}.json'], check=True)
        if subprocess.run(['git', '-C', REPO, 'diff', '--cached', '--quiet']).returncode:
            subprocess.run(['git', '-C', REPO, 'commit', '-qm', f'Options analysis (info icons) {day}'], check=True)
            for i in range(4):
                if subprocess.run(['git', '-C', REPO, 'pull', '-q', '--rebase']).returncode == 0 and \
                   subprocess.run(['git', '-C', REPO, 'push', '-q']).returncode == 0:
                    print('pushed'); break
                time.sleep(2 ** (i + 1))
