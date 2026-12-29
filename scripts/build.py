"""Rebuild data/draft.json: NFL draft order if eliminated teams played for picks.

For every season this works out, per non-playoff team:
  * the day it was eliminated under the NFL's real tiebreakers ("official"),
  * the day it was eliminated on win percentage alone ("record"),
  * every late-season game with its result and the opponent's final record,
so the page can re-rank the draft under several versions of the rule.

Data: nflverse (games + draft picks). Usage: python scripts/build.py
"""
import io, json, random, sys, urllib.request
from collections import defaultdict
from itertools import permutations
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd, highspy
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tiebreak import DIV, T2D, Season

BASE = "https://github.com/nflverse/nflverse-data/releases/download/"
PFR={'GNB':'GB','KAN':'KC','LAR':'LA','LVR':'LV','NOR':'NO','NWE':'NE','SDG':'LAC','SFO':'SF','STL':'LA','TAM':'TB','OAK':'LV'}
def fetch(path):
    with urllib.request.urlopen(BASE + path) as r:
        return pd.read_csv(io.BytesIO(r.read()), low_memory=False)
def disp(t,s):
    if t=='LAC' and s<=2016: return 'SD'
    if t=='LV' and s<=2019: return 'OAK'
    if t=='LA' and s<=2015: return 'STL'
    if t=='LA': return 'LAR'
    return t

# ---------- elimination ----------
NS=600
def model(T,played,remaining,nwc,route,strict):
    """Feasibility model: T wins out; can T reach the field on win pct?
    strict=True: every team that matters must finish strictly below T (no tiebreaker needed)."""
    conf=T2D[T][:3]; cteams=[t for t in T2D if T2D[t][:3]==conf and t!=T]
    W=defaultdict(float); G=defaultdict(int)
    for h,a,r in played:
        G[h]+=1;G[a]+=1
        if r>0:W[h]+=1
        elif r<0:W[a]+=1
        else:W[h]+=.5;W[a]+=.5
    h_=highspy.Highs(); h_.silent()
    expr={t:0 for t in cteams}; xs=[]; free=[]
    for (h,a) in remaining:
        G[h]+=1;G[a]+=1
        if h==T or a==T: W[T]+=1; continue
        x=h_.addBinary(); y=h_.addBinary(); z=h_.addBinary(); h_.addConstr(x+y+z==1); xs.append((h,a,x,y,z))
        if h in expr: expr[h]=expr[h]+x+.5*z
        if a in expr: expr[a]=expr[a]+y+.5*z
    pT=W[T]/G[T]; over={}; below={}
    for t in cteams:
        over[t]=h_.addBinary()   # 1 if t may finish ahead of (strict: level with or ahead of) T
        h_.addConstr(expr[t]+W[t] <= pT*G[t] + (-1e-4 if strict else 1e-6) + 30*over[t])
        below[t]=h_.addBinary()  # 1 only if t finishes strictly below T (used to steer samples)
        h_.addConstr(expr[t]+W[t] <= pT*G[t] - 1e-4 + 30*(1-below[t]))
    if route=='div':
        for t in cteams:
            if T2D[t]==T2D[T]: h_.addConstr(over[t]<=0)
    else:
        es=[]
        for d,ts in DIV.items():
            if d[:3]!=conf: continue
            e=h_.addVariable(lb=0,ub=4); es.append(e)
            h_.addConstr(e>=sum(over[t] for t in ts if t!=T)-1)
        h_.addConstr(sum(es)<=nwc-1)
    return h_,xs,free,below
def feasible(*a):
    h_=model(*a)[0]; h_.run()
    return h_.getModelStatus()==highspy.HighsModelStatus.kOptimal
def on_record(T,pl,rm,nwc,strict=False):
    return feasible(T,pl,rm,nwc,'div',strict) or feasible(T,pl,rm,nwc,'wc',strict)
