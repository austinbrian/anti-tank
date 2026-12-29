"""Rebuild data/draft.json: NFL draft order if eliminated teams played for picks.

Rule: once a team is mathematically eliminated from the playoffs it earns
3 points per win and 1 per tie. Most points picks first; ties go to the team
with more post-elimination games, then to the worse record (then weaker schedule).

Data: nflverse (games + draft picks). Usage: python scripts/build.py
"""
import io, json, urllib.request
from itertools import permutations
from collections import defaultdict
from pathlib import Path
import pandas as pd, pulp

BASE = "https://github.com/nflverse/nflverse-data/releases/download/"
def fetch(path):
    with urllib.request.urlopen(BASE + path) as r:
        return pd.read_csv(io.BytesIO(r.read()), low_memory=False)
g = fetch("schedules/games.csv")
picks = fetch("draft_picks/draft_picks.csv")
picks = picks[picks["round"] == 1]
LAST = int(picks.season.max()) - 1          # last season whose draft has happened
FIRST = LAST - 14                           # 15 drafts
g = g[(g.season>=FIRST)&(g.season<=LAST)].copy()
PFR={'GNB':'GB','KAN':'KC','LAR':'LA','LVR':'LV','NOR':'NO','NWE':'NE','SDG':'LAC','SFO':'SF','STL':'LA','TAM':'TB','OAK':'LV'}
PICKER={(r.season,r.pick):PFR.get(r.team,r.team) for r in picks.itertuples()}
ren={'OAK':'LV','SD':'LAC','STL':'LA'}
for c in ['home_team','away_team']: g[c]=g[c].replace(ren)
DIV={'AFC East':['BUF','MIA','NE','NYJ'],'AFC North':['BAL','CIN','CLE','PIT'],'AFC South':['HOU','IND','JAX','TEN'],'AFC West':['DEN','KC','LV','LAC'],
'NFC East':['DAL','NYG','PHI','WAS'],'NFC North':['CHI','DET','GB','MIN'],'NFC South':['ATL','CAR','NO','TB'],'NFC West':['ARI','LA','SF','SEA']}
T2D={t:d for d,ts in DIV.items() for t in ts}
solver=pulp.PULP_CBC_CMD(msg=0)
def alive(T, played, remaining, nwc):
    conf=T2D[T][:3]; cteams=[t for t in T2D if T2D[t][:3]==conf]
    W=defaultdict(float); G=defaultdict(int)
    for h,a,r in played:
        G[h]+=1;G[a]+=1
        if r>0:W[h]+=1
        elif r<0:W[a]+=1
        else:W[h]+=.5;W[a]+=.5
    expr={t:[W[t]] for t in cteams}
    vars_=[]
    for i,(h,a) in enumerate(remaining):
        G[h]+=1;G[a]+=1
        if h==T or a==T:
            W[T]+=1; continue
        if h not in expr and a not in expr: continue
        x=pulp.LpVariable(f'h{i}',cat='Binary');y=pulp.LpVariable(f'a{i}',cat='Binary');z=pulp.LpVariable(f't{i}',cat='Binary')
        vars_.append((x,y,z))
        if h in expr: expr[h]+= [x,0.5*z]
        if a in expr: expr[a]+= [y,0.5*z]
    pT=W[T]/G[T]
    def build(force_div):
        p=pulp.LpProblem('e',pulp.LpMinimize)
        for x,y,z in vars_: p+= x+y+z==1
        ah={}
        for t in cteams:
            if t==T: continue
            ah[t]=pulp.LpVariable('ah'+t,cat='Binary')
            p+= pulp.lpSum(expr[t]) <= pT*G[t] + 1e-6 + 30*ah[t]
            if force_div and T2D[t]==T2D[T]: p+= ah[t]==0
        es=[]
        for d,ts in DIV.items():
            if d[:3]!=conf: continue
            e=pulp.LpVariable('e'+d.replace(' ',''),lowBound=0); es.append(e)
            p+= e>= pulp.lpSum(ah[t] for t in ts if t!=T)-1
        p+= pulp.lpSum(es)
        return p
    p=build(True); p.solve(solver)
    if pulp.LpStatus[p.status]=='Optimal': return True
    p=build(False); p.solve(solver)
    return pulp.value(p.objective) <= nwc-1+1e-6

