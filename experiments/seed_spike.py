"""본장 급등 사전 감지 분석.
시간(뉴욕): 한국 주간거래 10:00~17:30 KST = 전날 20:00~03:30 ET(겨울). 야후엔 이 구간이 없어서
 매수가 대용 = 전날 애프터 마지막 가격(19:55 ET 봉 종가, 주간거래 시작 직전) ← 주간거래에서 살 수 있는 가장 가까운 값.
 비교용 = 04:00 ET 프리마켓 첫 가격(18:00 KST, 토스 프리마켓 시작).
매수 시점에 아는 정보만 신호로 사용: 전날 정규장 등락, 애프터 등락(정규장 종가→19:55), 애프터 거래대금/평소 거래대금,
 전날 거래량/평소, 전날 장중 변동폭, 주가.
급등 정의: 당일 정규장 고가 ≥ 매수가 × 1.2 (1.1도 같이).
출력: lab2_rows.parquet(종목-일 행), 콘솔 표.
"""
import glob, os, sys, numpy as np, pandas as pd
lab = sys.argv[1] if len(sys.argv) > 1 else "lab2"
rows = []
for f in glob.glob(f"{lab}/m5/*.csv.gz"):
    s = os.path.basename(f)[:-7]
    m = pd.read_csv(f, index_col=0)
    if len(m) < 2000:
        continue
    m.index = pd.to_datetime(m.index, utc=True).tz_convert("America/New_York")
    t = m.index.strftime("%H:%M"); d = m.index.date
    m["t"] = t; m["d"] = d; m["dv"] = m.Close * m.Volume
    reg = m[(m.t >= "09:30") & (m.t < "16:00")]
    ah = m[(m.t >= "16:00") & (m.t < "20:00")]
    pre = m[(m.t >= "04:00") & (m.t < "09:30")]
    R = reg.groupby("d").agg(o=("Open", "first"), h=("High", "max"), l=("Low", "min"), c=("Close", "last"),
                             dv=("dv", "sum"), n=("Close", "size"))
    R = R[R.n >= 70]
    A = ah.groupby("d").agg(ah_last=("Close", "last"), ah_dv=("dv", "sum"), ah_hi=("High", "max"))
    P = pre.groupby("d").agg(pre_first=("Open", "first"), pre_dv=("dv", "sum"))
    # 오전 9:30~ 이후 시간별 고가 경로: 언제 고점인지
    hi_t = reg.groupby("d").apply(lambda x: x.t.iloc[x.High.values.argmax()])
    X = R.join(A).join(P).join(hi_t.rename("hi_t"))
    X["sym"] = s
    X["prev_c"] = X.c.shift(); X["prev_o"] = X.o.shift(); X["prev_h"] = X.h.shift(); X["prev_l"] = X.l.shift()
    X["prev_dv"] = X.dv.shift(); X["avg_dv"] = X.dv.shift().rolling(10, min_periods=5).mean()
    X["buy_ah"] = X.ah_last.shift()          # 전날 애프터 마지막 = 주간거래 직전
    X["ah_dv_prev"] = X.ah_dv.shift()
    X["ret_prev"] = X.prev_c / X.c.shift(2) - 1
    X["ret_ah"] = X.buy_ah / X.prev_c - 1
    X["ah_rel"] = X.ah_dv_prev / X.avg_dv
    X["vol_rel"] = X.prev_dv / X.avg_dv
    X["rng_prev"] = X.prev_h / X.prev_l - 1
    X["close_pos"] = (X.prev_c - X.prev_l) / (X.prev_h - X.prev_l)
    rows.append(X.dropna(subset=["buy_ah", "avg_dv"]))
T = pd.concat(rows).reset_index().rename(columns={"index": "d"})
T["spike20"] = T.h >= T.buy_ah * 1.2
T["spike10"] = T.h >= T.buy_ah * 1.1
T["drop10"] = T.l <= T.buy_ah * 0.9
T.to_pickle("lab2_rows.pkl")
print("종목", T.sym.nunique(), "종목-일", len(T), "거래일", T.d.nunique())
print(f"기본 확률: 본장 고가가 매수가 +10% 이상 {T.spike10.mean():.2%}, +20% 이상 {T.spike20.mean():.2%}, 저가 −10% 이하 {T.drop10.mean():.2%}")
print("하루 평균 +20% 급등 종목 수", round(T.groupby("d").spike20.sum().mean(), 1))

pd.set_option("display.width", 250)
feats = ["ret_ah", "ah_rel", "vol_rel", "ret_prev", "rng_prev", "close_pos"]
for f in feats:
    q = pd.qcut(T[f].rank(method="first"), 10, labels=False)
    g = T.groupby(q).agg(lo=(f, "min"), hi=(f, "max"), spike20=("spike20", "mean"), spike10=("spike10", "mean"),
                         drop10=("drop10", "mean"), oc=("c", lambda c: (c / T.loc[c.index, "buy_ah"] - 1).mean()))
    print(f"\n[{f}] 10분위별 급등 확률"); print(g.round(4).to_string())
