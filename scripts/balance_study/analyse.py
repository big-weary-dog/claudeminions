"""The registered analysis. Written and hashed before any game was played."""
import sys,json; sys.path.insert(0,sys.argv[1]+"/code")
from pathlib import Path
import numpy as np
from scipy import stats
PERMS=20000
def centre(v): v=np.asarray(v,float); return v-v.mean()
def corr(x,y): d=np.sqrt((x@x)*(y@y)); return float(x@y/d) if d>0 else 0.0
class Data:
    """X[world][predictor] and y[world], centred per world: starts only compete within their map."""
    def __init__(s,X,y,names): s.X=[np.array([centre(v) for v in x]) for x in X]; s.y=[centre(v) for v in y]; s.names=names
    def take(s,i): d=Data.__new__(Data); d.X=[s.X[k] for k in i]; d.y=[s.y[k] for k in i]; d.names=s.names; return d
    def flat(s): return np.concatenate(s.X,1),np.concatenate(s.y)
def rs(Xf,yf): return np.array([corr(x,yf) for x in Xf])
def shuffled(y,rng): return np.concatenate([rng.permutation(v) for v in y])
def boot(x,y,rng,n=4000):
    out=[]
    for _ in range(n):
        i=rng.integers(0,len(x),len(x)); out.append(corr(np.concatenate([x[k] for k in i]),np.concatenate([y[k] for k in i])))
    return [round(float(v),2) for v in np.percentile(out,[2.5,97.5])]
def single(d,p,rng):
    """Two-sided permutation test of one predictor, shuffling results among the starts of each world."""
    X,y=d.flat(); r=corr(X[p],y); null=np.array([corr(X[p],shuffled(d.y,rng)) for _ in range(PERMS)])
    return {"r":round(r,3),"ci":boot([x[p] for x in d.X],d.y,rng),"p":float((1+(abs(null)>=abs(r)-1e-12).sum())/(1+PERMS))}
def family(d,rng):
    """Every predictor, corrected for trying them all (largest |r| under shuffling)."""
    X,y=d.flat(); r=rs(X,y); S=np.sqrt((X*X).sum(1)); Xn=X/np.where(S>0,S,1)[:,None]
    top=np.empty(PERMS); each=np.zeros(len(r))
    for k in range(PERMS):
        v=shuffled(d.y,rng); q=abs(Xn@v/np.sqrt(v@v)); top[k]=q.max(); each+=q>=abs(r)-1e-12
    return {n:{"r":round(float(r[i]),3),"p":float((1+each[i])/(1+PERMS)),"p_corrected":float((1+(top>=abs(r[i])-1e-12).sum())/(1+PERMS))} for i,n in enumerate(d.names)}
def ridge(d,lam):
    X,y=d.flat(); s=X.std(1); s[s==0]=1; Z=X/s[:,None]; return np.linalg.solve(Z@Z.T+lam*Z.shape[1]*np.eye(len(s)),Z@y)/s
def fit(d):
    """Learn from one half only: the best single predictor, and a ridge blend with strength chosen leaving worlds out."""
    X,y=d.flat(); r=rs(X,y); b=int(abs(r).argmax()); best=(np.inf,1.0)
    for lam in (.03,.1,.3,1,3,10):
        e=0
        for k in range(len(d.y)): w=ridge(d.take([j for j in range(len(d.y)) if j!=k]),lam); e+=((d.y[k]-w@d.X[k])**2).sum()
        best=min(best,(e,lam))
    return b,float(np.sign(r[b])),ridge(d,best[1]),best[1]
def held_out(d,A,B,rng):
    b,sign,w,lam=fit(d.take(A)); t=d.take(B); out={"picked":d.names[b],"direction":sign,"ridge strength":lam,"blend":{n:round(float(v),4) for n,v in zip(d.names,w)}}
    for name,f in (("best single",[sign*x[b] for x in t.X]),("blend",[w@x for x in t.X])):
        xf,yf=np.concatenate(f),np.concatenate(t.y); r=corr(xf,yf); null=np.array([corr(xf,shuffled(t.y,rng)) for _ in range(PERMS)])
        p=float((1+(null>=r-1e-12).sum())/(1+PERMS)); out[name]={"r":round(r,3),"ci":boot(f,t.y,rng),"p_one_sided":p,"holds":p<.025}
    return out
