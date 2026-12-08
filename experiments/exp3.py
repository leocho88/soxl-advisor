import pandas as pd, numpy as np
F=pd.read_pickle('F.pkl'); HO="2025-12-08"
def st(sig,since,until=None,cost=0.0025):
    m=(F.index>=since)&((F.index<until) if until else True)
    s=sig[m]; t=s!=0
    r=np.where(s>0,F.L_oc[m],np.where(s<0,F.S_oc[m],0))-cost*t
    hit=(np.sign(F.L_oc[m])==s)[t].mean()
    return f"n={t.sum():4d} 적중={hit*100:5.1f} 손익={r.sum()*200:7.0f}만"
for name in ["logit_pre","logit_reg","lgbm_pre","lgbm_reg"]:
    w=pd.read_pickle(f"wf_{name}.pkl"); p=w.prob
    for th in [0,0.02,0.04,0.06,0.08]:
        sig=pd.Series(np.where(p>0.5+th,1,np.where(p<0.5-th,-1,0)),index=F.index); sig[p.isna()]=0
        print(name,th,"DEV",st(sig,"2014-01-01",HO),"| HOLD",st(sig,HO))
