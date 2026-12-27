"""Build every world and its predictors from the frozen commit, before any game."""
import sys,json,time,shutil; sys.path.insert(0,sys.argv[1]+"/code")
from pathlib import Path
import numpy as np
from pforge.pipeline import forge
from pforge.core.config import MapConfig
from pforge.evaluate import evaluate, player_table
from pforge.evaluate.context import EvalContext
from pforge.evaluate.balance import rival_gaps, throne_distances
from pforge.dominions.writer import export
from pforge.arena.play import map_mark, pick_nations, home_kinds
B=Path(sys.argv[1]); OUT=B/"worlds"; OUT.mkdir(exist_ok=True)
import pforge; assert str(B/"code") in str(Path(pforge.__file__)), pforge.__file__
def predictors(w):
    c=EvalContext(w); t=player_table(c); n=len(c.players); d=c.dist[:,c.caps]
    x=lambda k:[p["relative"][k] for p in t]
    far=np.where(np.eye(n,dtype=bool),np.inf,d); edges=np.zeros(n); fronts=np.zeros(n); choke=np.zeros(n)
    for (a,b),e in c.frontiers.items():
        for k in (a,b): edges[k]+=len(e); fronts[k]+=len(e)>=2
    terr=c.share.sum(1); dd=np.where(np.isfinite(c.dist),c.dist,99)
    early=(np.clip(1.2-dd/5,0,1)*c.share)@c.worth
    P={"standing":[p["standing"] for p in t],"ring gold":x("ring gold"),"ring resources":x("ring resources"),
       "territory value":x("territory value"),"opening simulation":x("opening income"),"throne access":x("throne access"),
       "early room":(early/early.mean()).tolist(),"territory by travel time":(terr/terr.mean()).tolist(),
       "distance to nearest rival":far.min(1).tolist(),"mean distance to rivals":(np.where(np.eye(n,dtype=bool),0,d).sum(1)/(n-1)).tolist(),
       "rivals bordering":fronts.tolist(),"border length with rivals":edges.tolist(),"distance to nearest throne":throne_distances(c).min(1).tolist()}
    return {k:[round(float(v),5) for v in vs] for k,vs in P.items()}
jobs=[(1100+10*0+i,4,"main") for i in range(10)]+[(1200+i,5,"main") for i in range(10)]+[(1300+i,6,"main") for i in range(10)]
jobs+=[(1400+i,4,"twin") for i in range(5)]+[(1500+i,6,"twin") for i in range(3)]
for seed,n,part in jobs:
    f=OUT/f"{part}{seed}.json"
    if f.exists(): continue
    t=time.time(); cfg=MapConfig(seed=seed,players=n,**({"symmetry":"twin"} if part=="twin" else {}))
    w=forge(cfg); rep=evaluate(w); r=export(w,OUT/f"{part}{seed}_map",winter=False); kinds=home_kinds(w)
    P=predictors(w); assert [q for p,q in w.starts()]
    f.write_text(json.dumps({"seed":seed,"part":part,"players":n,"config":cfg.to_dict(),"won_seed":w.config.seed,"name":w.name,"folder":str(r.folder),"map":map_mark(r.folder),
        "kinds":kinds,"nations":pick_nations(kinds,seed),"balance":rep.balance,"hard":rep.hard_failures,"provinces":sum(len(p.provinces) for p in w.planes),"starts":w.starts(),"predictors":P}))
    print(part,seed,n,"s",round(time.time()-t),"balance",rep.balance,"provinces",sum(len(p.provinces) for p in w.planes),"MB",round(sum(x.stat().st_size for x in Path(r.folder).iterdir())/1e6),"standing",np.round(P["standing"],2).tolist(),"dist",np.round(P["mean distance to rivals"],1).tolist(),flush=True)
print("BUILT",flush=True)
