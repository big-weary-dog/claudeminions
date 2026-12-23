"""Play the registered games: one Latin square per world, in random order. slots.txt sets how many at once (0-3)."""
import sys,json,random,threading,time,hashlib; sys.path.insert(0,sys.argv[1]+"/code")
from pathlib import Path
from pforge.arena.play import run_game,map_mark
from pforge.arena.tournament import latin_square
import pforge; B=Path(sys.argv[1]); assert str(B/"code") in str(Path(pforge.__file__))
TURNS,TRIES=25,3; G=B/"games"; G.mkdir(exist_ok=True)
reg=json.loads((B/"registered.json").read_text())
jobs=[]
for name,digest in reg["worlds"].items():
    raw=(B/"worlds"/f"{name}.json").read_bytes(); assert hashlib.sha256(raw).hexdigest()==digest,name
    w=json.loads(raw); assert map_mark(w["folder"])==w["map"],name
    jobs+=[(name,g,[w["nations"][k] for k in row],w["folder"]) for g,row in enumerate(latin_square(w["players"],random.Random(w["seed"])))]
random.Random(2026).shuffle(jobs)
lock=threading.Lock(); active=0; todo=[j for j in jobs if not (G/f"{j[0]}_{j[1]}.json").exists()]; fails=[]
def slots():
    try: return max(0,min(3,int((B/"slots.txt").read_text().strip())))
    except (OSError,ValueError): return 0
def play(job):
    global active
    name,g,row,folder=job; file=G/f"{name}_{g}.json"
    try:
        for k in range(TRIES):
            keep=B/"keep"/f"{name}_{g}_{k}"
            try:
                log=run_game(folder,row,TURNS,g,keep=None)
                why=log.stopped or ("" if len(log.turns)==TURNS else "short")
            except Exception as e: why,log=f"{type(e).__name__}: {e}",None
            if not why: file.write_text(json.dumps(log.to_dict())); break
            with lock:
                with open(B/"failures.jsonl","a") as f: f.write(json.dumps({"job":[name,g],"try":k,"turns":len(log.turns) if log else 0,"why":why[:400],"nations":row})+"\n")
        with lock: print(f"{len(list(G.glob('*.json')))} of {len(jobs)} {name}_{g} {'ok '+str(log.seconds)+' s' if not why else 'FAILED '+why[:100]}",flush=True)
    finally:
        with lock: active-=1
t0=time.time(); crew=[]
while todo:
    if (B/"stop").exists(): break
    with lock: free=slots()-active
    if free>0:
        with lock: active+=1
        t=threading.Thread(target=play,args=(todo.pop(0),)); t.start(); crew.append(t)
    else: time.sleep(1)
for t in crew: t.join()
print("PLAYED",round(time.time()-t0),"s",flush=True)
