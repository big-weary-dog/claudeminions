import sys;S=sys.argv[1];sys.path[:0]=[S,'.']
from ref import *
def go(a):
    n,i,b=a;x=F._Film(b);x.run();out=[];seen=set()
    for t,man,X,Y in x.told:
        s=x.squads[x.men[man][0]]
        if (t,man) in seen or s['chief']:continue
        seen.add((t,man))
        if x.walked.falls.get(man,1e9)<t*1000:continue
        # soldiers of one squad look alike: nearest of the same squad and type stands for this one
        same=[k for k,m in enumerate(x.men) if m==x.men[man]]
        p=x.feet[t];out.append((t,np.hypot(*(p[man]-(X,Y))),min(np.hypot(*(p[k]-(X,Y))) for k in same)))
    return out
if __name__=='__main__':
    for n in sys.argv[2].split(','):
        with ProcessPoolExecutor(6) as p:A=np.array([q for v in p.map(go,load([n])) for q in v])
        print(n,len(A));
        for lo,hi in((0,8),(8,20),(20,30),(30,40),(40,60)):
            v=A[(A[:,0]>=lo)&(A[:,0]<hi)]
            if len(v):print('  moments',lo,hi,'n',len(v),'that man off: half within',round(float(np.median(v[:,1])),1),'80%',round(float(np.percentile(v[:,1],80)),1),'| someone of his squad stands there within',round(float(np.median(v[:,2])),1))
