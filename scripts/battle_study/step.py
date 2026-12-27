"""Follow a battle action by action with the game's own rules, and check each against the logged change."""
import sys,re,pickle;S=sys.argv[1];sys.path[:0]=[S,'.']
import numpy as np
from collections import defaultdict,Counter
from acts import acts,seed
from dice import Dice
from pforge.players.film import _Film
SG=lambda v:(v>0)-(v<0)
GO=re.compile(r'putgrouporder (\d+) (-?\d+) (-?\d+) (-?\d+)')
def steer(x,y,tx,ty,free):
    dx,dy=tx-x,ty-y;sx,sy=SG(dx),SG(dy);first=(sx,sy if abs(dy)>abs(dx)//3 else 0)
    for d in dict.fromkeys([first,(sx,sy),(sx,0),(0,sy),(sx,-sy)] if sx and sy else [first,(sx,sy)]):
        if d!=(0,0) and free(x+d[0],y+d[1]):return d
class Field:
    """Who stands where, in the order the game keeps them in each square."""
    def __init__(o,f):
        run=f.run();o.f=f;feet=f.feet[0] if hasattr(f,'feet') else None
        o.at={};o.sq=defaultdict(list);o.squad={};o.side={};o.size={}
        from pforge.players.film import _size
        num={};mem=defaultdict(list)
        for i,(q,_) in enumerate(f.men):mem[q].append(i)
        for q,sd in enumerate(f.squads):
            n=sd['number']
            ns=[c.unit.number for c in f.b.leaders if -c.number-1==n] if n<0 else sorted(u.number for u in f.b.units if u.squad==n) if n else []
            num.update(zip(mem[q],ns))
        o.num=num
        cnt=Counter()
        for i,(q,k) in enumerate(f.men):
            sd=f.squads[q];x,y=map(int,np.floor(feet[i]));o.at[i]=(x,y);o.sq[x,y].append(i);o.squad[i]=q;o.side[i]=sd['side']
            o.size[i]=_size(f.kinds()[k] if not callable(getattr(f,'kinds')) and 0 else 0) if False else 0
        kind={u.number:u.kind for u in f.b.units};o.kind={i:kind.get(num.get(i),0) for i in o.at}
        o.size={i:_size(k) if k else 3 for i,k in o.kind.items()}
    def free(o,i):
        def ok(x,y):
            if not(0<=x<100 and 0<=y<50):return False
            m=o.sq[x,y]
            return all(o.side[j]==o.side[i] for j in m) and sum(o.size[j] for j in m if o.size[i]<=o.size[j]+2)+o.size[i]<=10
        return ok
    def move(o,i,d):
        x,y=o.at[i];o.sq[x,y].remove(i);o.at[i]=(x+d[0],y+d[1]);o.sq[o.at[i]].append(i)
    def order(o,who):
        a=[i for i in who if o.side[i]=='attacker'];b=[i for i in who if o.side[i]!='attacker']
        k=lambda i:(o.at[i][1],-o.at[i][0] if o.side[i]=='attacker' else o.at[i][0],o.sq[o.at[i]].index(i))
        return sorted(b,key=k)+sorted(a,key=k)
up=lambda v:10*-(-v//10)
def delays(f,F,A,sd):
    """each squad's first action, read from the log: that many equal changes at one tick, towards its foe"""
    from pforge.players import gamedata
    c=Counter((t,z-a) for t,a,z,m in A if t<=1000);out={}
    size=Counter(F.squad.values())
    for q in sorted(size,key=lambda q:-size[q]):
        sd=f.squads[q];sg=1 if sd['side']=='attacker' else -1;hit=[]
        if sd['chief'] or not F.num.get(next(i for i in F.squad if F.squad[i]==q)):continue
        for (t,m),n in c.items():
            if n>=size[q] and (m==1000 and sd['told'] in(3,) or 400<m<4000 and (10000%(m-sg)<=(10000//max(1,m-sg)))and 10000//(10000//(m-sg))==m-sg):hit.append((abs(10000//(m-sg)-sd['speed']) if m!=1000 else 0,t,m))
        if hit:
            _,t,m=min(hit);out[q]=t;c[t,m]-=size[q]
    return out
def follow(b,show=0,until=None):
    f=_Film(b);F=Field(f);A=acts(b.lines);first=delays(f,F,A,0);due={}
    for i,q in F.squad.items():
        if q in first:due[i]=first[q]
    target={};byn={n:i for i,n in F.num.items()};order={}
    # orders in the log, each before the action that follows it
    at=[];t=0;k=0;cost={};good=bad=0;log=[]
    orders=[];pend=[]
    for l in b.lines:
        if m:=GO.match(l):pend.append(tuple(map(int,m.groups())))
        elif l.startswith('  batcrc'):orders.append(pend);pend=[]
    mine={}
    for ps in orders:
        for u,od,tu,ts in ps:
            if u in byn and tu in byn:target.setdefault(F.squad[byn[u]],byn[tu])
    for k,(t,a,z,mid) in enumerate(A):
        for u,od,tu,ts in orders[k]:
            if u in byn:
                q=F.squad[byn[u]];target[q]=byn.get(tu);order[q]=od
        if until and t>until:break
        if k and A[k-1][0]==t:pass
        else:todo=F.order([i for i,d in due.items() if d==t])
        if not todo:log.append((t,z-a,'someone else',mid[:1]));continue
        i=todo[0];q=F.squad[i];mark=z-a
        todo.pop(0);x,y=F.at[i]
        if mark==1000:due[i]=t+1000;good+=1;continue
        tg=target.get(q)
        if tg is None or len(mid) and not mid[0].startswith('  '):log.append((t,mark,'no rule yet',f.squads[q]['title'],order.get(q),mid[:1]));due[i]=t+1000;bad+=1;continue
        d=steer(x,y,*F.at[tg],F.free(i))
        if d is None:log.append((t,mark,'blocked',f.squads[q]['title'],(x,y)));due[i]=t+up(max(10,mark));bad+=1;continue
        c=cost.setdefault(F.kind[i],None)
        if c is None:c=cost[F.kind[i]]=mark-sum(d) if 0 in d else round((mark-sum(d))/1.5)
        want=(c if 0 in d else c*3//2)+sum(d)
        if want==mark:good+=1
        else:bad+=1;log.append((t,mark,'expected',want,f.squads[q]['title'],(x,y),d,'to',F.at[tg]))
        F.move(i,d);due[i]=t+up(mark-sum(d))
        mine[i]=(t,F.at[i])
    return good,bad,log,F,cost,{f.squads[q]['title']:t for q,t in first.items()}
if __name__=='__main__':
    rs=pickle.load(open(S+'/'+(sys.argv[2] if len(sys.argv)>2 else 'vd.pkl'),'rb'))
    tot=Counter()
    for r in rs:
        x=follow(r.battle,until=int(sys.argv[3]) if len(sys.argv)>3 else 12000)
        if x is None:print('no starting delays found',[ (n,f'{q}') for n,q in list(sorted((n,r.battle and 0) for n in [0]))]);continue
        g,bd,log,F,cost,n=x;tot['right']+=g;tot['wrong']+=bd;print('== right',g,'wrong',bd,'ways to place the dice',n,cost);print('\n'.join(map(str,log[:16])))
    print('ALL',dict(tot))
