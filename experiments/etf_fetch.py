"""ETF 쌍 검증용 데이터 수집(러너에서 실행). 앱·추천과 무관. 결과: etflab/*.csv.gz"""
import os, time, yfinance as yf
O = "etflab"; os.makedirs(O, exist_ok=True)
safe = lambda t: t.replace("^", "IDX_").replace("=", "_").replace(".", "_")
PAIRS = ["SOXL", "SOXS", "TQQQ", "SQQQ", "SPXL", "SPXS", "TECL", "TECS"]
UND = ["SOXX", "QQQ", "SPY", "XLK"]
D = PAIRS + UND + ["^SOX", "^NDX", "^GSPC", "SMH", "IWM", "^VIX", "^TNX", "NVDA", "TSM", "AMD", "AVGO", "MU",
     "AAPL", "MSFT", "AMZN", "GOOGL", "META", "JPM", "ORCL",
     "^KS11", "005930.KS", "000660.KS", "^N225", "^TWII", "2330.TW"]
def get(t, name, **k):
    for i in range(3):
        try:
            d = yf.Ticker(t).history(auto_adjust=False, **k)
            if len(d):
                d[["Open", "High", "Low", "Close", "Volume"]].to_csv(f"{O}/{name}_{safe(t)}.csv.gz")
                print(name, t, len(d), d.index[0], d.index[-1], flush=True); return
        except Exception as e:
            print("재시도", t, e)
        time.sleep(5)
    print("::error::실패", name, t)
for t in D:
    get(t, "daily", period="max", interval="1d"); time.sleep(.3)
for t in PAIRS + UND:
    get(t, "hourly", period="730d", interval="1h", prepost=True)
    get(t, "m5m", period="60d", interval="5m", prepost=True); time.sleep(.3)
