"""시드 모으기: 일봉 규칙 백테스트 (2년, 전 종목).
규칙은 모두 시가 시점에 알 수 있는 정보만 사용.
 A 갭 상승 추격: 시가/전일종가 ≥ g → 시가 매수, 종가 매도
 B 갭 상승 역추세: 같은 조건에서 공매도(참고용, 실제론 토스 공매도 불가)
 C 전날 급등주 추격: 전일 수익 ≥ 20% → 다음날 시가 매수, 종가 매도
 하루 상위 N개(전일 거래대금 순)만, 동일 금액 분산.
비용: 왕복 cost (스프레드+수수료 가정, 0.3%/0.6%/1.0% 비교).
"""
import sys, pandas as pd, numpy as np
D = pd.read_csv(sys.argv[1] if len(sys.argv) > 1 else "lab/daily.csv.gz", parse_dates=["date"])
D = D.sort_values(["sym", "date"])
g = D.groupby("sym")
D["pc"] = g.close.shift()
D["gap"] = D.open / D.pc - 1
D["oc"] = D.close / D.open - 1
D["prev_ret"] = D.pc / g.close.shift(2) - 1
D["dv"] = D.close * D.volume
D["dv20"] = g.dv.transform(lambda v: v.shift().rolling(20).mean())
D["vol_spike"] = g.volume.shift() / g.volume.transform(lambda v: v.shift(2).rolling(20).mean())
base = D[(D.pc >= 2) & (D.dv20 >= 5e6) & D.oc.between(-0.9, 3)]

def run(mask, side=1, topn=5, cost=0.006, name=""):
    x = base[mask].copy()
    x = x.sort_values("dv20", ascending=False).groupby("date").head(topn)
    x["r"] = side * x.oc - cost
    day = x.groupby("date").r.mean()
    eq = (1 + day).cumprod()
    mdd = (eq / eq.cummax() - 1).min()
    n_days = base.date.nunique()
    return dict(rule=name, cost=cost, trades=len(x), days=len(day), active=f"{len(day)/n_days:.0%}",
                hit=round((x.r > 0).mean() * 100, 1), avg=round(x.r.mean() * 100, 2),
                day_avg=round(day.mean() * 100, 2), day_med=round(day.median() * 100, 2),
                worst_day=round(day.min() * 100, 1), total=round((eq.iloc[-1] - 1) * 100, 1),
                mdd=round(mdd * 100, 1),
                y1=round(((1 + day[day.index < day.index.min() + pd.Timedelta(days=365)]).prod() - 1) * 100, 1),
                y2=round(((1 + day[day.index >= day.index.min() + pd.Timedelta(days=365)]).prod() - 1) * 100, 1))

out = []
for cost in (0.003, 0.006, 0.01):
    for gth in (0.04, 0.08, 0.15):
        out.append(run(base.gap >= gth, 1, cost=cost, name=f"A 갭≥{gth:.0%} 추격"))
        out.append(run(base.gap >= gth, -1, cost=cost, name=f"B 갭≥{gth:.0%} 공매도"))
    out.append(run(base.prev_ret >= 0.2, 1, cost=cost, name="C 전날+20% 추격"))
    out.append(run((base.prev_ret >= 0.2) & (base.vol_spike >= 3), 1, cost=cost, name="C2 전날+20%·거래량3배"))
    out.append(run((base.gap >= 0.04) & (base.vol_spike >= 3), 1, cost=cost, name="A2 갭≥4%·전날거래량3배"))
R = pd.DataFrame(out)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print(R.to_string(index=False))
R.to_csv("seed_daily_result.csv", index=False)
