"""거시 실험: 지금 모델 vs + 거시 지표(전날 미국 종가까지만, shift 1).
실행: cd <엔진·data·prem 있는 폴더> && python macro_eval.py <macro 폴더>
"""
import sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.getcwd())
import engine as E, build as B

MD = sys.argv[1] if len(sys.argv) > 1 else "macro"

def ld(name):
    f = f"{MD}/{name}.csv"
    d = pd.read_csv(f, index_col=0)
    d.index = pd.to_datetime(d.index.astype(str).str[:10])
    return d["Close"].astype(float).sort_index()

def macro_feats(idx):
    out = pd.DataFrame(index=idx)
    def put(k, s):
        out[k] = s.reindex(s.index.union(idx)).ffill().reindex(idx).shift(1)   # 세션 전날까지
    tnx, irx, fvx, tyx = ld("IDX_TNX"), ld("IDX_IRX"), ld("IDX_FVX"), ld("IDX_TYX")
    groups = {"rates": [], "fx_cmd": [], "credit": []}
    for k, s in (("m_tnx", tnx), ("m_irx", irx)):
        put(k, s); put(k + "_ch5", s.diff(5)); put(k + "_ch20", s.diff(20)); groups["rates"] += [k, k + "_ch5", k + "_ch20"]
    put("m_curve_10_3m", tnx - irx); put("m_curve_30_5", tyx - fvx)
    put("m_curve_ch20", (tnx - irx).diff(20)); groups["rates"] += ["m_curve_10_3m", "m_curve_30_5", "m_curve_ch20"]
    for k, n in (("m_dxy", "DX-Y_NYB"), ("m_oil", "CL_F"), ("m_cu", "HG_F"), ("m_gold", "GC_F"), ("m_krw", "KRW_X")):
        s = ld(n)
        put(k + "_r1", s.pct_change()); put(k + "_r5", s.pct_change(5)); put(k + "_ma20", s / s.rolling(20).mean() - 1)
        groups["fx_cmd"] += [k + "_r1", k + "_r5", k + "_ma20"]
    hyg, lqd, tlt = ld("HYG"), ld("LQD"), ld("TLT")
    put("m_hy_r5", hyg.pct_change(5)); put("m_hy_tlt20", (hyg / tlt).pct_change(20)); put("m_hy_lqd20", (hyg / lqd).pct_change(20))
    groups["credit"] += ["m_hy_r5", "m_hy_tlt20", "m_hy_lqd20"]
    return out, groups

def hit(prob, ret, since, until=None):
    s = pd.Series(B.signal(prob.fillna(0.5)), index=prob.index)
    m = (prob.index >= since) & ret.notna() & (s != 0)
    if until: m &= prob.index < until
    r = np.where(s[m] > 0, ret[m], -ret[m])
    return f"{(r > 0).mean() * 100:.1f}% ({int(m.sum())})"

F, fp, fr = E.build_frame()
M, G = macro_feats(F.index)
F2 = F.join(M)
B.START = "2019-01-01"
from prem import pre_returns
Lp = pre_returns("SOXL").ret.reindex(F.index)
variants = {"기존": [], "+금리": G["rates"], "+달러·원자재": G["fx_cmd"], "+신용": G["credit"], "+전부": G["rates"] + G["fx_cmd"] + G["credit"]}
rows = []
for mode, feats, ret in (("pre", fp, Lp), ("reg", fr, F["L_oc"])):
    for name, extra in variants.items():
        p, _ = B.walk(F2, feats + extra)
        row = {"mode": mode, "변형": name}
        for lab, a, b in (("2019~", "2019-01-01", None), ("2019-21", "2019-01-01", "2022-01-01"), ("2022-23", "2022-01-01", "2024-01-01"),
                          ("2024~", "2024-01-01", None), ("2025~", "2025-01-01", None)):
            row[lab] = hit(p, ret, a, b)
        rows.append(row); print(row, flush=True)
R = pd.DataFrame(rows)
pd.set_option("display.width", 220)
print(R.to_string(index=False))
R.to_csv("macro_eval_result.csv", index=False)
