"""The game's dice in battles, copied from its table."""
import sys,struct
from pathlib import Path
_s=Path(__file__).parent
sys.path.insert(0,str(_s))
try:TABLE=struct.unpack('<500I',(_s/'dice.bin').read_bytes())
except OSError:
    from pe import B,off
    (_s/'dice.bin').write_bytes(B[off(0x435bf0):off(0x435bf0)+2000]);TABLE=struct.unpack('<500I',(_s/'dice.bin').read_bytes())
M=0xffffffff
class Dice:
    def __init__(s,seed):s.key=seed&M;s.i=(seed&511)%500;s.rot=(seed>>10)&15;s.n=0
    def raw(s):
        v=TABLE[s.i];return (((v<<((30-s.rot)&31))&M)|(v>>s.rot))^s.key
    def peek(s,n):return s.raw()%n if n>1 else 0
    def __call__(s,n):
        if n<=1:return 0
        r=s.raw();s.i+=1;s.n+=1
        if s.i==500:
            s.i=0;s.rot+=1
            if s.rot==30:s.rot=0;s.key=(s.key+0x1021)&M
        return r%n
