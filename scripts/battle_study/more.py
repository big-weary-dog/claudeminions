"more staged fights with every action logged: python more.py S name seed"
import sys,random,pickle,tempfile;S=sys.argv[1];sys.path[:0]=['.']
from pathlib import Path
import pforge.players.match as mm
from pforge.players.staged import *
real=mm.game.run_game
mm.game.run_game=lambda a,folder,timeout:real((['--vcrdebug']+a) if '--host' in a else a,folder,timeout)
R=random.Random(int(sys.argv[3]));K=[(65,12),(3790,14),(209,8),(437,7),(845,5),(769,6)]
def side():
    out=[];ys=R.sample([-12,-7,-2,3,8,12],R.randint(1,3))
    for k,y in zip(R.sample(K,len(ys)),ys):out.append(Squad(k[0],k[1],R.choice(['box','line','skirmish','double line']),R.randint(-5,8),y,R.choice(['attack','attack','hold and attack']),'closest'))
    return out
fs=[Fight(side(),side(),bless=R.randint(0,4)) for _ in range(int(sys.argv[4]) if len(sys.argv)>4 else 25)]
rs=Stage(Path('out/Forge_Test'),Path(tempfile.mkdtemp(prefix='more_',dir=S))).fight(fs)
pickle.dump(rs,open(f'{S}/{sys.argv[2]}.pkl','wb'));print(len(rs),'fights',sum(len(r.squares) for r in rs),'squares',sum(len(r.battle.lines) for r in rs),'lines')
