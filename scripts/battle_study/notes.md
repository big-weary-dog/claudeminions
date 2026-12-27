Tools: lift.py S addr.. (readable listing), rd.sh, graph.py. Read-only on Dominions6.exe build 27060954. Records at 0x9ac0380 size 0x108.
U.20 squad? U.24 target unit U.28 (>=0: not acting; mounted/carried?) U.82 hp U.84 province U.a0 player U.ac.. U.b0 action timer(w) U.b8 fatigue U.cf order code U.d0 facing U.da "is following a path" U.e4 target squad U.ec x U.f0 y. Grid 0x131d46a4 int[x][250][10]. field size G.13473cd4 x G.13473cd6.
rand = MSVC LCG; rnd(n)=f_69640 ; checksum = rnd(10000)+sum of fields (0xad380).
tick G.56ff95c; round = tick/7500; moment = 1000 ticks. Scan: attacker(447e3b9c?) y asc, x asc, slot asc -> f_d09b0(u,dt); then the other side y asc, x DESC.
steer oneautomove(u,tx,ty): sx,sy signs; slant only if |dy|>|dx|/3 ; try (sx,sy|0),(sx,sy),(sx,0),(0,sy),(sx,-sy); straight: (sx,rnd3-1); 10%: random; then path f_b9c20, U.da=1; blocked: random
  exception: order 2/12 class 9 first 10 rounds, order 0xf first 5 rounds: only straight ahead while |dx|>2 -> (sx,0)
move: cost max(10,10000/speed), slant *1.5; swap place with own men (trample) etc; no move if timer>0 or fatigue>=100
advclose: rounds 0-3 straight ahead until 3/4 of the field, then towards nearest
!! command line option --vcrdebug sets G.63206f4: logs '  batcrc <checksum> (<tick>)' before and '    batcrc <checksum>' after EVERY soldier action.
RNG (not msvc): table int[500] at 0x435bf0; state idx G.4d8d080 (<500), rot G.4d8e438 (<30), key G.4d8e43c. v=table[idx]; r=((v<<(30-rot))|(v>>rot))^key (32bit); idx++; idx==500 -> idx=0, rot++; rot==30 -> key+=0x1021.. ; rnd(n)=r % n (check). 0x69b80 = the same without advancing (peek), used in the checksum: rnd(10000).
srand(n)=0x695f0: key=n, idx=(n&511)%500, rot=(n>>10)&15. rnd: idx wraps->rot++, rot==30->rot=0,key+=0x1021. rnd(n)=r%n.
0x1470e1: srand(seed) before the battle (createvcr ... seedN in the log). 0xb6a7c: srand(r12) at the end of loadbatmap.
Decoded in vd.pkl[0]: militia speed 12 steps every 840 ticks (833 rounded up to the 10-tick clock), delta = cost + dx + dy; right side -1. Commander idle 1500.
Deltas with other junk = rnd was called, so the peek part changed.
dobatl 0xc39b0: 69c80 saves the dice, scenery drawn, 69ce0 restores them; deploybfterrain 'rand' = rnd(10000) from the stream of srand(seed). Starting timers at c4239..c424b, one rnd per unit; 0xc43aa another rnd. dice.py = the dice.
VERIFIED: dice.py reproduces the printed 'rand' in 63/63 battles (16-31 draws after srand(seed)). Starting timer of unit u = max(own, rnd(1000)), one draw per unit in number order (skips dead/other provinces). Clock step 10 ticks: acts at 10*ceil(timer/10).
Starting timer: commanders own rnd(1000); a squad shares ONE rnd(1000) (max with own). So a squad acts on the same tick, in scan order. Seen: Warden 909+1, Giant 769-1, Crosswielder 1666-1. delta in the log = cost + dx + dy EXACTLY (no dice used while marching).
Order 12/2 -> c17f0: every man runs oneautomove by himself towards the target UNIT's square (U.24), else a man of the target squad (f_b3330). c6cd0 is only for flyers.
acts.py parses actions: (tick, before, after, lines between). NEXT: exact stepper, compare predicted delta with each logged action; judge verdict: line-up real, melee/routs makeshift.
CORRECTION: the DEFENDERS (447e3ba0) act first, x ascending (their front first); then the attackers, x descending. Starting delays: dice stream not located (other rolls between), read them from the log instead.
step.py = exact stepper: 288/291 actions right in vd.pkl[2]. more.py stages 25 logged fights (--vcrdebug).
