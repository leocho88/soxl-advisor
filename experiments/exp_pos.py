import json, pandas as pd, numpy as np
from prem import load_h
D=json.load(open('site/data.json'))
sig=pd.Series({pd.Timestamp(d['date']):d['pick'] for d in D['modes']['pre']['days']})
COST=0.0025/2  # 편도
px={}
for t in ("SOXL","SOXS"):
    h=load_h(t); rows={}
    for d in sig.index:
        bt=pd.Timestamp(d.strftime("%Y-%m-%d")+" 20:30").tz_localize("Asia/Seoul").tz_convert("America/New_York").floor("h")
        st=pd.Timestamp((d+pd.Timedelta(days=1)).strftime("%Y-%m-%d")+" 08:00").tz_localize("Asia/Seoul").tz_convert("America/New_York").floor("h")
        b=h[h.index==bt]; s=h[h.index==st]
        if len(b) and len(s): rows[d]=((b.Open.iloc[0]+b.Close.iloc[0])/2, s.Open.iloc[0])
    px[t]=pd.DataFrame(rows,index=["p2030","p0800"]).T
idx=px["SOXL"].index.intersection(px["SOXS"].index); sig=sig.reindex(idx)
HO=pd.Timestamp("2025-12-08")
def run(hold=False, add_dd=None, max_units=1, unit=200):
    # 단위: 만원. 결과: 일별 실현손익
    pos=None; units=0; cost_basis=0; shares=0; pnl=pd.Series(0.0,index=idx); trades=0
    for i,d in enumerate(idx):
        s=sig[d]
        if pos is not None:
            # 들고 있는 상태로 20:30 도착
            p=px[pos].at[d,"p2030"]
            if s!=pos:  # 신호가 바뀜/관망 -> 20:30에 정리
                pnl[d]+=shares*p*(1-COST)-cost_basis; pos=None; units=0; shares=0; cost_basis=0
            elif add_dd is not None and units<max_units and p < cost_basis/shares*(1-add_dd):
                shares+=unit*(1-COST)/p; cost_basis+=unit; units+=1; trades+=1
        if pos is None and s in ("SOXL","SOXS"):
            p=px[s].at[d,"p2030"]; pos=s; shares=unit*(1-COST)/p; cost_basis=unit; units=1; trades+=1
        if pos is not None and not hold:
            p=px[pos].at[d,"p0800"]; pnl[d]+=shares*p*(1-COST)-cost_basis; pos=None; units=0; shares=0; cost_basis=0
    return pnl,trades
def rep(name,r):
    p,n=r
    for lab,m in (("2024~25.11",p.index<HO),("최근1년",p.index>=HO)):
        q=p[m]; eq=q.cumsum()
        print(f"{name:28s} {lab:10s} 손익 {q.sum():7.0f}만  MDD {(eq-eq.cummax()).min():7.0f}만  최악일 {q.min():6.0f}만")
rep("매일 정리(현재)",run())
rep("같은 신호면 홀드",run(hold=True))
for dd in (0.03,0.05,0.10):
    for mu in (2,3):
        rep(f"홀드+물타기 -{int(dd*100)}% 최대{mu}배",run(hold=True,add_dd=dd,max_units=mu))
# 같은 신호 연속 빈도
s=sig.dropna(); same=(s==s.shift(1))&s.isin(["SOXL","SOXS"]); print("연속 같은 신호 비율", round(same.sum()/s.isin(["SOXL","SOXS"]).sum(),2))
