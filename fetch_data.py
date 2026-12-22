"""SOXL/SOXS 추천기용 데이터 수집 (Yahoo Finance, 무료).

실행:  python fetch_data.py
결과:  data/daily_<TICKER>.csv, data/hourly_<TICKER>.csv
"""
import os
import sys
import time

try:
    import yfinance as yf
except ImportError:
    os.system(f'"{sys.executable}" -m pip install -q yfinance pandas')
    import yfinance as yf

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(OUT, exist_ok=True)

# 일봉: 거래 대상 + 신호용 보조 지표
DAILY = [
    "SOXL", "SOXS", "SOXX", "^SOX", "SMH", "QQQ", "SPY", "^VIX", "^TNX",
    "NQ=F", "ES=F", "DX-Y.NYB", "KRW=X",
    "NVDA", "TSM", "AMD", "AVGO", "MU",
    "^KS11", "005930.KS", "000660.KS", "^N225", "^TWII", "2330.TW",
    # 그림자 기록용 거시 지표(추천엔 안 씀, shadow.py)
    "^IRX", "^FVX", "^TYX", "CL=F", "HG=F", "GC=F", "HYG", "TLT", "LQD",
]
# 시간봉(프리/애프터마켓 포함, 최근 ~730일): 20:30 KST 매수 / 08:00 KST 매도 시뮬레이션용
HOURLY = ["SOXL", "SOXS", "SOXX", "NQ=F", "QQQ"]


def safe(t):
    return t.replace("^", "IDX_").replace("=", "_").replace(".", "_")


def save(df, path):
    if df is None or df.empty:
        print("  (빈 데이터)")
        return
    if hasattr(df.columns, "levels"):
        df.columns = df.columns.get_level_values(0)
    df.to_csv(path)
    print(f"  {len(df)}행 -> {os.path.basename(path)} ({df.index[0]} ~ {df.index[-1]})")


for t in DAILY:
    print("일봉", t)
    try:
        df = yf.Ticker(t).history(period="max", interval="1d", auto_adjust=False)
        save(df, os.path.join(OUT, f"daily_{safe(t)}.csv"))
    except Exception as e:
        print("  실패:", e)
    time.sleep(0.5)

for t in HOURLY:
    print("시간봉", t)
    try:
        df = yf.Ticker(t).history(period="730d", interval="1h", prepost=True, auto_adjust=False)
        save(df, os.path.join(OUT, f"hourly_{safe(t)}.csv"))
    except Exception as e:
        print("  실패:", e)
    for iv, per in (("30m", "60d"), ("5m", "60d")):
        if t not in ("SOXL", "SOXS"):
            continue
        try:
            df = yf.Ticker(t).history(period=per, interval=iv, prepost=True, auto_adjust=False)
            save(df, os.path.join(OUT, f"m{iv}_{safe(t)}.csv"))
        except Exception as e:
            print("  실패:", e)
    time.sleep(0.5)

print("완료:", OUT)
