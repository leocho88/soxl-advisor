"""주간거래 기록용 후보 종목 뽑기 (주문·추천 아님, 기록 실험용).
평일 아침(KST 09시대 = 뉴욕 전날 19시대, 애프터 끝무렵)에 GitHub에서 실행.
day_universe.txt 종목의 최근 정규장 종가 대비 애프터 마지막 가격 등락을 계산해서
 drop: 애프터 하락 큰 15종목, rise: 애프터 상승 큰 10종목, ctrl: 나머지에서 무작위 10종목.
출력: out/daymarket.json, out/candidates/<KST날짜>.json
"""
import json, os, random, datetime as dt
import pandas as pd, yfinance as yf

KST = dt.timezone(dt.timedelta(hours=9))
now = dt.datetime.now(KST)
syms = [s.strip() for s in open("day_universe.txt") if s.strip()]
rows = []
for i in range(0, len(syms), 100):
    chunk = syms[i:i + 100]
    try:
        d = yf.download(chunk, period="5d", interval="5m", prepost=True, group_by="ticker", threads=True, progress=False)
    except Exception as e:
        print("fail", e); continue
    for s in chunk:
        if s not in d.columns.get_level_values(0):
            continue
        x = d[s].dropna(subset=["Close"])
        if x.empty:
            continue
        x.index = x.index.tz_convert("America/New_York")
        t = x.index.strftime("%H:%M")
        reg = x[(t >= "09:30") & (t < "16:00")]
        if reg.empty:
            continue
        d0 = reg.index[-1].date()
        prev_c = float(reg.Close.iloc[-1])
        ah = x[(x.index.date == d0) & (t >= "16:00") & (x.Volume > 0)]
        if ah.empty or prev_c < 2:
            continue
        rows.append(dict(sym=s, us_date=str(d0), prev_c=round(prev_c, 4), ah=round(float(ah.Close.iloc[-1]), 4),
                         ah_t=ah.index[-1].strftime("%H:%M"), ah_dv=round(float((ah.Close * ah.Volume).sum())),
                         ah_ret=round(float(ah.Close.iloc[-1]) / prev_c - 1, 5)))
T = pd.DataFrame(rows)
print("종목", len(T))
us_date = T.us_date.mode()[0]
T = T[T.us_date == us_date].sort_values("ah_ret")
drop = T.head(15).assign(grp="drop")
rise = T.tail(10).assign(grp="rise")
rest = T.iloc[15:-10]
ctrl = rest.sample(min(10, len(rest)), random_state=int(now.strftime("%Y%m%d"))).assign(grp="ctrl")
items = pd.concat([drop, rise, ctrl]).to_dict("records")
out = dict(date=now.strftime("%Y-%m-%d"), made=now.strftime("%Y-%m-%d %H:%M"), us_date=us_date,
           n_scanned=len(T), items=items)
os.makedirs("out/candidates", exist_ok=True)
json.dump(out, open("out/daymarket.json", "w"), ensure_ascii=False)
json.dump(out, open(f"out/candidates/{out['date']}.json", "w"), ensure_ascii=False)
print(json.dumps(items[:3], ensure_ascii=False))
