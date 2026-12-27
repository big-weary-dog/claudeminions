import sys; sys.path.insert(0,sys.argv[1]); import analyse as an, numpy as np
an.PERMS=300; rng=np.random.default_rng(5)
def world(n,sd,rho,x): 
    t=sd*(rho*x[0]+np.sqrt(1-rho**2)*rng.normal(size=n)); N=np.array([[(r+c)%n for c in range(n)] for r in range(n)]); q=rng.normal(size=n)*25
    Y=t+q[N]+rng.normal(size=(n,n))*36; return Y-Y.mean(1,keepdims=True),N
for sd,rho in ((0,0),(18,0),(18,.7)):
    hit=[0,0,0]; est=[]; tw=0
    for _ in range(60):
        X=[rng.normal(size=(13,n)) for n in [4,5,6]*10]; W=[world(x.shape[1],sd,rho,x) for x in X]; d=an.Data(X,[y.mean(0) for y,_ in W],[str(i) for i in range(13)])
        hit[0]+=an.single(d,0,rng)["p"]<.05; h=an.held_out(d,range(0,30,2),range(1,30,2),rng); hit[1]+=h["best single"]["holds"]; hit[2]+=h["blend"]["holds"]; s=an.spread(W); est.append(s["true start sd"])
        tw+=an.twins([world(4,0,0,rng.normal(size=(13,4))) for _ in range(5)],[[(0,2),(1,3)]]*5)["p_two_sided"]<.05
    print("true sd",sd,"rho",rho,"| test1, best single, blend hits:",[round(h/60,2) for h in hit],"| mean estimated sd",round(float(np.mean(est)),1),"| twin false alarms",round(tw/60,2),flush=True)
