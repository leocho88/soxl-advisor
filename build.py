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
BEAR_MA200 = None     # 12/18: 하락장 관망 규칙(-0.10이면 SOXL이 200일선보다 10% 넘게 아래일 때 관망). 지금 -60%대라 켜면 몇 달 내내 관망 → 레오 결정 전까지 끔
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


# ---- SOXX 프리마켓 갭 보정 (20:30 방식 전용) ----
# 12/9 검증(2025-01~2026-12, 매달 다시 학습): 같은 거래 수에서 적중 54.0%→57.7%, 손익 +308→+435만원, 두 해 모두 개선.
GX_HOUR = "20:00"   # 백테스트는 20:00 KST까지 알려진 SOXX 가격, 실전은 계산 시점의 최신 가격


def soxx_premarket_gap():
    """세션별 (20:00 KST까지의 SOXX 최신가 / 전일 정규장 종가 - 1)."""
    from prem import load_h
    h = load_h("SOXX")
    close = E.load_daily("SOXX")["Close"].dropna()
    out = {}
    for day, g in h.groupby(h.index.date):
        d = pd.Timestamp(day)
        bt = pd.Timestamp(f"{day.isoformat()} {GX_HOUR}").tz_localize("Asia/Seoul").tz_convert("America/New_York")
        k = g[(g.index < bt) & (g.index.hour >= 4)]
        prev = close[close.index < d]
        if len(k) and len(prev):
            out[d] = k["Close"].iloc[-1] / prev.iloc[-1] - 1
    return pd.Series(out, dtype=float)


