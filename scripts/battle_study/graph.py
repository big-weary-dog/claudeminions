import sys;sys.path.insert(0,sys.argv[1])
from readcode import *
import re as R
U={struct.unpack_from('<I',B,P[4]+i)[0]:struct.unpack_from('<III',B,P[4]+i) for i in range(0,P[1],12)}
def root(a):
    while True:
        o=off(U[a][2]);v=B[o]>>3
        if not v&4:return a
        n=B[o+2];a=struct.unpack_from('<I',B,o+4+2*(n+(n&1)))[0]
E={}
for a,b in F:
    q=root(a);lo,hi=E.get(q,(a,b));E[q]=(min(lo,a),max(hi,b))
def whole(r):return E[root(fn(r)[0])]
C={}
def calls(t):
    if t not in C:C[t]=[x-5 for x in xref(t) for x in[x+4] if B[off(x-5)] in(0xe8,0xe9)] if False else [i-1 for i in xrefraw(t) if B[off(i-1)] in(0xe8,0xe9)]
    return C[t]
def xrefraw(t):return [int(i)+T[2] for i in np.flatnonzero(tgt==t)]
def strings(a,b):return [m[1] for l in show(a,b) if(m:=R.search(r"; 0x\w+ ('.*'|\".*\")$",l))]
def about(r):
    a,b=whole(r);return f'{a:#x}-{b:#x} ({b-a}) '+' '.join(s[:40] for s in strings(a,b)[:5])
if __name__=='__main__':
    a,b=whole(0xc4f6f);print('MOVE',about(a));print('\n'.join(show(a,0xc4f04)))
    print('CALLERS');[print(' ',hex(c),about(c)) for c in calls(a)]
    for t in(0x3809b0,0xd8b80,0xae0d0,0xae0f0,0xbcf60,0xcf270,0x69b10,0x222a20):print(hex(t),about(t),'callers',len(calls(t)))
