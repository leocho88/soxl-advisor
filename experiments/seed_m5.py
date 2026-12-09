"""시드 모으기: 5분봉 규칙 백테스트 (최근 약 60일).
대상: 그날 갭 ≥ 4%, 전일종가 ≥ $2, 20일 평균 거래대금 ≥ $5M.
순위: 프리마켓 거래대금(04:00~09:25, 시가 전에 알 수 있음) 상위 N개.
규칙 ORB: 09:30 첫 5분봉 고가 돌파 시 매수(고가 + 슬리피지), 손절 = 첫 봉 저가,
       익절 = +tp, 아니면 15:55 종가 청산. 하루 최대 N종목, 자금 1/N씩.
일일 목표/한도: 그날 누적 수익이 +target 이상이거나 −limit 이하이면 새 진입 중단.
"""
import glob, os, sys, pandas as pd, numpy as np
lab = sys.argv[1] if len(sys.argv) > 1 else "lab"
D = pd.read_csv(f"{lab}/daily.csv.gz", parse_dates=["date"]).sort_values(["sym", "date"])
g = D.groupby("sym")
D["pc"] = g.close.shift(); D["gap"] = D.open / D.pc - 1
D["dv"] = D.close * D.volume; D["dv20"] = g.dv.transform(lambda v: v.shift().rolling(20).mean())
D["d"] = D.date.dt.date
C = D[(D.gap >= 0.04) & (D.pc >= 2) & (D.dv20 >= 5e6)].set_index(["sym", "d"])

trades = []
for f in glob.glob(f"{lab}/m5/*.csv.gz"):
    s = os.path.basename(f)[:-7]
    m = pd.read_csv(f, index_col=0)
    m.index = pd.to_datetime(m.index, utc=True).tz_convert("America/New_York")
    m["d"] = m.index.date; m["t"] = m.index.strftime("%H:%M")
    for d, x in m.groupby("d"):
        if (s, d) not in C.index:
            continue
        pre = x[(x.t >= "04:00") & (x.t < "09:30")]
        reg = x[(x.t >= "09:30") & (x.t < "16:00")]
        if len(reg) < 70:
            continue
        o = reg.iloc[0]
        trades.append(dict(sym=s, d=d, gap=C.loc[(s, d)].gap, pre_dv=float((pre.Close * pre.Volume).sum()),
                           orh=o.High, orl=o.Low, bars=reg.iloc[1:][["Open", "High", "Low", "Close"]].values,
                           times=list(reg.t.iloc[1:])))
T = pd.DataFrame(trades)
print("후보 종목-일", len(T), "거래일", T.d.nunique())

def sim_trade(r, tp, slip):
    entry = r.orh * (1 + slip); stop = r.orl
    if entry <= stop:
        return None
    inn = False
    for i, (o, h, l, c) in enumerate(r.bars):
        if not inn:
            if h >= entry:
                inn = True; px = max(entry, o * (1 + slip)); t_in = r.times[i]
                if l <= stop:
                    return t_in, stop * (1 - slip) / px - 1
            continue
        if l <= stop:
            return t_in, min(o, stop) * (1 - slip) / px - 1
        if tp and h >= px * (1 + tp):
            return t_in, max(o, px * (1 + tp)) / px - 1
    if not inn:
        return None
    return t_in, r.bars[-1][3] * (1 - slip) / px - 1

def run(topn=3, tp=None, slip=0.002, fee=0.001, target=None, limit=None):
    days = []
    for d, x in T.groupby("d"):
        x = x.sort_values("pre_dv", ascending=False).head(topn)
        res = [sim_trade(r, tp, slip) for r in x.itertuples()]
        res = sorted([z for z in res if z], key=lambda z: z[0])
        cum = 0.0; n = 0
        for t_in, ret in res:
            if (target and cum >= target) or (limit and cum <= -limit):
                break
            cum += (ret - fee) / topn; n += 1
        days.append((d, cum, n))
    R = pd.DataFrame(days, columns=["d", "ret", "n"]).set_index("d")
    eq = (1 + R.ret).cumprod()
    return dict(topn=topn, tp=tp, slip=slip, target=target, limit=limit, trade_days=int((R.n > 0).sum()),
                trades=int(R.n.sum()), day_hit=round((R.ret[R.n > 0] > 0).mean() * 100, 1),
                day_avg=round(R.ret[R.n > 0].mean() * 100, 2), worst=round(R.ret.min() * 100, 1),
                hit_target=(round((R.ret >= target - 1e-9).mean() * 100, 1) if target else None),
                total=round((eq.iloc[-1] - 1) * 100, 1), mdd=round((eq / eq.cummax() - 1).min() * 100, 1))

out = []
for slip in (0.001, 0.003):
    for topn in (1, 3, 5):
        for tp in (None, 0.05, 0.10):
            out.append(run(topn, tp, slip))
    for target, limit in ((0.01, 0.02), (0.02, 0.03), (0.03, 0.03)):
        out.append(run(3, None, slip, target=target, limit=limit))
R = pd.DataFrame(out)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print(R.to_string(index=False))
R.to_csv("seed_m5_result.csv", index=False)