def witness(T,pl,rm,nwc,rng):
    """Search for a full set of results in which T makes the field under the real tiebreakers."""
    conf=T2D[T][:3]; routes=[r for r in ('div','wc') if feasible(T,pl,rm,nwc,r,False)]
    ms={r:model(T,pl,rm,nwc,r,False) for r in routes}
    tgames=[(h,a,1 if h==T else -1) for h,a in rm if T in (h,a)]
    beat=defaultdict(lambda:defaultdict(int))
    for h,a,r in pl+tgames:
        if r>0: beat[h][a]+=1
        elif r<0: beat[a][h]+=1
    mates=[t for t in DIV[T2D[T]] if t!=T]; others=[t for t in T2D if T2D[t][:3]==conf and t!=T]
    for i in range(NS):
        h_,xs,free,below=ms[routes[i%len(routes)]]
        # steer each sample: random team strengths, plus help T's (and hurt one rival's) strength of victory
        j=i//len(routes)
        if j<len(others)*3:   # first a clean head-to-head strength-of-victory push against each rival in turn
            rv=others[j%len(others)]; al,be,nz,bs=((5,5),(5,0),(0,5))[j//len(others)]+(0,0)
        else:
            rv=rng.choice(mates) if rng.random()<.3 else rng.choice(others)
            al,be,nz,bs=rng.choice((0,3,5)),rng.choice((0,3,5)),rng.choice((0,.3,1)),rng.choice((0,1,10))
        c={t:nz*rng.uniform(-1,1)+al*beat[T][t]-be*beat[rv][t] for t in T2D}
        n=h_.getNumCol(); cost=np.zeros(n)
        for h,a,x,y,z in xs: cost[x.index]=c[h]-c[a]+rng.uniform(-.2,.2)*(nz>0); cost[z.index]=.5*(c[h]-c[a])-rng.choice((.3,3))  # a tie is the half-way result, mildly discouraged
        for b in below.values(): cost[b.index]=rng.uniform(0,4)*bs
        h_.changeColsCost(n,np.arange(n,dtype=np.int32),cost); h_.changeObjectiveSense(highspy.ObjSense.kMaximize); h_.run()
        v=h_.getSolution().col_value
        sc=pl+tgames+[(h,a,1 if v[x.index]>.5 else -1 if v[y.index]>.5 else 0) for h,a,x,y,z in xs]
        if T in Season(sc).field(conf,nwc,prefer=T): return True
    return False

# ---------- one season ----------
def run(season):
    g=G_[G_.season==season]; rng=random.Random(season)
    reg=g[(g.game_type=='REG')&g.result.notna()].sort_values(['gameday','gametime'])
    post=g[g.game_type!='REG']; playoff=set(post.home_team)|set(post.away_team)
    nwc=2 if season<2020 else 3
    dates=sorted(reg.gameday.unique())
    games=[(r.home_team,r.away_team,int((r.result>0)-(r.result<0)),r.gameday,int(r.week)) for r in reg.itertuples()]
    wk={d:w for h,a,r,d,w in games}
    split=lambda k:([(h,a,r) for h,a,r,d,w in games if d<=dates[k]],[(h,a) for h,a,r,d,w in games if d>dates[k]])
    S=Season([(h,a,r) for h,a,r,d,w in games])
    # real draft order: playoff exit round, then record, then strength of schedule
    rnd={'WC':1,'DIV':2,'CON':3,'SB':4}; ex={}
    for r in post.itertuples():
        loser=r.away_team if r.result>0 else r.home_team
        ex[loser]=rnd[r.game_type]
        if r.game_type=='SB': ex[r.home_team if r.result>0 else r.away_team]=5
    key=lambda t:(ex.get(t,0),round(S.pct[t],6),round(S.sos(t,None),6))
    actual=sorted(T2D,key=key)
    # exact ties were settled by further tiebreakers or a coin flip; take the order the real first round shows
    i=0
    while i<len(actual):
        j=i
        while j+1<len(actual) and key(actual[j+1])==key(actual[i]): j+=1
        if j>i:
            grp=actual[i:j+1]; real=[PICKER.get((season+1,n+1)) for n in range(i,j+1)]
            actual[i:j+1]=list(max(permutations(grp),key=lambda q:sum(a==b for a,b in zip(q,real))))
        i=j+1
    teams=[]
    for slot,T in enumerate(actual,1):
        if T in playoff: continue
        lo,hi=0,len(dates)-1
        if on_record(T,*split(hi),nwc): kB=None; k=hi          # level on record to the end: out on a tiebreaker at most
        else:
            while lo<hi:
                m=(lo+hi)//2
                if not on_record(T,*split(m),nwc): hi=m
                else: lo=m+1
            kB=lo; k=kB-1
        # walk back from the record-only date while the tiebreakers already rule T out
        while k>=0:
            pl,rm=split(k)
            if on_record(T,pl,rm,nwc,strict=True) or witness(T,pl,rm,nwc,rng): break
            k-=1
        kE=k+1 if k+1<len(dates) else None
        dR=None if kB is None else dates[kB]; dE=None if kE is None else dates[kE]
        first=min(x for x in (dE,dR,'9999') if x)
        w,l,t=(sum(1 for o,p in S.g[T] if p==v) for v in (1,0,.5))
        gl=[]
        for h,a,r,d,wkk in games:
            if T in (h,a) and (wkk>=11 or d>first):
                rr=r if h==T else -r; o=a if h==T else h
                gl.append([wkk,d,3 if rr>0 else 1 if rr==0 else 0,round(S.pct[o],3),disp(o,season)])
        teams.append(dict(team=disp(T,season),rec=f"{w}-{l}"+(f"-{t}" if t else ''),actual=slot,
            elim=dE,elimWeek=wk.get(dE),elimRec=dR,elimRecWeek=wk.get(dR),games=gl))
    owner={i+1:t for i,t in enumerate(actual)}
    picks=[]
    for n in range(1,len(teams)+1):
        p=PK[(season+1,n)]
        picks.append(dict(player=p[0],pos=p[1],college=p[2],pickedBy=disp(p[3],season),
                          tradedFrom=None if p[3]==owner[n] else disp(owner[n],season)))
    print(season,'done',flush=True)
    return dict(draft=season+1,season=season,teams=teams,picks=picks)

if __name__=='__main__':
    G_=fetch("schedules/games.csv")
    picks=fetch("draft_picks/draft_picks.csv"); picks=picks[picks["round"]==1]
    for c in ['home_team','away_team']: G_[c]=G_[c].replace({'OAK':'LV','SD':'LAC','STL':'LA'})
    PICKER={(r.season,r.pick):PFR.get(r.team,r.team) for r in picks.itertuples()}
    PK={(r.season,r.pick):(r.pfr_player_name,r.position,r.college,PFR.get(r.team,r.team)) for r in picks.itertuples()}
    LAST=int(picks.season.max())-1            # last season whose draft has happened
    seasons=list(range(LAST,LAST-15,-1))      # 15 drafts
    with Pool() as p: out=p.map(run,seasons,chunksize=1)
    dest=Path(__file__).resolve().parent.parent/'data'/'draft.json'
    dest.write_text(json.dumps(out,separators=(',',':'))+'\n')
    print('wrote',dest)
