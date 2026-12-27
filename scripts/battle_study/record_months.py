import sys,shutil,tempfile,time,json;S=sys.argv[1];sys.path[:0]=['.']
from pathlib import Path;from pforge.players.match import *;from pforge.players.recorder import Recording;from pforge.adventure import fights;from pforge.players.film import film
from pforge.players.battle import read_battles
from pforge.players import battle
import re
SQ=re.compile(r"\(unr (\d+), hp (-?\d+), lnr (-?\d+) \[(\d+),(\d+)\]\)");CK=re.compile(r"Saving checksum \d+ .*ticks (\d+)")
from pforge.players.replay import _units
from collections import Counter
import pforge.players.match as mm
from contextlib import nullcontext
off='off' in sys.argv
if off:mm.watching=lambda seen:(lambda pid:nullcontext())
d=Path(tempfile.mkdtemp(prefix='look_' if not off else 'off_',dir=S))/'tale4';shutil.copytree('out/adventures/tale4',d);m=Match.open(d);tot=Counter();secs=[]
for _ in range(int(sys.argv[2])):
    h=m.host();secs.append(h.seconds)
    if off:continue
    for b in h.everywhere:
        tot['battles']+=1;tot['recorded']+=bool(b.recorded)
        if not b.recorded:print('  NOT RECORDED',h.turn,b.province,len(b.lines));continue
        U=_units(b.recorded,{b.attacker:'l',b.defender:'r'});fell={k for k,u in U.items() if u.fell is not None};T=[0]*len(b.lines);tick=0
        for tk,u,v in b.recorded:
            for k,x,hp in zip(u.tolist(),v['x'].tolist(),v['health'].tolist()):
                if k in fell and tk>U[k].fell and x>=0 and hp>0:tot['alive again rows']+=1
        for a in U.values():
            for p,q in zip(a.steps,a.steps[1:]):tot['step 1' if max(abs(p[1]-q[1]),abs(p[2]-q[2]))==1 else 'step 2-3' if max(abs(p[1]-q[1]),abs(p[2]-q[2]))<4 else 'far']+=1
        for i in range(len(b.lines)-1,-1,-1):
            if q:=CK.match(b.lines[i]):tick=int(q[1])
            T[i]=max(0,tick-1000)
        for l,t in zip(b.lines,T):
            for u,hp,lnr,X,Y in SQ.findall(l):
                if int(u) in U:
                    w=U[int(u)];s={w.at(t)}|{q[1:3] for q in w.steps if t<=q[0]<=t+1000};tot['square same' if (int(X),int(Y)) in s else 'square other']+=1
        if b.certain:
            f=film(b);
            if f:tot['blows']+=f['clues']['blows'];tot['blows lost']+=f['clues']['missed'].get('blow',0);tot['shots']+=f['clues']['shots'];tot['shots lost']+=f['clues']['missed'].get('shot',0);tot['fell']+=len(f['falls']);tot['log fell']+=sum(b.fallen().values());tot['films']+=1;tot['fell off by']+=abs(len(f['falls'])-sum(b.fallen().values()))
print('recorder','off' if off else 'on','secs',secs,dict(tot))
