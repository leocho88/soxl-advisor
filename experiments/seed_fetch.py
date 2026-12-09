"""시드 모으기 실험용 데이터 수집 (분석 전용, 추천·앱에는 안 씀).
1) 나스닥 스크리너로 미국 상장 보통주 목록
2) 전 종목 2년 일봉 (yfinance)
3) 최근 60일 안에 갭 상승(시가/전일종가 ≥ 4%)이 있었던 종목의 5분봉(프리·애프터 포함)
출력: lab/universe.csv, lab/daily.csv.gz, lab/m5/<티커>.csv.gz
"""
import os, json, time, urllib.request
import pandas as pd, yfinance as yf

os.makedirs("lab/m5", exist_ok=True)
req = urllib.request.Request(
    "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=10000&download=true",
    headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
rows = json.load(urllib.request.urlopen(req, timeout=60))["data"]["rows"]
u = pd.DataFrame(rows)
u = u[u.symbol.str.fullmatch(r"[A-Z]{1,5}")]
u.to_csv("lab/universe.csv", index=False)
syms = sorted(u.symbol.unique())
print("universe", len(syms))

frames = []
for i in range(0, len(syms), 250):
    chunk = syms[i:i + 250]
    for k in range(3):
        try:
            d = yf.download(chunk, period="2y", interval="1d", auto_adjust=False, group_by="ticker",
                            threads=True, progress=False)
            break
        except Exception as e:
            print("retry", e); time.sleep(10)
    for s in chunk:
        if s not in d.columns.get_level_values(0):
            continue
        x = d[s].dropna(subset=["Open", "Close"])
        if len(x) == 0:
            continue
        x = x[["Open", "High", "Low", "Close", "Volume"]].copy()
        x["sym"] = s
        frames.append(x.reset_index())
    print("daily", i + len(chunk))
D = pd.concat(frames)
D.columns = ["date", "open", "high", "low", "close", "volume", "sym"]
D.to_csv("lab/daily.csv.gz", index=False)

D = D.sort_values(["sym", "date"])
D["pc"] = D.groupby("sym").close.shift()
D["gap"] = D.open / D.pc - 1
D["dv"] = D.close * D.volume
D["dv20"] = D.groupby("sym").dv.transform(lambda v: v.shift().rolling(20).mean())
last = pd.to_datetime(D.date).max()
recent = D[(pd.to_datetime(D.date) > last - pd.Timedelta(days=58)) & (D.gap >= 0.04) & (D.pc >= 1) & (D.dv20 >= 1e6)]
cands = sorted(recent.sym.unique())
print("m5 candidates", len(cands))
for i in range(0, len(cands), 50):
    chunk = cands[i:i + 50]
    try:
        d = yf.download(chunk, period="60d", interval="5m", prepost=True, group_by="ticker",
                        threads=True, progress=False)
    except Exception as e:
        print("m5 fail", e); continue
    for s in chunk:
        if s not in d.columns.get_level_values(0):
            continue
        x = d[s].dropna(subset=["Open"])
        if len(x):
            x[["Open", "High", "Low", "Close", "Volume"]].to_csv(f"lab/m5/{s}.csv.gz")
print("done")
