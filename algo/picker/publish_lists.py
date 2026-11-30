#!/usr/bin/env python3
"""Copy picker/lists.json to the website repo as logs/lists/<day>.json, rebuild the index, commit and push.
Never blocks trading: errors go to D/errors.csv."""
import json, os, subprocess
from datetime import datetime
HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.dirname(HERE); REPO = '/home/claude/myagent_v3'
def git(*a): return subprocess.run(['git', '-C', REPO] + list(a), capture_output=True, text=True)
try:
    L = json.load(open(os.path.join(HERE, 'lists.json')))
    out = dict(day=L['day'], built_at=L['built_at'], lists={})
    for key, label in (('sp201_300', 'S&P 201-300'), ('ndx100', 'Nasdaq 100'), ('sp100', 'S&P 100')):
        x = L.get(key)
        if not x: continue
        out['lists'][label] = dict(data_through=x['data_through'], stocks_ranked=x['stocks_ranked'],
                                   top10=[dict(rank=i + 1, symbol=s, **x['detail'][s]) for i, s in enumerate(x['list'])])
    r = git('pull', '-q', 'origin', 'main')
    if r.returncode: raise RuntimeError('pull: ' + r.stderr.strip())
    os.makedirs(os.path.join(REPO, 'logs', 'lists'), exist_ok=True)
    json.dump(out, open(os.path.join(REPO, 'logs', 'lists', L['day'] + '.json'), 'w'), indent=1)
    subprocess.run(['python3', 'scripts/build_index.py'], cwd=REPO, capture_output=True)
    git('add', 'logs'); git('commit', '-qm', 'Top 10 lists for %s' % L['day'])
    r = git('push', '-q', 'origin', 'main')
    if r.returncode:
        git('pull', '--rebase', '-q', 'origin', 'main'); r = git('push', '-q', 'origin', 'main')
        if r.returncode: raise RuntimeError('push: ' + r.stderr.strip())
    print('lists published')
except Exception as e:
    open(os.path.join(D, 'errors.csv'), 'a').write('%s,lists website: %s\n' % (datetime.utcnow().isoformat(timespec='seconds'), str(e).replace(',', ';')))
    print('lists publish FAILED:', e)
