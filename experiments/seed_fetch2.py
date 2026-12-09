"""본장 급등 사전 감지 분석용: 갭 여부와 무관하게 유동성만으로 고른 종목의 60일 5분봉(프리·애프터 포함).
입력: lab/daily.csv.gz (seed-lab 브랜치). 출력: lab2/m5/<티커>.csv.gz, lab2/universe.txt
선정: 최근 60거래일 전 시점 기준 20일 중앙 거래대금 ≥ $2M, 주가 ≥ $1 (미래 정보 안 씀).
"""
import os, pandas as pd, yfinance as yf
os.makedirs("lab2/m5", exist_ok=True)
D = pd.read_csv("lab/daily.csv.gz", parse_dates=["date"])
dates = sorted(D.date.unique())
cut = dates[-62]
w = D[(D.date <= cut) & (D.date > dates[-82])]
w = w.assign(dv=w.close * w.volume)
s = w.groupby("sym").agg(dv=("dv", "median"), px=("close", "last"))
syms = sorted(s[(s.dv >= 2e6) & (s.px >= 1)].index)
open("lab2/universe.txt", "w").write("\n".join(syms))
print("universe", len(syms))
for i in range(0, len(syms), 60):
    chunk = syms[i:i + 60]
    try:
        d = yf.download(chunk, period="60d", interval="5m", prepost=True, group_by="ticker", threads=True, progress=False)
    except Exception as e:
        print("fail", e); continue
    for t in chunk:
        if t in d.columns.get_level_values(0):
            x = d[t].dropna(subset=["Open"])
            if len(x):
                x[["Open", "High", "Low", "Close", "Volume"]].round(4).to_csv(f"lab2/m5/{t}.csv.gz")
    print(i + len(chunk))
