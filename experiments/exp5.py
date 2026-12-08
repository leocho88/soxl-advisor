import sys; sys.path.insert(0,'/tmp/work')
import pandas as pd, numpy as np, engine as E
F=pd.read_pickle('F.pkl'); HO="2025-12-08"
_,fp,fr=None,None,None
fp=[c for c in F.columns if c not in ("L_oc","S_oc","L_cc","gap_L","month")]
fr=fp+["gap_L"]
def st(sig,since,until=None,cost=0.0025):
    m=(F.index>=since)&((F.index<until) if until else True)
    s=sig[m]; t=s!=0
    r=np.where(s>0,F.L_oc[m],np.where(s<0,F.S_oc[m],0))-cost*t
    hit=(np.sign(F.L_oc[m])==s)[t].mean()
    return f"n={t.sum():4d} 적중={hit*100:5.1f} 손익={r.sum()*200:6.0f}만"
res={}
for nm,fs in [("pre",fp),("reg",fr)]:
    s1,p1=E.walk_forward(F,fs,"lgbm",retrain="MS")
    s2,p2=E.walk_forward(F,fs,"logit",retrain="MS")
    pe=(p1+p2)/2
    res[nm]=pd.DataFrame({"lgbm":p1,"logit":p2,"ens":pe})
    for k,p in [("lgbmM",p1),("ens",pe)]:
        for th in [0.03,0.05,0.07]:
            sig=pd.Series(np.where(p>0.5+th,1,np.where(p<0.5-th,-1,0)),index=F.index); sig[p.isna()]=0
            print(nm,k,th,"DEV",st(sig,"2014-01-01",HO),"| HOLD",st(sig,HO))
pd.to_pickle(res,"probs_M.pkl")