def adjust_pre(prob, ret, gx):
    """모델 확률(logit)과 SOXX 프리마켓 갭을 로지스틱으로 합침. 매달 그 전까지의 실제 20:30→08:00 결과로 학습."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    df = pd.DataFrame({"p": prob, "g": gx, "r": ret})
    ok = df["p"].notna() & df["g"].notna()
    out = prob.copy()
    if ok.sum() < 300:
        return out, None
    lg = lambda p: np.log(p / (1 - p))
    X = np.c_[lg(df["p"].clip(0.05, 0.95)), df["g"].clip(-0.15, 0.15)]
    y = (df["r"] > 0).astype(int).values
    lab = ok & df["r"].notna()
    first = df.index[ok][0] + pd.Timedelta(days=365)
    edges = list(pd.date_range(first.to_period("M").to_timestamp(), df.index[-1] + pd.Timedelta(days=1), freq="MS"))
    edges.append(df.index[-1] + pd.Timedelta(days=1))
    mk = lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.3))
    for a, b in zip(edges[:-1], edges[1:]):
        tr = (lab & (df.index < a)).values
        te = (ok & (df.index >= a) & (df.index < b)).values
        if te.sum() and tr.sum() >= 200:
            out[te] = mk().fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    last = df.index[-1]
    if ok[last]:   # 자가학습: 오늘 밤은 어제까지 결과 전부로
        tr = (lab & (df.index < last)).values
        out[last] = mk().fit(X[tr], y[tr]).predict_proba(X[-1:])[:, 1][0]
    return out, (float(gx[last]) if ok[last] else None)


LOG = os.path.join(ROOT, "live_log.csv")
EVENT_NAMES = {"FOMC": "FOMC 금리 발표", "CPI": "미국 물가(CPI) 발표", "NVDA": "엔비디아 실적 발표", "PPI": "미국 생산자물가(PPI) 발표"}


def load_events(index):
    """큰 일정 → 모드별 해당 세션. 엔비디아는 장 마감 후 발표라 20:30 방식은 그날 밤, 정규장은 다음 거래일."""
    p = os.path.join(ROOT, "events.csv")
    out = {"pre": {}, "reg": {}}
    if not os.path.exists(p):
        return out
    ev = pd.read_csv(p)
    for d, e in zip(pd.to_datetime(ev["date"]), ev["event"]):
        out["pre"].setdefault(d, set()).add(e)
        if e == "NVDA":
            nd = index[index > d]
            d = nd[0] if len(nd) else d + pd.offsets.BDay(1)
        out["reg"].setdefault(d, set()).add(e)
    return out


def cutoff(session, mode):
    """매수 시각(KST). 20:30 방식은 20:30, 정규장은 뉴욕 09:30 개장(서머타임 자동 반영)."""
    if mode == "pre":
        return pd.Timestamp(f"{session:%Y-%m-%d} 20:30").tz_localize("Asia/Seoul")
    return pd.Timestamp(f"{session:%Y-%m-%d} 09:30").tz_localize("America/New_York").tz_convert("Asia/Seoul")


def update_live_log(session, mode, pick, prob, px=None):
    """실전 예측 기록: 매수 시각 전까지의 마지막 예측만 남긴다(사후 수정 불가).
    px: 그 계산 때 매수 지정가 기준으로 보여 준 시세 {"price","time"} → 매수 시각 뒤에도 화면에 그대로 고정."""
    now = pd.Timestamp.now(tz="Asia/Seoul")
    cut = cutoff(session, mode)
    cols = ["session", "mode", "pick", "prob", "generated", "px", "px_time"]
    log = pd.read_csv(LOG, dtype=str) if os.path.exists(LOG) else pd.DataFrame(columns=cols)
    for c in cols:
        if c not in log.columns:
            log[c] = None
    if now >= cut:
        return log
    key = (log["session"] == f"{session:%Y-%m-%d}") & (log["mode"] == mode)
    log = log[~key]
    row = pd.DataFrame([[f"{session:%Y-%m-%d}", mode, pick, f"{prob:.3f}", now.strftime("%Y-%m-%d %H:%M"),
                         f"{px['price']:.2f}" if px else None, px["time"] if px else None]], columns=cols)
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


NEWS_EN = "https://news.google.com/rss/search?q=" + "(NVIDIA OR semiconductor OR SOXL OR TSMC) when:2d" + "&hl=en-US&gl=US&ceid=US:en"
NEWS_KO = "https://news.google.com/rss/search?q=" + "(엔비디아 OR 반도체 OR SOXL) when:2d" + "&hl=ko&gl=KR&ceid=KR:ko"


def news(limit=40):
    """참고 뉴스(추천 계산엔 안 씀): 구글 뉴스 RSS(한·영) + 야후 종목 뉴스. 제목·출처·링크·시각만."""
    import urllib.request, urllib.parse, email.utils, xml.etree.ElementTree as ET
    items = []

    def rss(url, lang):
        q = url.split("?q=", 1)
        url = q[0] + "?q=" + urllib.parse.quote(q[1].split("&", 1)[0]) + "&" + q[1].split("&", 1)[1]
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 soxl-advisor"})
        root = ET.fromstring(urllib.request.urlopen(req, timeout=20).read())
        for it in root.iter("item"):
            t = (it.findtext("title") or "").strip()
            src = (it.findtext("source") or "").strip()
            if src and t.endswith(" - " + src):
                t = t[: -len(src) - 3]
            try:
                at = int(email.utils.parsedate_to_datetime(it.findtext("pubDate")).timestamp())
            except Exception:  # noqa
                continue
            items.append({"t": t, "s": src, "u": it.findtext("link") or "", "at": at, "lang": lang})

    for url, lang in ((NEWS_KO, "ko"), (NEWS_EN, "en")):
        try:
            rss(url, lang)
        except Exception as e:  # noqa
            print("뉴스 RSS 생략:", lang, e)
    try:
        import yfinance as yf
        for tk in ("NVDA", "SOXL", "TSM"):
            for n in (yf.Ticker(tk).news or [])[:10]:
                c = n.get("content", n)
                t = c.get("title") or ""
                u = (c.get("canonicalUrl") or {}).get("url") or c.get("link") or ""
                at = c.get("pubDate") or c.get("providerPublishTime")
                at = int(pd.Timestamp(at).timestamp()) if isinstance(at, str) else int(at or 0)
                src = (c.get("provider") or {}).get("displayName") or c.get("publisher") or "Yahoo"
                if t and u and at:
                    items.append({"t": t, "s": src, "u": u, "at": at, "lang": "en"})
    except Exception as e:  # noqa
        print("야후 뉴스 생략:", e)
    now = pd.Timestamp.now(tz="UTC").timestamp()
    seen, out = set(), []
    for x in sorted(items, key=lambda x: -x["at"]):
        k = x["t"].lower()[:60]
        if k in seen or now - x["at"] > 3 * 86400 or not x["u"].startswith("https://"):
            continue
        seen.add(k); out.append(x)
    print(f"참고 뉴스 {len(out[:limit])}건")
    return out[:limit]


def intraday(days=5):
    """차트 탭 예비 데이터: SOXL 5분봉(프리·정규·애프터) 최근 며칠. 앱에선 실시간으로 다시 받음."""
    try:
        h = pd.read_csv(os.path.join(E.DATA, "m5m_SOXL.csv"), index_col=0)
        h.index = pd.to_datetime(h.index, utc=True)
        h = h[h.index >= h.index[-1] - pd.Timedelta(days=days)].dropna(subset=["Close"])
        return {"src": "yahoo", "t": [int(x.timestamp()) for x in h.index], "c": [round(float(v), 3) for v in h["Close"]]}
    except Exception as e:  # noqa
        print("차트 데이터 생략:", e)
        return None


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
    out = {"session": session.strftime("%Y-%m-%d"), "quote": quote, "intraday": intraday(), "news": news(), "generated": pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d %H:%M"),
           "thresh": THRESH, "strong": STRONG, "holdout": HOLDOUT, "cost": E.COST, "stake": E.STAKE, "modes": {}}
    EVENTS = load_events(F.index)
    for mode, feats in (("pre", fp), ("reg", fr)):
        print("모드", mode, "워크포워드 중...")
        prob, reasons = walk(F, feats)
        if mode == "pre":
            try:
                base = prob.copy()
                prob, gnow = adjust_pre(prob, P["L_pre"], soxx_premarket_gap().reindex(F.index))
                last_d = F.index[-1]
                if gnow is not None and reasons.get(last_d) is not None:
                    reasons[last_d] = [{"name": "SOXX 프리마켓 등락", "value": f"{gnow*100:+.2f}%",
                                        "dir": "SOXL" if prob[last_d] >= base[last_d] else "SOXS",
                                        "w": round(abs(float(prob[last_d] - base[last_d])), 3)}] + reasons[last_d][:3]
                print(f"  SOXX 프리마켓 보정: 오늘 갭 {gnow}, {base[last_d]:.3f} → {prob[last_d]:.3f}")
            except Exception as e:  # noqa
                print("SOXX 프리마켓 보정 생략:", e)
        sig = signal(prob.fillna(0.5))
        # 12/9 검증: FOMC 날 적중률 2017년 이후 22~36%(두 방식 모두, 개발·시험 구간 모두) → 그날은 관망
        evm = EVENTS[mode]
        skip = {}
        for i, d in enumerate(F.index):
            if "FOMC" in evm.get(d, ()):
                sig[i] = 0
        # 12/18 빗나간 날 분석: ① SOXL이 200일선보다 10% 넘게 아래(하락장)면 적중 48~50% → 두 방식 모두 관망
        #   ② 20:30 방식은 신호가 전날 SOXL 등락과 같은 방향(추격)이면 적중·손익이 나빠서 관망. 5개 기간 중 4개에서 개선
        ma200, r1 = F["SOXL_ma200"], F["SOXL_r1"]
        for i, d in enumerate(F.index):
            if not sig[i]:
                continue
            if BEAR_MA200 is not None and ma200.iloc[i] < BEAR_MA200:
                sig[i] = 0; skip[d] = "하락장(200일선 아래)이라 쉬어요"
            elif mode == "pre" and np.sign(r1.iloc[i]) == sig[i]:
                sig[i] = 0; skip[d] = "어제와 같은 방향(추격)이라 쉬어요"
        # 실전 기록이 있는 지난 날은 그날 실제로 보여 준 추천으로 표시(재계산값으로 바꿔치기하지 않음)
        lv = {}
        if os.path.exists(LOG):
            lg_ = pd.read_csv(LOG, dtype=str)
            for _, r_ in lg_[lg_["mode"] == mode].iterrows():
                lv[pd.Timestamp(r_["session"])] = (r_["pick"], float(r_["prob"]))
        days = []
        for i, d in enumerate(F.index):
            if pd.isna(prob[d]):
                continue
            s = int(sig[i])
            live_day = d < session and d in lv
            if live_day:
                s = {"SOXL": 1, "SOXS": -1}.get(lv[d][0], 0)
                prob[d] = lv[d][1]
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
                pnl = round((r - (E.COST if s else 0)) * E.STAKE, 1)   # 달러
                hit = bool(np.sign(rl) == s) if s else None
            days.append({"date": d.strftime("%Y-%m-%d"), "pick": pick, "prob": round(float(prob[d]), 3),
                         "pnl": pnl, "hit": hit, "src": src,
                         "strong": bool(abs(prob[d] - 0.5) >= STRONG), "live": bool(live_day),
                         "events": [EVENT_NAMES.get(e, e) for e in sorted(evm.get(d, ()))],
                         "bp": None if bp is None or pd.isna(bp) else round(float(bp), 2),
                         "sp": None if spx is None or pd.isna(spx) else round(float(spx), 2),
                         "lret": None if pd.isna(rl) else round(float(rl) * 100, 2),
                         "sret": None if pd.isna(rs) else round(float(rs) * 100, 2),
                         "skip": skip.get(d), "reasons": reasons.get(d)})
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
        live = update_live_log(session, mode, t["pick"], t["prob"], quote.get(t["pick"]))
        # 매수 시각이 지난 뒤 다시 계산돼도, 화면에는 매수 시각 전에 낸 추천을 그대로 보여 줌
        row = live[(live["session"] == f"{session:%Y-%m-%d}") & (live["mode"] == mode)]
        if len(row) and pd.Timestamp.now(tz="Asia/Seoul") >= cutoff(session, mode):
            t["pick"], t["prob"] = row["pick"].iloc[0], float(row["prob"].iloc[0])
            t["strong"] = bool(abs(t["prob"] - 0.5) >= STRONG)
            # 매수 시각이 지나면 매수 지정가는 그 전에 기록한 시세로 고정(새 시세로 계속 바뀌지 않게)
            px, pxt = row["px"].iloc[0] if "px" in row else None, row["px_time"].iloc[0] if "px_time" in row else None
            t["buy_px"] = {"price": float(px), "time": str(pxt), "fixed": True} if isinstance(px, str) and px else {"fixed": True}
        out["modes"][mode]["live"] = [{k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items()}
                                      for r in live[live["mode"] == mode].to_dict("records")]
        if mode == "reg":
            import shadow
            shadow.record(F, feats, session, "FOMC" in evm.get(session, ()), fit_predict, signal, cutoff)
            try:
                out["shadow"] = shadow.summary(live, F["L_oc"].to_dict())
            except Exception as e:  # noqa
                print("그림자 요약 생략:", e)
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
