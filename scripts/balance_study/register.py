import sys,json,hashlib,time; from pathlib import Path
B=Path(sys.argv[1]); h=lambda p: hashlib.sha256(p.read_bytes()).hexdigest(); W={}
assert not (B/"registered.json").exists() and not (B/"games").exists()
for f in sorted((B/"worlds").glob("*.json")):
    w=json.loads(f.read_text()); n=w["players"]
    if w["part"]=="twin":
        w["pairs"]=[[k,k+n//2] for k in range(n//2)]; gap=max(abs(v[a]-v[b])/max(1e-9,abs(v[a])) for key,v in w["predictors"].items() for a,b in w["pairs"])
        print(f.stem,"largest twin difference in any predictor",f"{gap:.1%}",max(w["predictors"],key=lambda k:max(abs(w["predictors"][k][a]-w["predictors"][k][b])/max(1e-9,abs(w["predictors"][k][a])) for a,b in w["pairs"]))); f.write_text(json.dumps(w))
    assert set(w["kinds"])=={"land"} and not w["hard"],(f.stem,w["kinds"],w["hard"]); W[f.stem]=h(f)
print(len(W),"worlds",sum(json.loads((B/"worlds"/f"{k}.json").read_text())["players"] for k in W),"games")
(B/"registered.json").write_text(json.dumps({"when":time.strftime("%Y-%m-%d %H:%M:%S"),"plan":h(B/"PLAN.md"),"analysis":h(B/"analyse.py"),"runner":h(B/"play.py"),"worlds":W},indent=1)); print("REGISTRATION",h(B/"registered.json"))
