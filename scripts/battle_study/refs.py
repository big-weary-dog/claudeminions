"""refs.py S addr.. : every instruction that touches a global (any operand position)"""
import sys;sys.path.insert(0,sys.argv[1])
from lift import *
for q in sys.argv[2:]:
    t=int(q,16);seen={}
    for extra in(0,1,2,4):                       # an immediate may follow the displacement
        for i in np.flatnonzero(tgt==t-extra):
            r=int(i)+T[2];k=fn(r)
            if not k[0]<=r<k[1]:continue
            for l in show(*k):
                ad=int(l.split('  ')[0],16)
                if ad<r<ad+12 and f'; {t:#x}' in l:seen[ad]=l
    print('==',q);[print(l[:110],'   in',about(a)[:110]) for a,l in sorted(seen.items())]
