import pandas as pd, numpy as np
T=pd.read_pickle("lab2_rows.pkl"); T=T[(T.buy_ah>=2)&(T.avg_dv>=5e6)].copy()
def go(X,buycol,label,topn=5,slip=0.005,fee=0.001):
    X=X.dropna(subset=[buycol]).sort_values("ret_ah").groupby("d").head(topn)
    r=X.c/(X[buycol]*(1+slip))-1-fee; day=r.groupby(X.d).mean(); eq=(1+day).cumprod()
    print(f"{label:40s} n={len(X):4d} 적중={(r>0).mean():.1%} 하루평균={day.mean():+.2%} 누적={eq.iloc[-1]-1:+.1%} 중앙AH거래대금=${X.ah_dv_prev.median():,.0f} 프리첫가/애프터={((X.pre_first/X.buy_ah)-1).median():+.2%}")
go(T,"buy_ah","애프터 하락순, 애프터 마지막가 매수")
go(T,"pre_first","애프터 하락순, 04:00 프리 첫가 매수")
go(T,"o","애프터 하락순, 본장 시가 매수")
L=T[T.ah_dv_prev>=2e5]
go(L,"buy_ah","애프터거래대금≥$20만 중, 애프터가 매수")
go(L,"pre_first","애프터거래대금≥$20만 중, 프리 첫가 매수")
