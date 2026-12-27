"""lift.py S addr... : a shorter listing. U.xx is a field of a soldier's record, G.xx a global, f_xx a routine."""
import sys;sys.path.insert(0,sys.argv[1])
from graph import *
NAMES={0x3c8d1c:'rand',0x69b10:'rnd',0x3809b0:'speed',0xc4c60:'move',0xc5270:'oneautomove',0xdaa0:'log',0x12b9b0:'name',0x1e0bb0:'assert_ok'}
LO,HI=0x9ac0380,0x9ac0380+0x108
def short(a,b):
    out=[];L=show(a,b);T={int(l.split('  ')[0],16) for l in L}
    goto={int(m[1],16) for l in L if(m:=R.search(r'  j\w+ 0x(\w+)',l))}
    for l in L:
        ad,rest=l.split('  ',1);m=rest.split(' ')[0]
        if m in('nop','push','pop') or R.match(r'(add|sub) rsp',rest) or R.search(r', \[rip - .*\] ; 0x0$',rest):
            if int(ad,16) not in goto:continue
        def f(m):
            v=int(m[1],16);return f'U.{v-LO:x}' if LO<=v<HI else f'G.{v:x}' if v>0x440000 else m[0]
        if ' ; 0x' in rest:
            x,n=rest.split(' ; ',1);v=int(n.split(' ')[0],16)
            rest=R.sub(r'\[rip [+-] 0x\w+\]',(f'[U.{v-LO:x}]' if LO<=v<HI else f'[G.{v:x}]'),x)+(' '+n.split(' ',1)[1] if ' ' in n else '')
        else:rest=R.sub(r'\b0x([0-9a-f]{6,8})\b',f,rest) if not m.startswith('j') and m!='call' else rest
        if m=='call' and (k:=R.search(r'call 0x(\w+)$',rest)):rest='call '+NAMES.get(int(k[1],16),'f_'+k[1])
        rest=rest.replace('dword ptr ','d').replace('qword ptr ','q').replace('word ptr ','w').replace('byte ptr ','b').replace('movabs','mov')
        out.append((f'L{ad}: ' if int(ad,16) in goto else '  ')+(R.sub(r' 0x(\w+)$',r' L\1',rest) if m.startswith('j') else rest))
    return out
if __name__=='__main__':
    for q in sys.argv[2:]:
        a,b=whole(int(q,16));print('=====',about(a));print('\n'.join(short(a,b)))
        print('callers:',sorted({about(c)[:90] for c in calls(a)}))
