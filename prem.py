import os
import pandas as pd, numpy as np
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
def load_h(t):
    h=pd.read_csv(os.path.join(DATA, f"hourly_{t}.csv"))
    ts=pd.to_datetime(h["Datetime"],utc=True).dt.tz_convert("America/New_York")
    h.index=ts; return h
def pre_returns(t):
    h=load_h(t); out={}
    for d,g in h.groupby(h.index.date):
        g=g.sort_index()
        # 매수: 20:30 KST
        buy_t=(pd.Timestamp(d.isoformat()+" 20:30").tz_localize("Asia/Seoul")).tz_convert("America/New_York")
        sell_t=(pd.Timestamp((pd.Timestamp(d)+pd.Timedelta(days=1)).date().isoformat()+" 08:00").tz_localize("Asia/Seoul")).tz_convert("America/New_York")
        # KST D 20:30 = ET D 06:30/07:30 (same date D)
        hb=buy_t.floor("h")
        b=g[g.index==hb]
        if len(b):
            bp=(b.Open.iloc[0]+b.Close.iloc[0])/2
        else:  # 해당 시간 봉이 없으면 그 뒤 첫 봉 시가
            b=g[g.index>hb]
            if len(b)==0: continue
            bp=b.Open.iloc[0]
        s=g[g.index==sell_t.floor("h")]
        if len(s):
            sp=s.Open.iloc[0]
        elif h.index[-1]>=sell_t:  # 조기 폐장 등: 매도 시각 전 마지막 체결가
            s=g[g.index<sell_t.floor("h")]
            if len(s)==0: continue
            sp=s.Close.iloc[-1]
        else:
            continue  # 아직 매도 전
        out[pd.Timestamp(d)]=(bp,sp)
    df=pd.DataFrame(out,index=["buy","sell"]).T
    df["ret"]=df.sell/df.buy-1
    return df
if __name__ == "__main__":
    L=pre_returns("SOXL"); S=pre_returns("SOXS")
    P=pd.DataFrame({"L_pre":L.ret,"S_pre":S.ret}).dropna()
    P.to_pickle("pre.pkl")
    print(len(P), P.index[0], P.index[-1]); print(P.describe())
    F=pd.read_pickle("F.pkl")
    j=P.join(F[["L_oc"]],how="inner"); print("corr with open->close", j.corr().iloc[0,2], "sign agree", (np.sign(j.L_pre)==np.sign(j.L_oc)).mean())
    print(P.tail(8))
    