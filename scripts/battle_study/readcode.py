"""dis.py S addr|@string ... : print the function around an address, with strings and callees named. Reads the file only."""
import sys;sys.path.insert(0,sys.argv[1])
from pe import *
import bisect,capstone
from capstone import x86
P=next(s for s in SEC if s[0]=='.pdata');F=sorted({struct.unpack_from('<II',B,P[4]+i)for i in range(0,P[1],12)});F=[f for f in F if f[0]]
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64);md.detail=True
def fn(r):return F[bisect.bisect_right(F,(r,1<<40))-1]
def text(r):
    o=off(r)
    if o is None or o>=len(B):return None
    e=B.find(b'\0',o,o+200)
    if e-o<3:return None
    t=B[o:e]
    return t.decode('latin1') if all(32<=c<127 or c in(9,10) for c in t) else None
def show(a,b):
    out=[]
    for i in md.disasm(B[off(a):off(b)],a):
        note=''
        for op in i.operands:
            if op.type==x86.X86_OP_MEM and op.mem.base==x86.X86_REG_RIP:
                t=i.address+i.size+op.mem.disp;s=text(t);note=f' ; {t:#x}'+(f' {s!r}' if s else '')
        out.append(f'{i.address:x}  {i.mnemonic} {i.op_str}{note}')
    return out
if __name__=='__main__':
    for q in sys.argv[2:]:
        rs=[int(q,16)] if not q.startswith('@') else [x for m in re.finditer(re.escape(q[1:].encode()),B) if rva(m.start()) for x in xref(rva(m.start()))]
        for r in rs:
            a,b=fn(r);print(f'== {q} {r:#x} in {a:#x}-{b:#x} ({b-a} bytes)');print('\n'.join(show(a,b)))