def spread(worlds):
    """worlds: list of (Y games x starts, nations games x starts). Start-effect variance beyond noise."""
    ss=df=sse=dfe=0; per=[]
    for Y,N in worlds:
        n=Y.shape[1]; e=Y.mean(0); ne={q:Y[N==q].mean() for q in np.unique(N)}; res=Y-e-np.vectorize(ne.get)(N)
        ss+=len(Y)*(e**2).sum(); df+=n-1; sse+=(res**2).sum(); dfe+=(len(Y)-2)*(n-1); per.append((n,len(Y),e))
    noise=sse/dfe; F=(ss/df)/noise; g=sum(n*(n-1) for n,_,_ in per)/df; lo,hi=(max(0,(F/stats.f.ppf(q,df,dfe)-1)*noise/g)**.5 for q in (.975,.025))
    return {"noise sd per game":round(noise**.5,1),"observed spread of effects":round((ss/df/g)**.5,1),"spread expected from noise alone":round((noise/g)**.5,1),
            "true start sd":round(max(0,(F-1)*noise/g)**.5,1),"ci":[round(lo,1),round(hi,1)],"F":round(F,2),"df":[df,dfe],"p":float(stats.f.sf(F,df,dfe))}
def twins(worlds,pairs):
    """Identical starts: any difference inside a pair is noise. Checks that our noise figure is honest."""
    q=m=sse=dfe=0
    for (Y,N),P in zip(worlds,pairs):
        n=Y.shape[1]; e=Y.mean(0); ne={k:Y[N==k].mean() for k in np.unique(N)}; res=Y-e-np.vectorize(ne.get)(N); sse+=(res**2).sum(); dfe+=(len(Y)-2)*(n-1)
        for a,b in P: q+=(e[a]-e[b])**2*len(Y)/2; m+=1
    F=q/m/(sse/dfe); return {"pairs":m,"ratio of twin differences to noise":round(F,2),"expected range":[round(float(stats.f.ppf(x,m,dfe)),2) for x in (.025,.975)],"p_two_sided":float(2*min(stats.f.sf(F,m,dfe),stats.f.cdf(F,m,dfe)))}
def load(B):
    from pforge.arena import GameLog
    from pforge.arena.tournament import score
    reg=json.loads((B/"registered.json").read_text()); W=[]
    for name in reg["worlds"]:
        w=json.loads((B/"worlds"/f"{name}.json").read_text()); L=[GameLog.from_dict(json.loads(f.read_text())) for f in sorted((B/"games").glob(f"{name}_*.json"))]
        if len(L)<w["players"]: print("LEFT OUT, incomplete:",name,len(L)); continue
        inc=np.array([score(g,"income") for g in L]); prov=np.array([score(g,"provinces") for g in L]); alive=np.array([[100.0*(g.series(n,"provinces")[-1]>0) for n in g.nations] for g in L])
        W.append({**w,"N":np.array([g.nations for g in L]),"strength":(inc+prov)/2,"income":inc,"provs":prov,"alive":alive})
    return reg,W
def main():
    B=Path(sys.argv[1]); reg,W=load(B); rng=np.random.default_rng(20261222); M=[w for w in W if w["part"]=="main"]; T=[w for w in W if w["part"]=="twin"]; names=list(M[0]["predictors"]); R={}
    D=lambda key: Data([[w["predictors"][k] for k in names] for w in M],[w[key].mean(0) for w in M],names)
    d=D("strength"); A=[i for i,w in enumerate(M) if w["seed"]%2]; H=[i for i,w in enumerate(M) if w["seed"]%2==0]
    R["worlds"]={"main":len(M),"twin":len(T),"starts":sum(w["players"] for w in M),"games":sum(len(w["N"]) for w in W)}
    R["TEST 1 our score, all worlds"]=single(d,names.index("standing"),rng); R["TEST 2 learned on half, checked on the other"]=held_out(d,A,H,rng)
    R["TEST 3 spread of starts, ordinary maps"]=spread([(w["strength"],w["N"]) for w in M]); R["TEST 3 twins"]=twins([(w["strength"],w["N"]) for w in T],[w["pairs"] for w in T]) if T else None
    R["all predictors, corrected"]=family(d,rng)
    for k in ("income","provs","alive"): R[f"secondary: {k}"]={n:v["r"] for n,v in family(D(k),rng).items()}; R[f"secondary: our score vs {k}"]=single(D(k),names.index("standing"),rng)
    e=[float(np.var(w["strength"].mean(0),ddof=1)) for w in M]; s=stats.spearmanr([w["balance"] for w in M],e); R["secondary: map balance score vs unevenness"]={"rank r":round(float(s[0]),2),"p":round(float(s[1]),3),"scores":[min(w["balance"] for w in M),max(w["balance"] for w in M)]}
    (B/"results.json").write_text(json.dumps(R,indent=1)); print(json.dumps(R,indent=1))
if __name__=="__main__": main()
