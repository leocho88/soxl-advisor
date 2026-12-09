"""본장 급등 감지 → 매매 손익. 입력 lab2_rows.pkl (seed_spike.py 출력).
매수 = 전날 애프터 마지막가(주간거래 직전 대용) × (1+slip). 하루 상위 N종목 균등.
매도 = 본장 고가가 +tp면 지정가 체결, 저가가 −sl이면 손절(같은 날 둘 다 닿으면 손절로 보수 처리), 아니면 종가.
점수: (1) 규칙들 (2) LightGBM: 앞 35거래일 학습 → 뒤 20거래일 시험, +10% 급등 확률 순위.
"""
import sys, numpy as np, pandas as pd
T = pd.read_pickle(sys.argv[1] if len(sys.argv) > 1 else "lab2_rows.pkl")
T = T[(T.buy_ah >= 2) & (T.avg_dv >= 5e6)].copy()
T["ret_pre"] = 0.0
days = sorted(T.d.unique())

def trade(x, tp, sl, slip=0.005, fee=0.001):
    b = x.buy_ah * (1 + slip)
    r = x.c / b - 1
    if sl: r = np.where(x.l <= b * (1 - sl), -sl - slip, r)
    if tp: r = np.where((x.h >= b * (1 + tp)) & ~((x.l <= b * (1 - sl)) if sl else False), tp, r)
    return r - fee

def evaluate(score, name, topn=5, sub=None):
    out = []
    X = T if sub is None else T[T.d.isin(sub)]
    pick = X.assign(sc=score.reindex(X.index)).dropna(subset=["sc"]).sort_values("sc", ascending=False).groupby("d").head(topn)
    for tp, sl in ((None, None), (0.10, None), (0.10, 0.10), (0.20, 0.10), (0.05, 0.05)):
        r = pd.Series(trade(pick, tp, sl), index=pick.index)
        day = r.groupby(pick.d).mean()
        eq = (1 + day).cumprod()
        out.append(dict(rule=name, tp=tp, sl=sl, n=len(pick), spike10=round(pick.spike10.mean() * 100, 1),
                        drop10=round(pick.drop10.mean() * 100, 1), hit=round((r > 0).mean() * 100, 1),
                        day_avg=round(day.mean() * 100, 2), total=round((eq.iloc[-1] - 1) * 100, 1),
                        mdd=round((eq / eq.cummax() - 1).min() * 100, 1)))
    return out

res = []
res += evaluate(T.rng_prev, "전날 변동폭 큰 순")
res += evaluate(T.ret_ah, "애프터 상승 큰 순")
res += evaluate(-T.ret_ah, "애프터 하락 큰 순")
res += evaluate(T.ret_prev, "전날 상승 큰 순")
res += evaluate(T.vol_rel.where(T.ret_prev > 0.05), "전날 +5%↑ 중 거래량 급증 순")
res += evaluate(T.rng_prev.where((T.ret_ah > 0.01) & (T.vol_rel > 1.5)), "애프터+1%·거래량1.5배 중 변동폭 순")

import lightgbm as lgb
F = ["ret_ah", "ah_rel", "vol_rel", "ret_prev", "rng_prev", "close_pos", "buy_ah"]
tr = T[T.d.isin(days[:35])]; te_days = days[35:]
m = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=200, verbose=-1)
m.fit(tr[F], tr.spike10)
p = pd.Series(m.predict_proba(T[F])[:, 1], index=T.index)
res += evaluate(p, "LightGBM(+10% 확률) 시험 20일", sub=te_days)
res += evaluate(T.rng_prev, "비교: 변동폭 순 같은 20일", sub=te_days)
te = T[T.d.isin(te_days)]
from sklearn.metrics import roc_auc_score
print("LightGBM 시험 AUC: +10% 급등", round(roc_auc_score(te.spike10, p[te.index]), 3),
      " −10% 급락", round(roc_auc_score(te.drop10, p[te.index]), 3))
pd.set_option("display.width", 250)
R = pd.DataFrame(res); print(R.to_string(index=False)); R.to_csv("seed_spike_trade.csv", index=False)
