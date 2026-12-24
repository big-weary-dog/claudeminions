import sys;S=sys.argv[1];sys.argv=[sys.argv[0],S];sys.path[:0]=[S,'.']
from step import *
def run(name,until):
    tot=Counter();why=Counter();ex={};steps=[];miss=[]
    for n,r in enumerate(pickle.load(open(f'{S}/{name}.pkl','rb'))):
        try:g,b,log,F,cost,st=follow(r.battle,until=until)
        except Exception as e:print(n,type(e).__name__,e);continue
        k=sum(1 for q,s in enumerate(F.f.squads) if not s['chief'] and not s['guard'] and q not in {q for q in range(len(F.f.squads)) if F.f.squads[q]['title'] in st})
        tot['right']+=g;tot['wrong']+=b;tot['unassigned']+=sum(1 for l in log if l[2]=='someone else');tot['squads without a start']+=k
        first=next((l for l in log if l[2]!='someone else'),None)
        steps.append((n,g,b,first))
        for l in log:
            if l[2]!='someone else':w=l[2] if l[2]!='expected' else 'expected other';why[w]+=1;ex.setdefault(w,[]).append((n,)+l)
    return tot,why,ex,steps
if __name__=='__main__':
    import os
    name,until=os.environ.get('N','m1'),int(os.environ.get('T','8000'))
    tot,why,ex,steps=run(name,until);print(dict(tot),dict(why))
    for s in steps:print(str(s)[:210])
