"""SOXL/SOXS 추천 + 백테스트 엔진.

용어
- 세션 D: 미국 거래일 D. 한국시간으로 D일 밤 ~ D+1일 아침.
- 프리마켓 모드(앱 방식): D일 20:30 KST(미국 프리마켓)에 매수, D+1일 08:00 KST(애프터마켓)에 매도.
  장기 백테스트에서는 정규장 시가→종가 수익률로 근사하고, 최근 2년은 시간봉 실제 가격으로 검증.
- 정규장 모드: 세션 D 정규장 시가(23:30/22:30 KST) 매수 → 같은 날 종가(06:00/05:00 KST) 매도.
결정 시점에 쓸 수 있는 정보만 사용: 미국 D-1 종가까지, 아시아 D일 종가, (정규장 모드) D일 시가 갭.
"""
from __future__ import annotations

import os
import numpy as np
import warnings
warnings.filterwarnings("ignore")
import pandas as pd

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
STAKE = 1_500              # 1회 매수 금액(달러). 모든 손익은 SOXL·SOXS 거래 통화인 달러로 계산
COST = 0.0035              # 왕복 비용 0.35%: 토스 수수료 0.1%×2 + 호가 스프레드·슬리피지(12/22 호가 점검: 프리마켓 SOXL 스프레드 중앙값 0.08%)


def safe(t):
    return t.replace("^", "IDX_").replace("=", "_").replace(".", "_")


