import sys,pickle,random,time;S=sys.argv[1];sys.path[:0]=[S,'.']
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from pforge.players.battle import read_battles
def one(d):
    log=(d/'log.txt').read_text('utf8','replace')
    if 'realbatmelee' not in log:return []
    t=next(iter(sorted(d.glob('*.trn'))+sorted(d.glob('savedgames/*/*.trn'))),None)
    if not t:return []
    try:bs=read_battles(log,{},t.read_bytes(),{})
    except Exception as e:return []
    return [b for b in bs if b.certain and len(b.lines)>200]
if __name__=='__main__':
    c=[p.parent for g in('out/adventures/*/log.txt','out/headless/*/log.txt','out/*/log.txt') for p in Path('.').glob(g)]
    old=[p.parent for g in('*/log.txt','*/*/log.txt') for p in Path(S).glob(g) if not p.parts[-2].startswith(('more','ck','rig')) and p.stat().st_size>150000]
    random.Random(3).shuffle(old);c+=old[:120];t=time.time();out=[];seen=set()
    with ProcessPoolExecutor(4) as p:
        for bs in p.map(one,c):
            for b in bs:
                k=(b.province,len(b.lines),b.lines[5])
                if k not in seen:seen.add(k);out.append(b)
    print(len(c),'logs of',len(old),len(out),'battles; sizes',sorted(len(b.units) for b in out)[::max(1,len(out)//10)],round(time.time()-t))
    random.Random(5).shuffle(out);pickle.dump(out[:120],open(S+'/real.pkl','wb'))
