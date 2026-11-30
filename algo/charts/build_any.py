"""Build data.json for one day's trade charts.
python3 build_any.py DAY PREV out.json   e.g. 2026-11-04 2026-11-03
Profiles: sp/ndx -> folder (root D for live) found from the logs. Trades: from that folder's state.json when
state['day']==DAY, else rebuilt from the day's log (dry fills at the logged price). Bars: GitHub repo data/bars_5min."""
import sys, json, csv, os, tempfile, math
D='/mnt/project-files/T-V3-investing-com'; REPO='/home/claude/myagent_v3/data/bars_5min/'
sys.path.insert(0, D)
import trend_rule_v3 as R
DAY, PREV, OUT = sys.argv[1:4]
mmdd = DAY[5:]; logname = f'log_{mmdd}-{DAY[:4]}.csv'
TMP = tempfile.mkdtemp()
def bars_file(sym):
    p = f'{TMP}/{sym}.csv'
    if not os.path.exists(p):
        with open(REPO+sym+'.csv') as f, open(p,'w') as g:
            g.write('begins_at,open,high,low,close,volume\n')
            for l in f.read().splitlines()[1:]:
                x = l.strip().split(',')
                if x[0][:10] in (DAY, PREV) and (len(x)<7 or x[6]=='reg'): g.write(','.join(x[:6])+'\n')
    return p
def tmin(s): h,m = s.split(':'); return int(h)*60+int(m)
def profile(folder):
    """which list and mode a folder traded that day"""
    rows = list(csv.DictReader(open(f'{folder}/{logname}')))
    return rows
cands = {'root': D, 'dry_sp': D+'/dry_sp', 'dry_ndx': D+'/dry_ndx'}
import datetime as _dt
out = {'meta': {'day': DAY, 'prev_short': _dt.date.fromisoformat(PREV).strftime('%b ') + str(int(PREV[8:]))}}
# which folder held which list on DAY: live root on Nov 4 traded S&P, on Nov 3 Nasdaq
cfg_list = {'2026-11-03': 'ndx', '2026-11-04': 'sp'}
assign = {}
for name, folder in cands.items():
    if not os.path.exists(f'{folder}/{logname}'): continue
    if name == 'root':
        if DAY not in cfg_list: continue
        assign[cfg_list[DAY]] = (folder, 'live')
    else:
        k = 'sp' if name == 'dry_sp' else 'ndx'
        rows = list(csv.DictReader(open(f'{folder}/{logname}')))
        if k in assign or not any(r['action'] in ('buy','sell') for r in rows) and any('paused' in r['reason'] for r in rows[:1]): continue
        assign.setdefault(k, (folder, 'dry'))
