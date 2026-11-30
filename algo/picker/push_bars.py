"""Merge every 5-min bar the bot has downloaded (picker/bars, bars/, dry_*/bars) into GitHub repo
myagent_v3 data/bars_5min (CRLF, append newer rows only), then commit + push.
Usage: python3 push_bars.py        -> dry check;  python3 push_bars.py write -> write, commit, push."""
import os,sys,glob,collections
D='/mnt/project-files/T-V3-investing-com'; REPO='/home/claude/myagent_v3'; R=REPO+'/data/bars_5min/'
WRITE=len(sys.argv)>1
def rd(f):
    L=open(f).read().strip().splitlines(); out={}
    for l in L[1:]:
        l=l.strip()
        p=l.split(','); 
        if len(p)<6: continue
        out[p[0]]=p[1:6]+[p[6] if len(p)>6 else 'reg']
    return out
syms=set(os.path.basename(f)[:-4] for f in glob.glob(D+'/picker/bars/*.csv'))
for d in [D+'/bars',D+'/dry_sp/bars',D+'/dry_ndx/bars']: syms|=set(os.listdir(d))
stats=collections.Counter(); newsyms=[]; partial=[]; days=collections.Counter()
for s in sorted(syms):
    new={}
    for d in [D+'/bars',D+'/dry_sp/bars',D+'/dry_ndx/bars']:
        for f in sorted(glob.glob(f'{d}/{s}/*.csv')): new.update(rd(f))
    pf=f'{D}/picker/bars/{s}.csv'
    if os.path.exists(pf): new.update(rd(pf))   # picker wins on overlap
    rf=R+s+'.csv'; old=rd(rf) if os.path.exists(rf) else {}
    if not old: newsyms.append(s)
    last=max(old) if old else ''
    add={k:v for k,v in new.items() if k>last}
    if not add: continue
    byday=collections.Counter(k[:10] for k,v in add.items() if v[5]=='reg')
    for dy,n in byday.items():
        days[dy]+=1
        if n!=78: partial.append((s,dy,n))
    stats['symbols']+=1; stats['rows']+=len(add)
    if WRITE:
        allr={**old,**add}
        with open(rf,'w') as fh:
            fh.write('begins_at_utc,open,high,low,close,volume,session\r\n')
            for k in sorted(allr): fh.write(','.join([k]+allr[k])+'\r\n')
print(stats); print('new symbols',len(newsyms)); print('days',sorted(days.items())); print('partial days',partial[:20],len(partial))

if WRITE and stats['rows']:
    import subprocess, datetime
    def g(*a): return subprocess.run(['git','-C',REPO,*a],capture_output=True,text=True)
    g('add','data/bars_5min')
    msg=f"Add 5-min bars ({stats['symbols']} stocks, {stats['rows']} rows) {datetime.date.today()}"
    print(g('commit','-qm',msg+"\n\nCo-Authored-By: Claude <noreply@anthropic.com>").stdout)
    for i in range(4):
        r=g('push','-q','origin','main')
        if r.returncode==0: print('pushed'); break
        g('pull','-q','--rebase','origin','main')
    else: print('PUSH FAILED', r.stderr[-300:])
