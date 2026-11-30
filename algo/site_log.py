#!/usr/bin/env python3
"""Append one pass to myagent_v3 logs and push (live_step_prompt step 10).
Usage: site_log.py "H:MM" START_HH:MM:SS "note line" ["note line" ...]   (calls from TV calls at/after START)"""
import json, os, subprocess, sys, math
from datetime import datetime
from zoneinfo import ZoneInfo
SD = os.path.dirname(os.path.abspath(__file__)); REPO = '/home/claude/myagent_v3'
D = os.path.abspath(os.environ.get('TV3_HOME') or SD)  # profile folder (dry_sp / dry_ndx) or the main folder
TAG = os.environ.get('TV3_TAG', '')  # e.g. 'S&P 201-300' -> heading 'Live, 9:05 CT (dry run, S&P 201-300)'
label, start, notes = sys.argv[1], sys.argv[2], sys.argv[3:]
mode = json.load(open(os.path.join(D, 'config.json'))).get('mode')
st = json.load(open(os.path.join(D, 'state.json')))
pnl = round(st.get('realized') or 0, 2)
rows, prev = [], None
for ln in subprocess.run(['python3', os.path.join(SD, 'tv3_live.py'), 'calls'], capture_output=True, text=True).stdout.splitlines():
    p = ln.split(None, 4)
    if len(p) < 4 or p[0] < start: continue
    t = p[0].lstrip('0'); name = p[1]; note = p[4] if len(p) > 4 else ''
    gap = '—' if prev is None else p[3].rstrip('s')
    rows.append('%s\t%s%s\t%s' % (t, name, ' (%s)' % note if note else '', gap)); prev = 1
head = 'Live, %s CT' % label + (' (dry run%s)' % (', ' + TAG if TAG else '') if mode != 'live' else (' (%s)' % TAG if TAG else ''))
# 2026-11-17 fix: buy/sell lines come from state.json, so a pass that bought or sold always says so
# (hand-written notes could lag one pass and say "holding X" after X was sold).
_h, _m = map(int, label.split(':')); _h += 12 if _h < 8 else 0
slot = '%s %d:%02d' % (datetime.now(ZoneInfo('America/Chicago')).strftime('%m-%d'), _h, _m)
today = slot[:5]
ev = []
for tr in st.get('trades') or []:
    if tr.get('buy_time') == slot:
        ev.append('Bought %s: %g at $%.2f.' % (tr['symbol'], tr['qty'], tr['buy_price']))
    if tr.get('sell_time') == slot:
        ev.append('Sold %s: %g at $%.2f (%s), %s$%.2f.' % (tr['symbol'], tr['qty'], tr['sell_price'], tr.get('sold_by') or 'sell',
                  '-' if tr['pnl'] < 0 else '+', abs(tr['pnl'])))
for sym, pos in sorted((st.get('positions') or {}).items()):
    if pos.get('bought') == slot:
        ev.append('Bought %s: %g at $%.2f, stop $%.2f.' % (sym, pos['qty'], pos['price'], math.floor(float(pos.get('stop') or 0) * 100 + 1e-6) / 100))
held = sorted((st.get('positions') or {}).keys())
traded = any(str(tr.get('buy_time', '')).startswith(today) for tr in st.get('trades') or []) or held
status = ('holding ' + ', '.join(held)) if held else ('flat' if traded else 'no trades')
generic = lambda n: n.strip().lower() in ('flat', 'no trades', 'dry pass, no new signal') or n.strip().lower().startswith('holding ')
notes = ev + [status] + [n for n in notes if not generic(n)]
body = ([ 'Dry run: no real orders.'] if mode != 'live' else []) + notes
# Current price of each held stock (last 5-minute close), user request 2026-11-02.
import csv, math
from datetime import timedelta
day = datetime.now(ZoneInfo('America/Chicago')).strftime('%Y-%m-%d')
for sym, pos in sorted((st.get('positions') or {}).items()):
    try:
        last = list(csv.DictReader(open(os.path.join(D, 'bars', sym, day + '.csv'))))[-1]
        px, qty, buy = float(last['close']), float(pos['qty']), float(pos['price'])
        t = datetime.fromisoformat(last['begins_at'].replace('Z', '+00:00')).astimezone(ZoneInfo('America/Chicago')) + timedelta(minutes=5)
        upl = (px - buy) * qty
        body.append('Price now: %s $%.2f at %s CT (bought %g at $%.2f, stop $%.2f, open %s$%.2f).' % (
            sym, px, t.strftime('%-I:%M'), qty, buy, math.floor(float(pos.get('stop') or 0) * 100 + 1e-6) / 100, '-' if upl < 0 else '+', abs(upl)))
    except Exception as e:
        body.append('Price now: %s unavailable (%s).' % (sym, e))
pn = ('-$%.2f' % -pnl) if pnl < 0 else ('$%s' % (('%.2f' % pnl).rstrip('0').rstrip('.') if pnl else '0'))
text = '\n'.join([head, ''] + body + ['', 'Day P&L: %s realized.' % pn, '', 'Time (CT)\tCall\tSeconds since previous'] + rows) + '\n'
def git(*a): return subprocess.run(['git', '-C', REPO] + list(a), capture_output=True, text=True)
try:
    if not os.path.isdir(REPO):
        raise RuntimeError('repo folder missing')
    r = git('pull', '-q', 'origin', 'main')
    if r.returncode: raise RuntimeError('pull: ' + r.stderr.strip())
    f = os.path.join(REPO, 'logs', datetime.now(ZoneInfo('America/Chicago')).strftime('%Y-%m-%d') + '.txt')
    pre = '\n' if os.path.exists(f) and os.path.getsize(f) else ''
    open(f, 'a').write(pre + text)
    subprocess.run(['python3', 'scripts/build_index.py'], cwd=REPO, capture_output=True)
    git('add', 'logs'); git('commit', '-qm', 'Log update %s CT' % label)
    if os.path.exists(os.path.join(SD, 'SITE_HOLD')):  # 2026-11-06: hold pushes so a site deploy can finish
        print('website held (committed, not pushed)'); sys.exit(0)
    r = git('push', '-q', 'origin', 'main')
    if r.returncode:
        git('pull', '--rebase', '-q', 'origin', 'main'); r = git('push', '-q', 'origin', 'main')
        if r.returncode: raise RuntimeError('push: ' + r.stderr.strip())
    print('website ok')
except Exception as e:
    open(os.path.join(D, 'errors.csv'), 'a').write('%s,website: %s\n' % (datetime.utcnow().isoformat(timespec='seconds'), str(e).replace(',', ';')))
    print('website FAILED:', e)
