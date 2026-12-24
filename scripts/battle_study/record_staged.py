import sys,re,pickle,tempfile,random,time;S=sys.argv[1];sys.path[:0]=['.',S]
from pathlib import Path;import numpy as np
from collections import Counter,defaultdict
import pforge.players.match as mm
from pforge.players.staged import *
from pforge.players.recorder import Recorder
real=mm.game.run_game;recs=[];VD='plain' not in sys.argv
def run(a,folder,timeout):
    if '--host' not in a:return real(a,folder,timeout)
    box=[]
    def w(pid):
        r=Recorder(pid);box.append(r);return r
    out=real((['--vcrdebug'] if VD else [])+a,folder,timeout,watch=w);recs.append((out.log,box[0].recording));return out
mm.game.run_game=run
SQ=re.compile(r"\(unr (\d+), hp (-?\d+), lnr (-?\d+) \[(\d+),(\d+)\]\)");BC=re.compile(r"  batcrc -?\d+ \((\d+)\)");CK=re.compile(r"Saving checksum \d+ .*ticks (\d+)")
def compare(log,rec):
    """every square the game printed itself, against what was read from memory at that tick"""
    c=Counter();ex=[]
    segs=[b for b in rec.battles if len(b)>20]
    paths=[]
    for b in segs:
        p=defaultdict(list)
        for t,u,v in b:
            for k,*row in zip(u.tolist(),*(v[n].tolist() for n in ('x','y','health','province'))):p[k].append((t,*row))
        paths.append(p)
    L=log.splitlines();T=[0]*len(L);tick=0
    if VD:
        for n,l in enumerate(L):
            if m:=BC.match(l):tick=int(m[1])
            T[n]=tick
    else:
        for n in range(len(L)-1,-1,-1):
            if m:=CK.match(L[n]):tick=int(m[1])
            T[n]=max(0,tick-1000)
    for n,l in enumerate(L):
        tick=T[n]
        for u,hp,lnr,x,y in SQ.findall(l):
            u,x,y,lnr=int(u),int(x),int(y),int(lnr);best=None
            for p in paths:
                h=[q for q in p.get(u,()) if q[0]<=tick+(0 if VD else 1000) and q[0]>=0]
                if h and any(q[4]==lnr for q in h):
                    near={tuple(q[1:3]) for q in h if q[0]>=tick}|{tuple(max((q for q in h if q[0]<=tick),key=lambda q:q[0],default=h[0])[1:3])};e=min(max(abs(a-x),abs(b-y)) for a,b in near);best=e if best is None else min(best,e)
            c['not seen' if best is None else 'exact' if best==0 else f'off by {min(best,3)}']+=1
            if best and len(ex)<6:ex.append((u,x,y,tick,best))
    j=Counter();far=[]
    for p in paths:
        for u,h in p.items():
            for a,b in zip(h,h[1:]):
                d=max(abs(a[1]-b[1]),abs(a[2]-b[2]))
                if a[0]==0:continue
                if d and a[1]>=0 and b[1]>=0 and a[4]==b[4]:
                    j['step' if d==1 else 'farther']+=1
                    if d>1:far.append((a[0],b[0],u,d))
    if far:print('   far',len(far),'in',len({(f[0],f[1]) for f in far}),far[:5])
    return c,j,ex
if __name__=='__main__':
    R=random.Random(int(sys.argv[2]));n=int(sys.argv[3]);K=[(65,12),(3790,14),(209,8),(437,7),(845,5),(769,6)]
    def side():
        ys=R.sample([-12,-7,-2,3,8,12],R.randint(1,3))
        return [Squad(k[0],k[1]*(4 if 'big' in sys.argv else 1),R.choice(['box','line','skirmish','double line']),R.randint(-5,8),y,R.choice(['attack','attack','hold and attack']),'closest') for k,y in zip(R.sample(K,len(ys)),ys)]
    fs=[Fight(side(),side(),bless=R.randint(0,4)) for _ in range(n)];t=time.time()
    rs=Stage(Path('out/Forge_Test'),Path(tempfile.mkdtemp(prefix='rec_',dir=S))).fight(fs)
    print(len(rs),'fights',round(time.time()-t),'s')
    tot,J=Counter(),Counter();G=[]
    for log,r in recs:
        if 'realbatmelee' not in log:continue
        c,j,ex=compare(log,r);tot+=c;J+=j;G+=[max(0,y[0]-x[0]) for b in r.battles for x,y in zip(b,b[1:]) if y[0]>0];print('hosting: looks',r.looks,'longest ms',round(r.longest*1000,1),'secs',round(r.seconds,1),'battles',len(r.battles),'err',r.error,dict(c),dict(j),ex[:4])
    print('ALL squares the game logged:',dict(tot),'| moves seen:',dict(J))
    print('ticks between looks 50/95/99',np.percentile(G,[50,95,99]))
    pickle.dump((rs,recs),open(f'{S}/rec2_{sys.argv[2]}.pkl','wb'))
