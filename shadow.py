"""그림자 기록: 탈락한 아이디어를 추천에는 쓰지 않고 실전 성적만 쌓는다.

지금 기록하는 것: 정규장 방식 + 거시 지표(금리·장단기차, 달러·원자재·원화, 신용 HYG/LQD/TLT).
12/11 실험에서 4개 기간 모두 +0.7~2.2%p였지만 오차 범위라 미채택 → 실전으로 확인.
결과: shadow_log.csv (매수 시각 전 마지막 예측만, 사후 수정 없음), data.json "shadow" 요약.
"""
import os

import numpy as np
import pandas as pd

import engine as E

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(ROOT, "shadow_log.csv")
NAME = "정규장 + 금리·달러·신용 지표"
TICKERS = ["^IRX", "^FVX", "^TYX", "CL=F", "HG=F", "GC=F", "HYG", "TLT", "LQD"]  # ^TNX·DX-Y.NYB·KRW=X는 기본 수집에 있음


def _close(t):
    d = E.load_daily(t)
    return None if d is None else d["Close"].astype(float)


def macro_feats(idx):
    """experiments/macro_eval.py와 같은 피처. 모두 세션 전날 종가까지(shift 1)."""
    out = pd.DataFrame(index=idx)

    def put(k, s):
        out[k] = s.reindex(s.index.union(idx)).ffill().reindex(idx).shift(1)

    c = {t: _close(t) for t in ["^TNX", "^IRX", "^FVX", "^TYX", "DX-Y.NYB", "CL=F", "HG=F", "GC=F", "KRW=X", "HYG", "LQD", "TLT"]}
    miss = [t for t, s in c.items() if s is None]
    if miss:
        raise RuntimeError("거시 데이터 없음: " + ", ".join(miss))
    tnx, irx, fvx, tyx = c["^TNX"], c["^IRX"], c["^FVX"], c["^TYX"]
    for k, s in (("m_tnx", tnx), ("m_irx", irx)):
        put(k, s); put(k + "_ch5", s.diff(5)); put(k + "_ch20", s.diff(20))
    put("m_curve_10_3m", tnx - irx); put("m_curve_30_5", tyx - fvx); put("m_curve_ch20", (tnx - irx).diff(20))
    for k, t in (("m_dxy", "DX-Y.NYB"), ("m_oil", "CL=F"), ("m_cu", "HG=F"), ("m_gold", "GC=F"), ("m_krw", "KRW=X")):
        s = c[t]
        put(k + "_r1", s.pct_change()); put(k + "_r5", s.pct_change(5)); put(k + "_ma20", s / s.rolling(20).mean() - 1)
    hyg, lqd, tlt = c["HYG"], c["LQD"], c["TLT"]
    put("m_hy_r5", hyg.pct_change(5)); put("m_hy_tlt20", (hyg / tlt).pct_change(20)); put("m_hy_lqd20", (hyg / lqd).pct_change(20))
    return out


def record(F, feats, session, fomc, fit_predict, signal, cutoff):
    """오늘 세션 그림자 예측을 매수 시각 전까지 기록. 실패해도 추천 계산은 계속."""
    try:
        M = macro_feats(F.index)
        F2 = F.join(M)
        tr = F2["L_oc"].notna() & (F2.index < F2.index[-1])
        te = F2.index == F2.index[-1]
        p = float(fit_predict(F2, feats + list(M.columns), tr, te)[0][0])
    except Exception as e:  # noqa
        print("그림자 기록 생략:", e)
        return
    s = int(signal(np.array([p]))[0])
    pick = "관망" if (s == 0 or fomc) else ("SOXL" if s > 0 else "SOXS")
    now = pd.Timestamp.now(tz="Asia/Seoul")
    if now >= cutoff(session, "reg"):
        return
    cols = ["session", "idea", "pick", "prob", "generated"]
    log = pd.read_csv(LOG, dtype=str) if os.path.exists(LOG) else pd.DataFrame(columns=cols)
    key = (log["session"] == f"{session:%Y-%m-%d}") & (log["idea"] == "macro_reg")
    log = log[~key]
    row = pd.DataFrame([[f"{session:%Y-%m-%d}", "macro_reg", pick, f"{p:.3f}", now.strftime("%Y-%m-%d %H:%M")]], columns=cols)
    pd.concat([log, row]).sort_values(["session", "idea"]).to_csv(LOG, index=False)
    print(f"  그림자({NAME}): {pick} ({p*100:.1f}%)")


def summary(live, ret):
    """그림자 vs 실제 추천(같은 세션, 결과가 나온 날만). ret: 세션별 SOXL 시가→종가 수익률."""
    if not os.path.exists(LOG):
        return None
    sh = pd.read_csv(LOG, dtype=str)
    sh = sh[sh["idea"] == "macro_reg"]
    lv = live[live["mode"] == "reg"][["session", "pick"]].rename(columns={"pick": "base"})
    m = sh.merge(lv, on="session", how="left")

    def score(col):
        n = w = 0
        for d, pk in zip(m["session"], m[col]):
            r = ret.get(pd.Timestamp(d))
            if pk not in ("SOXL", "SOXS") or r is None or pd.isna(r):
                continue
            n += 1; w += int((r > 0) == (pk == "SOXL"))
        return {"trades": n, "hit": w}

    done = sum(1 for d in m["session"] if ret.get(pd.Timestamp(d)) is not None and not pd.isna(ret.get(pd.Timestamp(d))))
    return {"name": NAME, "since": m["session"].min() if len(m) else None, "days": done,
            "shadow": score("pick"), "base": score("base"),
            "recent": m.tail(10)[["session", "pick", "base"]].fillna("").to_dict("records")}
