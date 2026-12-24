import re,sys
from dice import Dice
A=re.compile(r'  batcrc (-?\d+) \((\d+)\)');Z=re.compile(r'    batcrc (-?\d+)$')
def acts(lines):
    out=[];t=a=None;mid=[]
    for l in lines:
        if m:=A.match(l):a,t,mid=int(m[1]),int(m[2]),[]
        elif m:=Z.match(l):out.append((t,a,int(m[1]),mid));a=None
        elif a is not None and not l.startswith('hms'):mid.append(l)
    return out
def seed(lines):return int(next(m[1] for l in lines if(m:=re.search(r'createvcr .*seed(\d+)',l))))
