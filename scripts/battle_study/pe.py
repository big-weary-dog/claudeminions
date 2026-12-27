import sys,struct,re;sys.path.insert(0,'.')
import numpy as np
from pforge.dominions import find_install
B=find_install().exe.read_bytes()
pe=struct.unpack_from('<I',B,60)[0];n=struct.unpack_from('<H',B,pe+6)[0];opt=struct.unpack_from('<H',B,pe+20)[0]
SEC=[(B[o:o+8].rstrip(b'\0').decode(),)+struct.unpack_from('<IIII',B,o+8) for o in(pe+24+opt+40*i for i in range(n))]
def rva(off):
    for nm,vs,va,rs,ro in SEC:
        if ro<=off<ro+rs:return off-ro+va
def off(r):
    for nm,vs,va,rs,ro in SEC:
        if va<=r<va+rs:return r-va+ro
T=next(s for s in SEC if s[0]=='.text');A=np.frombuffer(B,np.uint8)
code=A[T[4]:T[4]+T[3]].astype(np.int64)
rel=code[:-3]|code[1:-2]<<8|code[2:-1]<<16|code[3:]<<24;rel=np.where(rel>=1<<31,rel-(1<<32),rel)
tgt=rel+np.arange(len(rel))+T[2]+4        # the address a 4-byte relative operand ending an instruction points at
def xref(r):return [int(i)+T[2] for i in np.flatnonzero(tgt==r)]
