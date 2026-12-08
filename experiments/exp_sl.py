import json, pandas as pd, numpy as np
from prem import load_h
D=json.load(open('site/data.json')); days=[d for d in D['modes']['pre']['days'] if d['pick']!='관망' and d['src']=='실제' and d['pnl'] is not None]
H={t:load_h(t) for t in ("SOXL","SOXS")}
COST=0.0025; HO="2025-12-08"
def trade(d,sl,tp):
    t=d['pick']; h=H[t]; day=pd.Timestamp(d['date'])
    bt=pd.Timestamp(d['date']+" 20:30").tz_localize("Asia/Seoul").tz_convert("America/New_York")
    st=(pd.Timestamp(d['date'])+pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    stt=pd.Timestamp(st+" 08:00").tz_localize("Asia/Seoul").tz_convert("America/New_York")
    b=h[h.index==bt.floor("h")]; s=h[h.index==stt.floor("h")]
    if not len(b) or not len(s): return None
    bp=(b.Open.iloc[0]+b.Close.iloc[0])/2; sp=s.Open.iloc[0]
    path=h[(h.index>bt.floor("h"))&(h.index<stt.floor("h"))]
    for _,r in path.iterrows():
        if sl and r.Low<=bp*(1-sl): return min(r.Open,bp*(1-sl))/bp-1-COST
        if tp and r.High>=bp*(1+tp): return max(r.Open,bp*(1+tp))/bp-1-COST
    return sp/bp-1-COST
rows=[]
for sl in [0,0.03,0.05,0.07,0.10,0.15]:
    for tp in [0,0.05,0.08,0.12,0.2]:
        r=pd.Series({d['date']:trade(d,sl,tp) for d in days}).dropna()
        dev=r[r.index<HO]; ho=r[r.index>=HO]
        rows.append((sl,tp,len(dev),round((dev>0).mean()*100,1),round(dev.sum()*200,0),round(((dev.cumsum()-dev.cumsum().cummax()).min())*200,0),len(ho),round((ho>0).mean()*100,1),round(ho.sum()*200,0),round(((ho.cumsum()-ho.cumsum().cummax()).min())*200,0)))
df=pd.DataFrame(rows,columns="손절 익절 dev_n dev_승률 dev_손익 dev_MDD hold_n hold_승률 hold_손익 hold_MDD".split())
print(df.to_string())
