"""추천 생성: 워크포워드 백테스트 + 오늘 밤 추천 + 이유 -> site/data.json, site/index.html

실행:  python build.py   (먼저 python fetch_data.py 로 데이터 갱신)
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine as E  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(ROOT, "site")
os.makedirs(SITE, exist_ok=True)

THRESH = 0.05          # 확신 기준: 확률 55% 이상 SOXL / 45% 이하 SOXS (개발 구간에서 선택)
STRONG = 0.09          # 강한 신호: 59% 이상 / 41% 이하
START = "2014-01-01"   # 워크포워드 시작
HOLDOUT = "2025-12-08" # 이 날짜 이후는 로직 선택에 쓰지 않은 시험 구간

LABEL = {
    "SOXX": "반도체 ETF(SOXX)", "IDX_SOX": "필라델피아 반도체지수", "SMH": "반도체 ETF(SMH)",
    "QQQ": "나스닥100(QQQ)", "SPY": "S&P500(SPY)", "NVDA": "엔비디아", "TSM": "TSMC(ADR)",
    "AMD": "AMD", "AVGO": "브로드컴", "MU": "마이크론", "SOXL": "SOXL",
    "IDX_KS11": "코스피", "005930_KS": "삼성전자", "000660_KS": "SK하이닉스",
    "IDX_N225": "닛케이", "IDX_TWII": "대만 가권", "2330_TW": "TSMC(대만)",
}
SUFFIX = {
    "r1": "전일 등락", "r2": "2일 등락", "r3": "3일 등락", "r5": "5일 등락", "r10": "10일 등락",
    "r20": "20일 등락", "ma5": "5일선 대비", "ma20": "20일선 대비", "ma50": "50일선 대비",
    "ma200": "200일선 대비", "rsi": "RSI", "vol20": "20일 변동성", "range1": "전일 변동폭",
    "clpos": "전일 종가 위치", "oc": "오늘 장중 등락",
}


def label(f):
    if f == "vix": return "VIX 공포지수"
    if f == "vix_ch": return "VIX 전일 변화"
    if f == "vix_ma": return "VIX 20일 평균 대비"
    if f == "tnx_ch": return "미 10년물 금리 변화"
    if f == "dow": return "요일"
    if f == "gap_L": return "SOXL 시초가 갭"
    k, s = f.rsplit("_", 1)
    name = LABEL.get(k, k)
    if k in ("IDX_KS11", "005930_KS", "000660_KS", "IDX_N225", "IDX_TWII", "2330_TW") and s == "r1":
        return f"{name} 오늘 등락"
    return f"{name} {SUFFIX.get(s, s)}"


def fmt_val(f, v):
    if pd.isna(v): return "-"
    if f in ("vix",) or f.endswith("_rsi"): return f"{v:.1f}"
    if f == "dow": return "월화수목금토일"[int(v)]
    if f.endswith("_clpos"): return f"{v*100:.0f}%"
    if f == "tnx_ch": return f"{v:+.2f}%p"
    return f"{v*100:+.2f}%"


def fit_predict(F, feats, train_mask, pred_mask, with_reason=False):
    import lightgbm as lgb
    X = F[feats].replace([np.inf, -np.inf], np.nan)
    y = (F["L_oc"] > 0).astype(int)
    Xtr = X[train_mask]; ok = Xtr.notna().mean(axis=1) > 0.8
    Xtr, ytr = Xtr[ok], y[train_mask][ok]
    med = Xtr.median()
    m = lgb.LGBMClassifier(n_estimators=200, learning_rate=0.03, num_leaves=7, min_child_samples=80,
                           subsample=0.8, subsample_freq=1, colsample_bytree=0.6, reg_lambda=5.0,
                           random_state=7, verbose=-1)
    w = F["L_oc"].abs()[train_mask][ok]
    m.fit(Xtr.fillna(med), ytr, sample_weight=w.clip(upper=w.quantile(0.95)))  # 큰 움직임에 가중
    Xp = X[pred_mask].fillna(med)
    p = m.predict_proba(Xp)[:, 1]
    reasons = None
    if with_reason:
        contrib = m.booster_.predict(Xp, pred_contrib=True)[:, :-1]
        reasons = []
        for i in range(len(Xp)):
            order = np.argsort(-np.abs(contrib[i]))[:4]
            reasons.append([{"name": label(feats[j]), "value": fmt_val(feats[j], X[pred_mask].iloc[i, j]),
                             "dir": "SOXL" if contrib[i][j] > 0 else "SOXS",
                             "w": round(float(abs(contrib[i][j])), 3)} for j in order])
    return p, reasons


def walk(F, feats):
    prob = pd.Series(np.nan, index=F.index)
    reasons = {}
    edges = list(pd.date_range(START, F.index[-1] + pd.Timedelta(days=1), freq="MS"))
    edges.append(F.index[-1] + pd.Timedelta(days=1))
    recent = F.index[-1] - pd.Timedelta(days=800)
    for a, b in zip(edges[:-1], edges[1:]):
        tr = (F.index < a) & F["L_oc"].notna()
        te = (F.index >= a) & (F.index < b)
        if te.sum() == 0:
            continue
        p, r = fit_predict(F, feats, tr, te, with_reason=(a >= recent))
        prob[te] = p
        if r:
            for d, rr in zip(F.index[te], r):
                reasons[d] = rr
    # 자가학습: 마지막(오늘 밤) 예측은 어제까지 확정된 모든 결과로 다시 학습
    tr = F["L_oc"].notna() & (F.index < F.index[-1])
    te = F.index == F.index[-1]
    p, r = fit_predict(F, feats, tr, te, with_reason=True)
    prob[te] = p
    reasons[F.index[-1]] = r[0]
    return prob, reasons


LOG = os.path.join(ROOT, "live_log.csv")
CUTOFF = {"pre": "20:30", "reg": "23:59"}


def update_live_log(session, mode, pick, prob):
    """실전 예측 기록: 매수 시각 전까지의 마지막 예측만 남긴다(사후 수정 불가)."""
    now = pd.Timestamp.now(tz="Asia/Seoul")
    cut = pd.Timestamp(f"{session:%Y-%m-%d} {CUTOFF[mode]}").tz_localize("Asia/Seoul")
    cols = ["session", "mode", "pick", "prob", "generated"]
    log = pd.read_csv(LOG, dtype=str) if os.path.exists(LOG) else pd.DataFrame(columns=cols)
    if now >= cut:
        return log
    key = (log["session"] == f"{session:%Y-%m-%d}") & (log["mode"] == mode)
    log = log[~key]
    row = pd.DataFrame([[f"{session:%Y-%m-%d}", mode, pick, f"{prob:.3f}", now.strftime("%Y-%m-%d %H:%M")]], columns=cols)
    log = pd.concat([log, row]).sort_values(["session", "mode"])
    log.to_csv(LOG, index=False)
    return log


def signal(p):
    return np.where(p > 0.5 + THRESH, 1, np.where(p < 0.5 - THRESH, -1, 0))


def summarize(days, since=None, until=None):
    d = [x for x in days if x["pnl"] is not None and x["pick"] != "관망"
         and (since is None or x["date"] >= since) and (until is None or x["date"] < until)]
    allp = [x for x in days if x["pnl"] is not None and (since is None or x["date"] >= since)
            and (until is None or x["date"] < until)]
    if not d:
        return None
    pn = np.array([x["pnl"] for x in d])
    eq = np.cumsum(pn)
    return {"trades": len(d), "days": len(allp), "hit": round(float(np.mean([x["hit"] for x in d])) * 100, 1),
            "pnl": round(float(pn.sum()), 1), "avg": round(float(pn.mean()), 2),
            "mdd": round(float((eq - np.maximum.accumulate(eq)).min()), 1)}


def main():
    session = E.target_session()
    F, fp, fr = E.build_frame(session)
    # 오늘 밤 정규장 모드용 갭: 최신 프리마켓 가격으로 잠정 계산
    pm_note = None
    try:
        from prem import load_h
        h = load_h("SOXL")
        prev = E.load_daily("SOXL")
        prev_close = prev[prev.index < session]["Close"].iloc[-1]
        last = h[h.index.tz_localize(None).normalize() == session]
        if len(last):
            F.loc[session, "gap_L"] = last["Close"].iloc[-1] / prev_close - 1
            pm_note = str(last.index[-1])
    except Exception as e:  # noqa
        print("프리마켓 갭 계산 생략:", e)

    from prem import pre_returns
    L = pre_returns("SOXL"); S = pre_returns("SOXS")
    P = pd.DataFrame({"L_pre": L.ret, "S_pre": S.ret, "L_b": L.buy, "L_s": L.sell, "S_b": S.buy, "S_s": S.sell}).dropna()
    DL, DS = E.load_daily("SOXL"), E.load_daily("SOXS")

    # 주문 가이드용 최신 시세(계산 시점)와 환율
    quote = {}
    try:
        from prem import load_h
        for t in ("SOXL", "SOXS"):
            h = load_h(t)
            quote[t] = {"price": round(float(h["Close"].iloc[-1]), 2),
                        "time": h.index[-1].tz_convert("Asia/Seoul").strftime("%m/%d %H:%M")}
        fx = E.load_daily("KRW=X")
        quote["krw"] = round(float(fx["Close"].iloc[-1]), 1)
    except Exception as e:  # noqa
        print("시세 정보 생략:", e)
    out = {"session": session.strftime("%Y-%m-%d"), "quote": quote, "generated": pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d %H:%M"),
           "thresh": THRESH, "strong": STRONG, "holdout": HOLDOUT, "cost": E.COST, "stake": E.STAKE, "modes": {}}
    for mode, feats in (("pre", fp), ("reg", fr)):
        print("모드", mode, "워크포워드 중...")
        prob, reasons = walk(F, feats)
        sig = signal(prob.fillna(0.5))
        days = []
        for i, d in enumerate(F.index):
            if pd.isna(prob[d]):
                continue
            s = int(sig[i])
            pick = "SOXL" if s > 0 else "SOXS" if s < 0 else "관망"
            bp = spx = None
            if mode == "pre" and d in P.index:
                rl, rs, src = P.at[d, "L_pre"], P.at[d, "S_pre"], "실제"
                if s:
                    k = "L" if s > 0 else "S"
                    bp, spx = P.at[d, k + "_b"], P.at[d, k + "_s"]
            elif mode == "pre" and len(P) and d > P.index[-1]:
                rl, rs, src = np.nan, np.nan, "대기"   # 08:00 매도 전
            else:
                if s:
                    dd = DL if s > 0 else DS
                    if d in dd.index:
                        bp, spx = dd.at[d, "Open"], dd.at[d, "Close"]
                rl, rs, src = F.at[d, "L_oc"], F.at[d, "S_oc"], "근사" if mode == "pre" else "실제"
            pnl = hit = None
            if not pd.isna(rl):
                r = rl if s > 0 else rs if s < 0 else 0.0
                pnl = round((r - (E.COST if s else 0)) * E.STAKE / 1e4, 1)
                hit = bool(np.sign(rl) == s) if s else None
            days.append({"date": d.strftime("%Y-%m-%d"), "pick": pick, "prob": round(float(prob[d]), 3),
                         "pnl": pnl, "hit": hit, "src": src,
                         "strong": bool(abs(prob[d] - 0.5) >= STRONG),
                         "bp": None if bp is None or pd.isna(bp) else round(float(bp), 2),
                         "sp": None if spx is None or pd.isna(spx) else round(float(spx), 2),
                         "lret": None if pd.isna(rl) else round(float(rl) * 100, 2),
                         "sret": None if pd.isna(rs) else round(float(rs) * 100, 2),
                         "reasons": reasons.get(d)})
        strong = [x for x in days if x["strong"]]
        stats = {"dev": summarize(days, START, HOLDOUT), "hold": summarize(days, HOLDOUT),
                 "dev_strong": summarize(strong, START, HOLDOUT), "hold_strong": summarize(strong, HOLDOUT),
                 "last12m": summarize(days, (session - pd.Timedelta(days=365)).strftime("%Y-%m-%d"))}
        yearly = {}
        for y in range(2014, session.year + 1):
            yearly[y] = summarize(days, f"{y}-01-01", f"{y+1}-01-01")
        recent = [x for x in days if x["date"] >= (session - pd.Timedelta(days=760)).strftime("%Y-%m-%d")]
        out["modes"][mode] = {"days": recent, "stats": stats, "yearly": yearly,
                              "pm_note": pm_note if mode == "reg" else None}
        t = days[-1]
        live = update_live_log(session, mode, t["pick"], t["prob"])
        out["modes"][mode]["live"] = [r for r in live[live["mode"] == mode].to_dict("records")]
        print(f"  {t['date']} 추천: {t['pick']} (SOXL 상승확률 {t['prob']*100:.1f}%)")
        print("  개발:", stats["dev"]); print("  시험:", stats["hold"])

    with open(os.path.join(SITE, "data.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    tpl = open(os.path.join(ROOT, "template.html"), encoding="utf-8").read()
    html = tpl.replace("/*__DATA__*/null", json.dumps(out, ensure_ascii=False))
    with open(os.path.join(SITE, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    print("완료:", os.path.join(SITE, "index.html"))


if __name__ == "__main__":
    main()
