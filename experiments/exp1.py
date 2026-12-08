import sys; sys.path.insert(0,'/tmp/work')
import engine as E, pandas as pd, numpy as np
F,fp,fr=E.build_frame()
F.to_pickle('/tmp/work/F.pkl')
HO="2025-12-08"
def show(name,sig):
    a=E.stats(F,sig,since="2014-01-01",until=HO); b=E.stats(F,sig,since=HO)
    print(f"{name:22s} DEV 적중 {a.get('적중률')} 손익 {a.get('총손익(만원)')} 샤프 {a.get('샤프')} | HOLD 적중 {b.get('적중률')} 손익 {b.get('총손익(만원)')} 샤프 {b.get('샤프')} n={b.get('거래일')}")
show("always SOXL",E.s_always_long(F,None))
show("always SOXS",E.s_always_short(F,None))
for c in ["SOXX_r1","SOXL_r1","QQQ_r1","NVDA_r1"]:
    show("mom "+c,E.s_momentum(F,None,col=c)); show("rev "+c,E.s_reversal(F,None,col=c))
for c in ["SOXX_ma5","SOXX_ma20","SOXX_ma50","SOXX_ma200"]:
    show("trend "+c,E.s_trend(F,None,col=c))
show("asia",E.s_asia(F,None))
for c in ["000660_KS_r1","005930_KS_r1","2330_TW_r1","IDX_KS11_r1","IDX_N225_r1","000660_KS_oc"]:
    show("asia "+c,E.s_momentum(F,None,col=c))
show("gap follow(reg)",E.s_gap(F,None)); show("gap fade(reg)",E.s_gap_fade(F,None))
for m in ["logit","lgbm"]:
    for nm,fs in [("pre",fp),("reg",fr)]:
        s,p=E.walk_forward(F,fs,m); show(f"{m} {nm}",s)
        pd.DataFrame({"sig":s,"prob":p}).to_pickle(f"/tmp/work/wf_{m}_{nm}.pkl")
