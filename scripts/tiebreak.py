"""NFL playoff-field tiebreakers (through strength of schedule)."""
from collections import defaultdict
DIV={'AFC East':['BUF','MIA','NE','NYJ'],'AFC North':['BAL','CIN','CLE','PIT'],'AFC South':['HOU','IND','JAX','TEN'],'AFC West':['DEN','KC','LV','LAC'],
'NFC East':['DAL','NYG','PHI','WAS'],'NFC North':['CHI','DET','GB','MIN'],'NFC South':['ATL','CAR','NO','TB'],'NFC West':['ARI','LA','SF','SEA']}
T2D={t:d for d,ts in DIV.items() for t in ts}
R=lambda x:round(x,9)
class Season:
    def __init__(s,games):  # games: (home,away,sign) sign>0 home win, <0 away win, 0 tie
        s.g=defaultdict(list)  # team -> [(opp, pts)] pts 1/.5/0
        for h,a,r in games:
            ph=1 if r>0 else 0 if r<0 else .5
            s.g[h].append((a,ph)); s.g[a].append((h,1-ph))
        s.w={t:sum(p for _,p in s.g[t]) for t in T2D}; s.n={t:len(s.g[t]) for t in T2D}
        s.pct={t:R(s.w[t]/s.n[t]) if s.n[t] else 0 for t in T2D}
    def rec(s,t,opps,minn=1):
        v=[p for o,p in s.g[t] if o in opps]
        return R(sum(v)/len(v)) if len(v)>=minn else None
    def h2h(s,t,tied): return s.rec(t,set(tied)-{t})
    def div(s,t,tied): return s.rec(t,set(DIV[T2D[t]]))
    def conf(s,t,tied): return s.rec(t,{o for o in T2D if T2D[o][:3]==T2D[t][:3]})
    def common(s,t,tied,minn=1):
        c=set.intersection(*[{o for o,_ in s.g[x]} for x in tied])-set(tied)
        return s.rec(t,c,minn)
    def common4(s,t,tied): return s.common(t,tied,4)
    def sov(s,t,tied):
        b=[o for o,p in s.g[t] if p==1]
        return R(sum(s.w[o] for o in b)/sum(s.n[o] for o in b)) if b else 0
    def sos(s,t,tied):
        return R(sum(s.w[o] for o,_ in s.g[t])/sum(s.n[o] for o,_ in s.g[t]))
    def _steps(s,tied,steps,prefer):
        tied=list(tied)
        while len(tied)>1:
            for f in steps:
                v={t:f(t,tied) for t in tied}
                if any(x is None for x in v.values()): continue
                best=max(v.values()); sub=[t for t in tied if v[t]==best]
                if len(sub)<len(tied): tied=sub; break
            else:
                return prefer if prefer in tied else sorted(tied)[0]   # unresolved: points/coin flip
        return tied[0]
    def best_div(s,tied,prefer=None):
        return s._steps(tied,[s.h2h,s.div,s.common,s.conf,s.sov,s.sos],prefer)
    def best_wc(s,tied,prefer=None):
        byd=defaultdict(list)
        for t in tied: byd[T2D[t]].append(t)
        tied=[s.best_div(v,prefer) if len(v)>1 else v[0] for v in byd.values()]
        while len(tied)>1:
            if len(tied)==2:
                steps=[s.h2h,s.conf,s.common4,s.sov,s.sos]
            else:
                # head-to-head sweep
                def vs(t): return [[p for o,p in s.g[t] if o==x] for x in tied if x!=t]
                sw=[t for t in tied if all(v and min(v)==1 for v in vs(t))]
                if sw: return sw[0]
                lo=[t for t in tied if all(v and max(v)==0 for v in vs(t))]
                if lo: tied=[t for t in tied if t!=lo[0]]; continue
                steps=[s.conf,s.common4,s.sov,s.sos]
            for f in steps:
                v={t:f(t,tied) for t in tied}
                if any(x is None for x in v.values()): continue
                best=max(v.values()); sub=[t for t in tied if v[t]==best]
                if len(sub)<len(tied): tied=sub; break
            else:
                return prefer if prefer in tied else sorted(tied)[0]
        return tied[0]
    def field(s,conf,nwc,prefer=None):
        out=[]; pool=[]
        for d,ts in DIV.items():
            if d[:3]!=conf: continue
            m=max(s.pct[t] for t in ts); w=s.best_div([t for t in ts if s.pct[t]==m],prefer)
            out.append(w); pool+=[t for t in ts if t!=w]
        for _ in range(nwc):
            m=max(s.pct[t] for t in pool); w=s.best_wc([t for t in pool if s.pct[t]==m],prefer)
            out.append(w); pool.remove(w)
        return out
