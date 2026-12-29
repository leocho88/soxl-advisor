"""etf_eval.py 결과 요약. 실행: python experiments/etf_report.py 결과폴더"""
import sys, glob, os, numpy as np, pandas as pd
D = sys.argv[1]; COST = .0035; STAKE = 1500; rng = np.random.default_rng(0)
PR = ["SOXL", "TQQQ", "SPXL", "TECL"]
def ld(p, m, s, x=""):
    f = f"{D}/{p}_{m}_{s}{x}.pkl"
    if not os.path.exists(f): return None
    d = pd.read_pickle(f); d = d[d.p.notna() & d.L.notna() & d.S.notna()]
    return d[(d.L + d.S).abs().lt(1) & (d.index != "2026-07-14")]   # 야후 시세 누락일(봉 1개, TECS 병합 오류) 제외
def st(d, col="s", cost=COST):
    t = d[d[col] != 0]
    if not len(t): return None
    r = np.where(t[col] > 0, t.L, t.S) - cost; hit = (np.sign(t.L) == t[col])
    eq = np.cumsum(r) * STAKE; g = r + cost
    w, l = g[g > 0].mean(), -g[g <= 0].mean()
    return dict(n=len(t), hit=hit.mean()*100, be=(l+cost)/(w+l)*100, gross=g.mean()*100, net=r.mean()*100,
                pnl=r.sum()*STAKE, mdd=(eq-np.maximum.accumulate(np.r_[0, eq])[1:]).min(), t=r.mean()/r.std()*np.sqrt(len(r)))
def luck(d, k=4000):
    """같은 날·같은 비율로 방향만 무작위로 섞었을 때 이 손익 이상이 나올 확률"""
    t = d[d.s != 0]; a = np.where(t.s > 0, t.L, t.S).sum(); s = t.s.values; L, S = t.L.values, t.S.values
    sims = np.array([np.where(rng.permutation(s) > 0, L, S).sum() for _ in range(k)]); return (sims >= a).mean()
f = lambda x: "없음" if x is None else f"거래{x['n']:5d} 적중{x['hit']:5.1f}% (손익분기{x['be']:5.1f}%) 비용전{x['gross']:+.2f}% 비용후{x['net']:+.2f}% 손익${x['pnl']:+7.0f} 낙폭${x['mdd']:6.0f} t={x['t']:+.2f}"
W = {"pre": [("실제가 2024-02~", "2024-02-01", None, 1), ("  2024", "2024-02-01", "2025-01-01", 1), ("  2025", "2025-01-01", "2026-01-01", 1),
             ("  2026", "2026-01-01", None, 1), ("근사 2014~2024-01", "2014", "2024-02-01", 0)],
     "reg": [("2014~전체", "2014", None, 0), ("  2014-16", "2014", "2017", 0), ("  2017-19", "2017", "2020", 0), ("  2020-22", "2020", "2023", 0),
             ("  2023-24", "2023", "2025", 0), ("  2025-26", "2025", None, 0)]}
def cut(d, a, b, real):
    d = d[(d.index >= a) & ((d.index < b) if b else True)]; return d[d.real] if real else d
for m in ("pre", "reg"):
    print(f"\n######## {m}")
    for p in PR:
        ds = {s: ld(p, m, s) for s in (7, 11, 23)}; d = ds[7]
        if d is None: continue
        print(f"== {p}")
        for n, a, b, real in W[m]: print(f"  {n:18s}", f(st(cut(d, a, b, real))))
        n, a, b, real = W[m][0]; c = cut(d, a, b, real)
        print("  우연확률 %.3f |" % luck(c), "규칙 전(55/45만)", f(st(c, "raw")))
        print("  비용별 손익$:", {k: round(st(c, cost=k)["pnl"]) for k in (0, .002, .0025, .0035, .0045)})
        L = c.L - COST; print(f"  늘 상승ETF 매수: 적중{(c.L>0).mean()*100:.1f}% 손익${L.sum()*STAKE:+.0f} | 하루|변동| 평균 {c.L.abs().mean()*100:.2f}%")
        q = c[c.index != "2025-04-09"]; print("  관세 급등일(25-04-09) 빼면", f(st(q)))
        for s in (11, 23):
            if ds[s] is not None: print(f"  시드{s:3d}          ", f(st(cut(ds[s], a, b, real))))
        x = ld(p, m, 7, "_same")
        if x is not None: print("  SOXL 지표 그대로   ", f(st(cut(x, a, b, real))))
