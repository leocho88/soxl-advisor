import pandas as pd, numpy as np
P=pd.read_pickle("exp6_probs.pkl"); F=pd.read_pickle("F6.pkl"); PR=pd.read_pickle("pre.pkl"); HO="2025-12-08"
def ev(p,th,mode,a,b):
    m=(F.index>=a)&(F.index<b); s=np.where(p>.5+th,1,np.where(p<.5-th,-1,0)); s[np.isnan(p)]=0
    s=pd.Series(s,index=F.index)[m]; t=s!=0
    if mode=="pre":
        L=PR.L_pre.reindex(F.index)[m].fillna(F.L_oc[m]); S=PR.S_pre.reindex(F.index)[m].fillna(F.S_oc[m])
    else: L,S=F.L_oc[m],F.S_oc[m]
    r=np.where(s>0,L,np.where(s<0,S,0))-0.0025*t
    hit=(np.sign(L)==s)[t].mean()*100
    return t.sum(),round(hit,1),round(r.sum()*200)
rows=[]
for k,p in P.items():
    mode,name=k.split("|")
    for th in [0.03,0.05,0.07,0.09,0.11,0.13]:
        n,h,pn=ev(p.values,th,mode,"2014-01-01",HO); n2,h2,pn2=ev(p.values,th,mode,HO,"2100-01-01")
        rows.append((mode,name,th,n,h,pn,n2,h2,pn2))
df=pd.DataFrame(rows,columns="mode cfg th dev_n dev_hit dev_pnl ho_n ho_hit ho_pnl".split())
pd.set_option("display.width",200)
for mode in ("pre","reg"):
    d=df[(df["mode"]==mode)&(df.dev_n>=400)].sort_values("dev_hit",ascending=False)
    print(d.head(12).to_string()); print()
df.to_csv("eval6.csv",index=False)
