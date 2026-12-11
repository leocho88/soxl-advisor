"""뉴스 감성 실험: 지금 모델(LightGBM, 매달 재학습) vs 지금 모델 + GDELT 뉴스 특징.
실행: 저장소 루트(엔진·data/ 있는 곳)에서  python experiments/news_eval.py <news 폴더>
뉴스 특징은 세션 D에 대해 UTC D-1일까지(= 한국 D일 09:00 전)의 기사만 사용 → 20:30 매수 전 정보.
평가: 2019-01~ (뉴스 학습 기간 2년 확보 후), 두 모드, 기준 0.05, 같은 기간 비교 + 연도별.
"""
import sys, os, glob
import numpy as np, pandas as pd
sys.path.insert(0, os.getcwd())
import engine as E, build as B

ND = sys.argv[1] if len(sys.argv) > 1 else "news"

def series(name, mode):
    f = f"{ND}/{name}_{mode}.csv"
    if not os.path.exists(f):
        return None
    d = pd.read_csv(f, dtype={"date": str})
    s = pd.Series(d["norm" if mode == "timelinevolraw" and d["norm"].notna().any() else "value"].values,
                  index=pd.to_datetime(d["date"], format="%Y%m%d"))
    if mode == "timelinevolraw" and d["norm"].notna().any():
        s = d["value"].values / d["norm"].replace(0, np.nan).values
        s = pd.Series(s, index=pd.to_datetime(d["date"], format="%Y%m%d"))
    return s.sort_index().asfreq("D")

def news_feats(idx):
    out = pd.DataFrame(index=idx)
    for name in ("semi", "nvda", "export"):
        t = series(name, "timelinetone"); v = series(name, "timelinevolraw")
        if t is not None:
            t1 = t.shift(1)                      # D-1까지
            out[f"n_{name}_tone"] = t1.reindex(idx)
            out[f"n_{name}_tone3"] = t1.rolling(3, min_periods=1).mean().reindex(idx)
            out[f"n_{name}_tonez"] = ((t1 - t1.rolling(30, min_periods=10).mean()) / t1.rolling(30, min_periods=10).std()).reindex(idx)
        if v is not None:
            v1 = v.shift(1)
            out[f"n_{name}_volz"] = (v1 / v1.rolling(30, min_periods=10).mean() - 1).reindex(idx)
    return out

def hit(prob, ret, since, until=None):
    s = pd.Series(B.signal(prob.fillna(0.5)), index=prob.index)
    m = (prob.index >= since) & ret.notna() & (s != 0)
    if until: m &= prob.index < until
    r = np.where(s[m] > 0, ret[m], -ret[m])
    return dict(n=int(m.sum()), hit=round(float((r > 0).mean() * 100), 1))

F, fp, fr = E.build_frame()
N = news_feats(F.index)
print("뉴스 특징", list(N.columns), "결측 비율", N.loc["2018":].isna().mean().round(2).to_dict())
F2 = F.join(N)
nf = list(N.columns)
B.START = "2019-01-01"
from prem import pre_returns
Lp = pre_returns("SOXL").ret.reindex(F.index)
res = []
for mode, feats, ret in (("pre", fp, Lp), ("reg", fr, F["L_oc"])):
    p0, _ = B.walk(F, feats)
    p1, _ = B.walk(F2, feats + nf)
    for lab, a, b in (("전체 2019~", "2019-01-01", None), ("2019-21", "2019-01-01", "2022-01-01"),
                      ("2022-23", "2022-01-01", "2024-01-01"), ("2024~", "2024-01-01", None), ("2025~", "2025-01-01", None)):
        h0, h1 = hit(p0, ret, a, b), hit(p1, ret, a, b)
        res.append(dict(mode=mode, 기간=lab, 기존_n=h0["n"], 기존_적중=h0["hit"], 뉴스_n=h1["n"], 뉴스_적중=h1["hit"]))
R = pd.DataFrame(res)
pd.set_option("display.width", 200)
print(R.to_string(index=False))
R.to_csv("news_eval_result.csv", index=False)