out={}
for season in range(FIRST,LAST+1):
    s=g[g.season==season]
    reg=s[(s.game_type=='REG')&s.result.notna()].sort_values(['gameday','gametime'])
    post=s[s.game_type!='REG']
    nwc=2 if season<2020 else 3
    dates=sorted(reg.gameday.unique())
    games=[(r.home_team,r.away_team,r.result,r.gameday,int(r.week)) for r in reg.itertuples()]
    playoff=set(post.home_team)|set(post.away_team)
    # records
    rec={t:[0,0,0] for t in T2D}; opp=defaultdict(list)
    for h,a,r,d,w in games:
        opp[h].append(a);opp[a].append(h)
        if r>0: rec[h][0]+=1;rec[a][1]+=1
        elif r<0: rec[a][0]+=1;rec[h][1]+=1
        else: rec[h][2]+=1;rec[a][2]+=1
    pct=lambda t:(rec[t][0]+.5*rec[t][2])/sum(rec[t])
    sos=lambda t:sum(rec[o][0]+.5*rec[o][2] for o in opp[t])/sum(sum(rec[o]) for o in opp[t])
    # playoff exit round
    rnd={'WC':1,'DIV':2,'CON':3,'SB':4}; ex={}
    for r in post.itertuples():
        loser=r.away_team if r.result>0 else r.home_team; winner=r.home_team if r.result>0 else r.away_team
        ex[loser]=rnd[r.game_type]
        if r.game_type=='SB': ex[winner]=5
    key=lambda t:(ex.get(t,0),round(pct(t),6),round(sos(t),6))
    actual=sorted(T2D,key=key)
    # Exact ties (same record and schedule strength) were settled by further tiebreakers or a
    # coin flip; where the real first round shows the order, use it.
    i=0
    while i<len(actual):
        j=i
        while j+1<len(actual) and key(actual[j+1])==key(actual[i]): j+=1
        if j>i:
            grp=actual[i:j+1]; real=[PICKER.get((season+1,n+1)) for n in range(i,j+1)]
            fixed=list(max(permutations(grp),key=lambda q:sum(a==b for a,b in zip(q,real))))
            if sum(a==b for a,b in zip(fixed,real))>sum(a==b for a,b in zip(grp,real)):
                print('  tie order from real draft:',season+1,grp,'->',fixed); actual[i:j+1]=fixed
        i=j+1
    aslot={t:i+1 for i,t in enumerate(actual)}
    res={}
    for T in T2D:
        if T in playoff: continue
        def elim_after(k): # eliminated after dates[k]? k=-1 => before season
            pl=[(h,a,r) for h,a,r,d,w in games if d<=dates[k]]
            rm=[(h,a) for h,a,r,d,w in games if d>dates[k]]
            return not alive(T,pl,rm,nwc)
        lo,hi=0,len(dates)-1  # find first k eliminated; at hi assume eliminated
        if elim_after(hi) is False: k=hi; tb=True
        else:
            tb=False
            while lo<hi:
                m=(lo+hi)//2
                if elim_after(m): hi=m
                else: lo=m+1
            k=lo
        ed=dates[k]
        after=[(h,a,r,d,w) for h,a,r,d,w in games if d>ed and T in (h,a)] if not tb else []
        w_=l_=t_=0
        for h,a,r,d,w in after:
            rr=r if h==T else -r
            if rr>0:w_+=1
            elif rr<0:l_+=1
            else:t_+=1
        ew=max(w for h,a,r,d,w in games if d==ed)
        res[T]=dict(elim_date=ed,elim_week=ew,tiebreak_only=tb,gp=len(after),w=w_,l=l_,t=t_,pts=3*w_+t_)
    order=sorted(res,key=lambda t:(-res[t]['pts'],-res[t]['gp'],aslot[t]))
    new=order+[t for t in actual if t in playoff]
    nslot={t:i+1 for i,t in enumerate(new)}
    out[season]=dict(teams={t:dict(rec=rec[t],actual=aslot[t],new=nslot[t],playoff=t in playoff,**res.get(t,{})) for t in T2D})
    print(season, 'first pick:', order[0], flush=True)

pk={(r.season,r.pick):(r.pfr_player_name,r.position,r.college,PFR.get(r.team,r.team)) for r in picks.itertuples()}
def disp(t,s):
    if t=='LAC' and s<=2016: return 'SD'
    if t=='LV' and s<=2019: return 'OAK'
    if t=='LA' and s<=2015: return 'STL'
    if t=='LA': return 'LAR'
    return t
res=[]
for S in sorted(out,reverse=True):
    t=out[S]['teams']; rows=[]
    owner={v['actual']:k for k,v in t.items()}   # team that earned each slot before trades
    for k in sorted(t,key=lambda k:t[k]['new']):
        v=t[k]
        if v['playoff']: continue
        p=pk[(S+1,v['new'])]
        rows.append(dict(slot=v['new'],team=disp(k,S),rec='-'.join(map(str,v['rec'] if v['rec'][2] else v['rec'][:2])),actual=v['actual'],
          elimWeek=None if v['tiebreak_only'] else v['elim_week'],gp=v['gp'],after=f"{v['w']}-{v['l']}"+(f"-{v['t']}" if v['t'] else ''),pts=v['pts'],
          player=p[0],pos=p[1],college=p[2],
          pickedBy=disp(p[3],S),tradedFrom=None if p[3]==owner[v['new']] else disp(owner[v['new']],S)))
    res.append(dict(draft=S+1,season=S,rows=rows))
dest=Path(__file__).resolve().parent.parent/'data'/'draft.json'
dest.write_text(json.dumps(res,indent=1)+'\n')
print('wrote',dest)