def load_daily(t):
    p = os.path.join(DATA, f"daily_{safe(t)}.csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p)
    df["Date"] = pd.to_datetime(df["Date"].astype(str).str[:10])
    df = df.set_index("Date").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    # yfinance의 OHLC는 이미 분할 보정됨(배당 보정 Adj Close는 일부 종목에서 깨져 있어 사용 안 함)
    for c in ("Open", "High", "Low", "Close"):
        df["a" + c] = df[c]
    df = df[df["Close"] > 0]
    return df


def rsi(s, n=14):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


US_FEATS = ["SOXX", "^SOX", "SMH", "QQQ", "SPY", "NVDA", "TSM", "AMD", "AVGO", "MU", "SOXL"]
ASIA = ["^KS11", "005930.KS", "000660.KS", "^N225", "^TWII", "2330.TW"]


def target_session(now=None):
    """오늘 밤(KST) 시작하는 미국 세션 날짜. KST 06시 이전이면 진행 중인 전날 세션."""
    now = now or pd.Timestamp.now(tz="Asia/Seoul")
    d = now.normalize().tz_localize(None)
    if now.hour < 6:
        d -= pd.Timedelta(days=1)
    while d.dayofweek >= 5 or d in us_holidays(d.year):
        d += pd.Timedelta(days=1)
    return d


def _nth_weekday(y, m, wd, n):
    """n번째(음수면 뒤에서) 요일 wd(월=0)."""
    if n > 0:
        d = pd.Timestamp(y, m, 1)
        d += pd.Timedelta(days=(wd - d.dayofweek) % 7)
        return d + pd.Timedelta(weeks=n - 1)
    d = pd.Timestamp(y, m, 1) + pd.offsets.MonthEnd(0)
    return d - pd.Timedelta(days=(d.dayofweek - wd) % 7)


def _observed(d):
    return d - pd.Timedelta(days=1) if d.dayofweek == 5 else d + pd.Timedelta(days=1) if d.dayofweek == 6 else d


def _easter(y):
    a = y % 19; b, c = divmod(y, 100); d, e = divmod(b, 4); f = (b + 8) // 25; g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30; i, k = divmod(c, 4); l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451; mo, da = divmod(h + l - 7 * m + 114, 31)
    return pd.Timestamp(y, mo, da + 1)


def us_holidays(y):
    """뉴욕증시 휴장일(정규 규칙). 토요일 새해는 대체 휴일 없음."""
    h = {_nth_weekday(y, 1, 0, 3), _nth_weekday(y, 2, 0, 3), _easter(y) - pd.Timedelta(days=2),
         _nth_weekday(y, 5, 0, -1), _observed(pd.Timestamp(y, 7, 4)), _nth_weekday(y, 9, 0, 1),
         _nth_weekday(y, 11, 3, 4), _observed(pd.Timestamp(y, 12, 25))}
    ny = pd.Timestamp(y, 1, 1)
    if ny.dayofweek != 5:
        h.add(_observed(ny))
    if _observed(pd.Timestamp(y + 1, 1, 1)).year == y and pd.Timestamp(y + 1, 1, 1).dayofweek != 5:
        h.add(_observed(pd.Timestamp(y + 1, 1, 1)))
    if y >= 2022:
        h.add(_observed(pd.Timestamp(y, 6, 19)))
    return h


def build_frame(session=None):
    session = session if session is not None else target_session()
    soxl, soxs = load_daily("SOXL"), load_daily("SOXS")
    soxl = soxl[soxl.index < session]; soxs = soxs[soxs.index < session]
    idx = soxl.index.intersection(soxs.index).append(pd.DatetimeIndex([session]))
    soxl = soxl.reindex(idx); soxs = soxs.reindex(idx)
    F = pd.DataFrame(index=idx)
    cols = {}
    # 목표: 세션 D의 시가→종가 수익률
    F["L_oc"] = soxl["aClose"] / soxl["aOpen"] - 1
    F["S_oc"] = soxs["aClose"] / soxs["aOpen"] - 1
    F["L_cc"] = soxl["aClose"].pct_change()
    F["gap_L"] = soxl["aOpen"] / soxl["aClose"].shift(1) - 1   # 정규장 모드에서만 사용 가능

    feats_pre = []   # 프리마켓(20:30 KST) 시점에 아는 정보
    for t in US_FEATS:
        d = load_daily(t)
        if d is None:
            continue
        d = d[d.index < session]
        c = d["aClose"].reindex(idx).ffill()
        k = safe(t)
        # D-1 종가까지의 정보만 -> shift(1)
        for n in (1, 2, 3, 5, 10, 20):
            F[f"{k}_r{n}"] = c.pct_change(n).shift(1)
            feats_pre.append(f"{k}_r{n}")
        for n in (5, 20, 50, 200):
            F[f"{k}_ma{n}"] = (c / c.rolling(n).mean() - 1).shift(1)
            feats_pre.append(f"{k}_ma{n}")
        F[f"{k}_rsi"] = rsi(c).shift(1)
        F[f"{k}_vol20"] = c.pct_change().rolling(20).std().shift(1)
        hi = d["aHigh"].reindex(idx).ffill(); lo = d["aLow"].reindex(idx).ffill()
        F[f"{k}_range1"] = ((hi - lo) / c).shift(1)
        F[f"{k}_clpos"] = ((c - lo) / (hi - lo)).shift(1)   # 전일 종가의 일중 위치
        feats_pre += [f"{k}_rsi", f"{k}_vol20", f"{k}_range1", f"{k}_clpos"]
    vix = load_daily("^VIX")
    if vix is not None:
        vix = vix[vix.index < session]
        v = vix["Close"].reindex(idx).ffill()
        F["vix"] = v.shift(1); F["vix_ch"] = v.pct_change().shift(1)
        F["vix_ma"] = (v / v.rolling(20).mean() - 1).shift(1)
        feats_pre += ["vix", "vix_ch", "vix_ma"]
    tnx = load_daily("^TNX")
    if tnx is not None:
        tnx = tnx[tnx.index < session]
        v = tnx["Close"].reindex(idx).ffill()
        F["tnx_ch"] = v.diff().shift(1); feats_pre.append("tnx_ch")
    # 아시아: D일 종가는 미국 D 세션 전에 확정 -> shift 없이, 단 D 이하 최신값
    for t in ASIA:
        d = load_daily(t)
        if d is None:
            continue
        d = d[d.index <= session]
        c = d["aClose"]
        o = d["aOpen"]
        k = safe(t)
        r1 = c.pct_change()
        allidx = c.index.union(idx)
        r1u = r1.reindex(allidx).ffill().reindex(idx)
        fresh = pd.Series(idx.isin(c.index), index=idx).astype(float)
        F[f"{k}_r1"] = r1u.where(fresh == 1, 0.0)        # 오늘 장이 없으면 0
        F[f"{k}_r5"] = c.pct_change(5).reindex(allidx).ffill().reindex(idx)
        F[f"{k}_oc"] = (c / o - 1).reindex(allidx).ffill().reindex(idx).where(fresh == 1, 0.0)
        feats_pre += [f"{k}_r1", f"{k}_r5", f"{k}_oc"]
    F["dow"] = idx.dayofweek
    F["month"] = idx.month
    feats_pre += ["dow"]
    feats_reg = feats_pre + ["gap_L"]
    F = F.iloc[1:]
    return F, feats_pre, feats_reg


# ---------------- 전략 ----------------
# 각 전략은 (F, feats) -> pd.Series of {+1: SOXL, -1: SOXS, 0: 관망}

def s_always_long(F, X, **k):
    return pd.Series(1, index=F.index)


def s_always_short(F, X, **k):
    return pd.Series(-1, index=F.index)


def s_momentum(F, X, col="SOXX_r1", **k):
    return np.sign(F[col]).replace(0, 1)


def s_reversal(F, X, col="SOXX_r1", **k):
    return -np.sign(F[col]).replace(0, 1)


def s_trend(F, X, col="SOXX_ma20", **k):
    return np.sign(F[col]).replace(0, 1)


def s_asia(F, X, **k):
    z = F.get("000660_KS_r1", 0) + F.get("2330_TW_r1", 0) + F.get("005930_KS_r1", 0)
    return np.sign(z).replace(0, 1)


def s_gap(F, X, **k):
    return np.sign(F["gap_L"]).replace(0, 1)


def s_gap_fade(F, X, **k):
    return -np.sign(F["gap_L"]).replace(0, 1)


def walk_forward(F, feats, model="logit", start="2014-01-01", retrain="QS", min_train=750,
                 threshold=0.0, target="L_oc"):
    """확장 윈도우 워크포워드. 각 기간 시작 시점 이전 데이터로만 학습."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    X = F[feats].replace([np.inf, -np.inf], np.nan)
    y = (F[target] > 0).astype(int)
    prob = pd.Series(np.nan, index=F.index)
    edges = pd.date_range(start, F.index[-1] + pd.Timedelta(days=1), freq=retrain)
    edges = list(edges) + [F.index[-1] + pd.Timedelta(days=1)]
    for a, b in zip(edges[:-1], edges[1:]):
        tr = F.index < a
        te = (F.index >= a) & (F.index < b)
        if tr.sum() < min_train or te.sum() == 0:
            continue
        Xtr = X[tr]; ok = Xtr.notna().mean(axis=1) > 0.8
        Xtr = Xtr[ok]; ytr = y[tr][ok]
        med = Xtr.median()
        if model == "logit":
            m = make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=2000))
        elif model == "lgbm":
            import lightgbm as lgb
            m = lgb.LGBMClassifier(n_estimators=200, learning_rate=0.03, num_leaves=7,
                                   min_child_samples=80, subsample=0.8, subsample_freq=1,
                                   colsample_bytree=0.6, reg_lambda=5.0, verbose=-1)
        m.fit(Xtr.fillna(med), ytr)
        prob[te] = m.predict_proba(X[te].fillna(med))[:, 1]
    sig = pd.Series(0, index=F.index)
    sig[prob > 0.5 + threshold] = 1
    sig[prob < 0.5 - threshold] = -1
    sig[prob.isna()] = 0
    return sig, prob


# ---------------- 평가 ----------------

def pnl(F, sig, mode="pre"):
    """1회 거래 손익(원). 관망(0)은 0원."""
    r = np.where(sig > 0, F["L_oc"], np.where(sig < 0, F["S_oc"], 0.0))
    r = pd.Series(r, index=F.index)
    traded = sig != 0
    return (r - COST * traded) * STAKE


def stats(F, sig, since=None, until=None):
    m = pd.Series(True, index=F.index)
    if since:
        m &= F.index >= since
    if until:
        m &= F.index < until
    s = sig[m]; p = pnl(F, sig)[m]
    t = s != 0
    if t.sum() == 0:
        return {}
    right = (np.sign(F["L_oc"][m]) == s)[t]
    eq = p.cumsum()
    dd = (eq - eq.cummax()).min()
    daily = p / STAKE
    return {
        "거래일": int(t.sum()),
        "적중률": round(right.mean() * 100, 1),
        "총손익($)": round(p.sum(), 1),
        "1회평균($)": round(p[t].mean(), 2),
        "최대낙폭($)": round(dd, 1),
        "샤프": round(daily.mean() / daily.std() * np.sqrt(252), 2) if daily.std() > 0 else 0,
    }
