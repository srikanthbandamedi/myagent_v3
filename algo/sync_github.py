#!/usr/bin/env python3
# Copies the bot code, configs, prompts, states and logs from this folder to myagent_v3/algo/ (account numbers masked, bars excluded).
# Then: cd /home/claude/myagent_v3 && git add algo && git commit -m "Sync algo" && git push
import os,shutil,sys
D='/mnt/project-files/T-V3-investing-com'; OUT='/home/claude/myagent_v3/algo'
SKIPD={'bars','backups','__pycache__','bars_5min','daily','deep'}
EXT={'.py','.sh','.txt','.md','.json','.html','.js','.css','.csv','.yml'}
MAX=2*1024*1024
n=0;big=[]
if os.path.isdir(OUT): shutil.rmtree(OUT)
for root,dirs,files in os.walk(D):
    dirs[:]=[d for d in dirs if d not in SKIPD and not d.startswith('bars')]
    for f in files:
        p=os.path.join(root,f); e=os.path.splitext(f)[1].lower()
        if e not in EXT and not f.endswith('.bak_wide'): continue
        if os.path.getsize(p)>MAX: big.append(p); continue
        rel=os.path.relpath(p,D); q=os.path.join(OUT,rel)
        os.makedirs(os.path.dirname(q),exist_ok=True)
        try: t=open(p,encoding='utf-8').read()
        except UnicodeDecodeError: shutil.copy2(p,q); n+=1; continue
        t=t.replace('<ACCOUNT_NUMBER>','<ACCOUNT_NUMBER>')
        open(q,'w',encoding='utf-8').write(t); n+=1
print('copied',n,'skipped big',len(big))
for b in big[:30]: print(' big',os.path.relpath(b,D),os.path.getsize(b)//1024,'KB')
