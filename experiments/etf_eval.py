"""SOXL/SOXS 로직이 다른 3배 ETF 쌍에도 통하는지 검증 (앱·추천은 바꾸지 않음).
build.py·engine.py·prem.py 함수를 그대로 쓰고, 읽는 종목만 바꿔 끼움. 규칙·기준값은 전부 고정.
실행: python experiments/etf_eval.py 쌍 시드 결과폴더 pre|reg [same]   (same = 보조지표도 SOXL 것 그대로)
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import numpy as np, pandas as pd
import engine as E, build as B, prem
import lightgbm as lgb

LAB = os.path.join(ROOT, "etflab")
SESSION = pd.Timestamp("2026-12-29")
# 결과를 보기 전에 정한 보조지표. SOXL/SOXS/SOXX 이름은 각 쌍의 상승/하락/기초지수로 읽힘(alias)
PAIRS = {
    "SOXL": ("SOXL", "SOXS", "SOXX", ["SOXX", "^SOX", "SMH", "QQQ", "SPY", "NVDA", "TSM", "AMD", "AVGO", "MU", "SOXL"]),
    "TQQQ": ("TQQQ", "SQQQ", "QQQ", ["SOXX", "^NDX", "SMH", "SPY", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "SOXL"]),
    "SPXL": ("SPXL", "SPXS", "SPY", ["SOXX", "^GSPC", "SMH", "QQQ", "IWM", "AAPL", "MSFT", "NVDA", "AMZN", "JPM", "SOXL"]),
    "TECL": ("TECL", "TECS", "XLK", ["SOXX", "^NDX", "SMH", "QQQ", "SPY", "AAPL", "MSFT", "NVDA", "AVGO", "ORCL", "SOXL"]),
}

def setup(pair, seed=7, same=False):
    lo, sh, un, feats = PAIRS[pair]
    alias = {"SOXL": lo, "SOXS": sh, "SOXX": un}
    def load_daily(t):
        t = alias.get(t, t)
        d = pd.read_csv(f"{LAB}/daily_{E.safe(t)}.csv.gz", index_col=0)
        d.index = pd.to_datetime(d.index.astype(str).str[:10]); d.index.name = "Date"
        d = d[~d.index.duplicated(keep="last")].sort_index()
        for c in ("Open", "High", "Low", "Close"): d["a" + c] = d[c]
        return d[d["Close"] > 0]
    def load_h(t):
        h = pd.read_csv(f"{LAB}/hourly_{alias.get(t, t)}.csv.gz", index_col=0)
        h.index = pd.to_datetime(h.index, utc=True).tz_convert("America/New_York")
        return h
    E.load_daily = load_daily; prem.load_h = load_h
    E.US_FEATS = list(PAIRS["SOXL"][3]) if same else feats
    orig = lgb.LGBMClassifier
    if not getattr(lgb, "_patched", False):
        lgb.LGBMClassifier = lambda **k: orig(**{**k, "random_state": seed, "n_jobs": 1}); lgb._patched = True

def rules(F, prob, mode, ev):
    """build.main과 같은 순서: 55/45 → FOMC 관망 → (20:30) 추격 관망"""
    s = np.array(B.signal(prob.fillna(0.5)))
    raw = s.copy()
    for i, d in enumerate(F.index):
        if "FOMC" in ev[mode].get(d, ()): s[i] = 0
        elif mode == "pre" and s[i] and np.sign(F["SOXL_r1"].iloc[i]) == s[i]: s[i] = 0
    return raw, s

def run(pair, seed, same=False, only=None):
    setup(pair, seed, same)
    F, fp, fr = E.build_frame(SESSION)
    F = F[F.index >= "2010-03-12"]          # SOXL 상장 이후로 학습 기간을 맞춤
    L, S = prem.pre_returns("SOXL"), prem.pre_returns("SOXS")
    P = pd.DataFrame({"L": L.ret, "S": S.ret}).dropna().reindex(F.index)
    gx = B.soxx_premarket_gap().reindex(F.index)
    ev = B.load_events(F.index); out = []
    for mode, feats in (("pre", fp), ("reg", fr)):
        if only and mode != only: continue
        prob, _ = B.walk(F, feats); base = prob.copy()
        if mode == "pre": prob, _ = B.adjust_pre(prob, P["L"], gx)
        raw, s = rules(F, prob, mode, ev)
        real = P["L"].notna() if mode == "pre" else pd.Series(True, index=F.index)
        out.append(pd.DataFrame({"mode": mode, "p0": base, "p": prob, "raw": raw, "s": s, "real": real,
            "L": P["L"].where(real, F["L_oc"]) if mode == "pre" else F["L_oc"],
            "S": P["S"].where(real, F["S_oc"]) if mode == "pre" else F["S_oc"], "gx": gx, "r1": F["SOXL_r1"]}))
    return pd.concat(out)

if __name__ == "__main__":
    pair, seed, od, only = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    same = len(sys.argv) > 5
    os.makedirs(od, exist_ok=True)
    r = run(pair, seed, same, only); r.to_pickle(f"{od}/{pair}_{only}_{seed}{'_same' if same else ''}.pkl")
    print(pair, only, seed, same, "완료", len(r), flush=True)
