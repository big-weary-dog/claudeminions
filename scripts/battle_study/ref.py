import sys,pickle,time;S=sys.argv[1];sys.path[:0]=[S,'.']
from collections import Counter;import numpy as np
from concurrent.futures import ProcessPoolExecutor
from pforge.lab import referee as R
from pforge.players import film as F
def one(a):
    n,i,b=a;t=time.time();x=F._Film(b)
    if len({s['side'] for s in x.squads})<2:return n,i,'one side',{},{},0,0,0
    try:f=x.run()
    except Exception as e:
        import traceback;return n,i,traceback.format_exc()[-700:],{},{},0,0,0
    dt=time.time()-t;tw=x.walked
    return n,i,None,dict(R.judge(f)),{**dict(tw.missed),'odd':R.oddities(f)},sum(sum(m['strikes'].values()) for m in x.moments),len(tw.falls),dt
def load(names):
    out=[]
    for n in names:
        d=pickle.load(open(f'{S}/{n}.pkl','rb'))
        bs=[b for *_,x in d[1] for b in x] if isinstance(d,tuple) else [getattr(r,'battle',r) for r in d]
        out+=[(n,i,b) for i,b in enumerate(bs) if b.certain and b.lines]
    return out
if __name__=='__main__':
    todo=load(sys.argv[2].split(','));bad,miss,odd=Counter(),Counter(),Counter();blows=deaths=0;worst=[];err=0;tm=[]
    todo.sort(key=lambda q:-len(q[2].lines))
    with ProcessPoolExecutor(6) as p:
        for n,i,e,b,m,s,d,dt in p.map(one,todo):
            if e:
                err+=1
                if err<3:print(n,i,e)
                continue
            if b:print('breach',n,i,b)
            bad.update(b);odd.update(m.pop('odd'));miss.update(m);blows+=s;deaths+=d;tm.append(dt);worst.append((sum(m.values()),s,d,n,i,m))
    print(len(todo),'fights',err,'skipped; blows',blows,'deaths',deaths,'secs median/max',round(float(np.median(tm)),1),round(max(tm),1))
    print('ODD',dict(odd));print('BREACHES',dict(bad));print('MISSED',dict(miss),'=',round(100*miss['blow without a meeting']/blows,1),'% of blows')
    for w in sorted(worst,key=lambda w:-w[0])[:8]:print(w)
