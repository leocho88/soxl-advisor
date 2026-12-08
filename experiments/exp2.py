import sys; sys.path.insert(0,'/tmp/work')
import engine as E, pandas as pd, numpy as np
F=pd.read_pickle('F.pkl')
soxl,soxs=E.load_daily("SOXL"),E.load_daily("SOXS")
F["S_cc"]=soxs["Close"].pct_change().reindex(F.index)
F["L_on"]=(soxl["Open"]/soxl["Close"].shift(1)-1).reindex(F.index)
HO="2025-12-08"
def st(sig,rl,rs,cost,since,until=None):
    m=(F.index>=since)&((F.index<until) if until else True)
    r=np.where(sig>0,rl,np.where(sig<0,rs,0))[m]-cost*(sig[m]!=0)
    hit=(np.sign(rl[m])==sig[m])[sig[m]!=0].mean()
    return round(hit*100,1), round(r.sum()*200,0), round(r.mean()/r.std()*np.sqrt(252),2)
def show(n,sig,rl,rs):
    for c in (0.0025,0.001):
        print(f"{n:24s} cost{c}: DEV {st(sig,rl,rs,c,'2014-01-01',HO)} HOLD {st(sig,rl,rs,c,HO)}")
L,S=F.L_cc,F.S_cc
print("== 정규장 종가→다음날 종가 (신호는 전일 정보) ==")
one=pd.Series(1,index=F.index)
show("always SOXL",one,L,S)
for c in ["SOXX_r1","SOXX_ma5","SOXX_ma20","SOXX_ma50","SOXX_ma200","SOXL_ma200"]:
    show("trend "+c,np.sign(F[c]).replace(0,1).fillna(1),L,S)
show("rev SOXX_r1",-np.sign(F["SOXX_r1"]).fillna(1),L,S)
rsi=F["SOXX_rsi"]; show("rsi<30 long/>70 short", pd.Series(np.where(rsi<30,1,np.where(rsi>70,-1,1)),index=F.index),L,S)
print("== 프리마켓 근사(시가→종가) 비교용: overnight 수익 평균", F.L_on.mean(), "intraday", F.L_oc.mean())