for k, (folder, mode) in assign.items():
    logs = list(csv.DictReader(open(f'{folder}/{logname}')))
    logrows = {(r['symbol'], r['bar']): r for r in logs}
    st = json.load(open(f'{folder}/state.json'))
    trades = []
    if st.get('day') == DAY:
        for t in st['trades']:
            bt = t['buy_time'].split()[1]; bbar = R.hm(((tmin(bt)-5)//5)*5)
            sbar = None
            if t['sell_time']:
                s = tmin(t['sell_time'].split()[1])
                sbar = R.hm((s//5)*5) if 'stop' in t['sold_by'] and s % 5 else R.hm(((s-5)//5)*5)
            trades.append(dict(symbol=t['symbol'], buy_bar=bbar, buy_time=bt, buy_price=t['buy_price'], qty=t['qty'],
                               stop=round(t['position']['stop'],2), sell_bar=sbar,
                               sell_time=t['sell_time'].split()[1] if t['sell_time'] else None,
                               sell_price=t['sell_price'], pnl=t['pnl'], sold_by=t['sold_by']))
        for s,p in st['positions'].items():
            bt = p['bought'].split()[1]
            trades.append(dict(symbol=s, buy_bar=R.hm(((tmin(bt)-5)//5)*5), buy_time=bt, buy_price=p['price'], qty=p['qty'],
                               stop=round(p['stop'],2), sell_bar=None, sell_time=None, sell_price=None, pnl=None, sold_by='still held overnight'))
        realized = st['realized']
    else:
        openb = {}
        for r in logs:
            if r['action'] == 'buy':
                openb[r['symbol']] = dict(symbol=r['symbol'], buy_bar=r['bar'], buy_time=R.hm(tmin(r['bar'])+5), buy_price=float(r['price']),
                                          qty=float(r['qty']), stop=None, sell_bar=None, sell_time=None, sell_price=None, pnl=None, sold_by='still held overnight')
            elif r['action'] == 'sell' and r['symbol'] in openb:
                t = openb.pop(r['symbol']); sp = float(r['price'])
                t.update(sell_bar=r['bar'], sell_time=R.hm(tmin(r['bar'])+5), sell_price=sp, pnl=round(t['qty']*(sp-t['buy_price']),2), sold_by=r['reason'])
                trades.append(t)
        trades += list(openb.values())
        realized = round(sum(t['pnl'] for t in trades if t['pnl'] is not None), 2)
    charts = []
    for sym in sorted({t['symbol'] for t in trades}, key=lambda s: min(tmin(t['buy_bar']) for t in trades if t['symbol']==s)):
        ext = R.load_ext(bars_file(sym)); prev = ext.get(PREV, []); today = ext.get(DAY, [])
        opens = {r['begins_at']: float(r['open']) for r in csv.DictReader(open(bars_file(sym)))}
        d = R.build_day(prev, today, 'regular_hold'); k0 = d['k0']
        bars = [b for b in prev if R.OPEN_MIN <= R.minute(b['t']) < 900] + [b for b in today if R.OPEN_MIN <= R.minute(b['t']) < 900]
        rows = []; idx = {}
        f = lambda x: None if x is None else round(x, 4)
        for i in range(k0, len(bars)):
            b = bars[i]; lab = R.hm(R.minute(b['t'])); idx[lab] = i
            key = b['t'].astimezone(R.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            up, sc = R.score_bar(d['macd'][i], d['sig'][i], d['rsi'][i], d['pdi'][i], d['mdi'][i], d['adx'][i])
            lr = logrows.get((sym, lab))
            rows.append(dict(t=lab, o=opens.get(key, b['c']), h=b['h'], l=b['l'], c=b['c'], vwap=f(d['vwap'][i]),
                             macd=f(d['macd'][i]), sig=f(d['sig'][i]), hist=f(d['hist'][i]), adx=f(d['adx'][i]),
                             pdi=f(d['pdi'][i]), mdi=f(d['mdi'][i]), atr=f(d['atr'][i]), score=sc, up=up,
                             db=(round(d['db'][i][0],2) if i in d['db'] else None), why=(lr['reason'] if lr else None)))
        tl = []
        for t in trades:
            if t['symbol'] != sym: continue
            stops = []
            if t['buy_bar'] in idx:
                j = idx[t['buy_bar']]; gap = d['c'][j] - R.stop_price(d, j, 'regular_hold')
                st0 = math.floor((t['buy_price'] - gap)*100)/100; cur = st0; peak = t['buy_price']
                stops = [[t['buy_bar'], st0]]
                end = idx.get(t['sell_bar'], len(bars)-1)
                for i in range(j+1, end):
                    peak = max(peak, bars[i]['c'])
                    if peak >= t['buy_price']*1.01:
                        nw = math.floor((peak-gap)*100)/100
                        if nw > cur: cur = nw; stops.append([R.hm(R.minute(bars[i+1]['t'])), nw])
                if t['stop'] is None: t['stop'] = cur
                elif len(stops) == 1: stops = [[t['buy_bar'], t['stop']]]   # live order's own stop
                else: stops[-1][1] = t['stop']                                # end on the stop the order really had
            br = logrows.get((sym, t['buy_bar'])); sr = logrows.get((sym, t['sell_bar'])) if t['sell_bar'] else None
            tl.append({**{x:t[x] for x in ('buy_bar','buy_time','buy_price','qty','stop','sell_bar','sell_time','sell_price','pnl','sold_by')},
                       'peak': None, 'stops': stops, 'buy_why': br['reason'] if br else '', 'buy_score': br['score'] if br else '',
                       'sell_why': (sr['reason'] if sr and sr['action']=='sell' else t['sold_by'])})
        charts.append(dict(sym=sym, orh=round(d['orh'],4), orl=round(d['orl'],4), bars=rows, trades=tl))
    out[k] = dict(charts=charts, realized=realized, mode=mode)
json.dump(out, open(OUT,'w'))
for k,v in out.items():
    if k=='meta': continue
    print(k, v['mode'], v['realized'])
    for c in v['charts']:
        for t in c['trades']: print('  ',c['sym'],t['buy_bar'],t['buy_price'],t['stop'],t['sell_bar'],t['sell_price'],t['pnl'],'|',t['buy_why'][:35],'|',t['sell_why'][:40])
