import sys; sys.path.insert(0,'/tmp/work')
import pandas as pd, numpy as np, engine as E, warnings; warnings.filterwarnings("ignore")
from joblib import Parallel, delayed
import lightgbm as lgb
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
F,fp,fr=E.build_frame(pd.Timestamp("2026-12-08"))
F=F[F.L_oc.notna()]
HO="2025-12-08"
core=[c for c in fp if c.split("_")[0] in ("SOXX","IDX","SMH","NVDA","TSM","SOXL") or c.startswith(("vix","000660","005930","2330"))]
def mk(kind):
    if kind=="lgbm": return lgb.LGBMClassifier(n_estimators=200,learning_rate=0.03,num_leaves=7,min_child_samples=80,subsample=0.8,subsample_freq=1,colsample_bytree=0.6,reg_lambda=5.0,random_state=7,verbose=-1,n_jobs=1)
    if kind=="lgbm_slow": return lgb.LGBMClassifier(n_estimators=400,learning_rate=0.01,num_leaves=4,min_child_samples=150,subsample=0.7,subsample_freq=1,colsample_bytree=0.5,reg_lambda=10.0,random_state=7,verbose=-1,n_jobs=1)
    if kind=="logit": return make_pipeline(StandardScaler(),LogisticRegression(C=0.05,max_iter=2000))
    if kind=="et": return ExtraTreesClassifier(n_estimators=300,min_samples_leaf=60,max_features=0.3,random_state=7,n_jobs=1)
def walk(feats,kinds,weight=False,start="2014-01-01"):
    X=F[feats].replace([np.inf,-np.inf],np.nan); y=(F.L_oc>0).astype(int); w=F.L_oc.abs()
    prob=pd.Series(np.nan,index=F.index)
    edges=list(pd.date_range(start,F.index[-1]+pd.Timedelta(days=1),freq="MS"))+[F.index[-1]+pd.Timedelta(days=1)]
    for a,b in zip(edges[:-1],edges[1:]):
        tr=F.index<a; te=(F.index>=a)&(F.index<b)
        if te.sum()==0: continue
        Xtr=X[tr]; med=Xtr.median(); Xtr=Xtr.fillna(med); ps=[]
        for k in kinds:
            m=mk(k)
            if weight and k!="logit": m.fit(Xtr,y[tr],sample_weight=w[tr].clip(upper=w[tr].quantile(.95)))
            elif weight: m.fit(Xtr,y[tr],logisticregression__sample_weight=w[tr].clip(upper=w[tr].quantile(.95)))
            else: m.fit(Xtr,y[tr])
            ps.append(m.predict_proba(X[te].fillna(med))[:,1])
        prob[te]=np.mean(ps,axis=0)
    return prob
cfgs={
 "A_lgbm_all":(None,["lgbm"],False),
 "B_lgbm_core":("core",["lgbm"],False),
 "C_ens3_all":(None,["lgbm","logit","et"],False),
 "D_lgbm_wt":(None,["lgbm"],True),
 "E_slow_all":(None,["lgbm_slow"],False),
 "F_et_all":(None,["et"],False),
 "G_ens_wt":(None,["lgbm_slow","et"],True),
}
jobs=[]
for mode,fs in (("pre",fp),("reg",fr)):
    for n,(sub,k,wt) in cfgs.items():
        feats=fs if sub is None else [c for c in fs if c in core]+(["gap_L"] if mode=="reg" else [])
        jobs.append((mode,n,feats,k,wt))
res=Parallel(n_jobs=-1)(delayed(walk)(f,k,w) for (_,_,f,k,w) in jobs)
P={f"{m}|{n}":p for (m,n,_,_,_),p in zip(jobs,res)}
pd.to_pickle(P,"exp6_probs.pkl"); F.to_pickle("F6.pkl")
