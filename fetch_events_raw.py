"""이벤트 일정 원본 받기(분석용): FOMC(연준), CPI(노동통계국), 엔비디아 실적(야후)."""
import os, requests, time
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "events_raw")
os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
     "Accept": "text/html,application/xhtml+xml", "Accept-Language": "en-US,en;q=0.9"}
pages = {"fomc_current.html": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
         "cpi_archive.html": "https://www.bls.gov/bls/news-release/cpi.htm",
         "cpi_schedule.html": "https://www.bls.gov/schedule/news_release/cpi.htm"}
pages["cpi_alfred.html"] = "https://alfred.stlouisfed.org/series?seid=CPIAUCSL"
pages["cpi_alfred_dl.html"] = "https://alfred.stlouisfed.org/series/downloaddata?seid=CPIAUCSL"
for y in range(2014, 2027):
    pages[f"cpi_fredcal_{y}.html"] = f"https://fred.stlouisfed.org/releases/calendar?rid=10&y={y}"
for y in range(2013, 2021):
    pages[f"fomc_{y}.html"] = f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm"
for name, url in pages.items():
    try:
        r = requests.get(url, headers=H, timeout=30)
        open(os.path.join(OUT, name), "w", encoding="utf-8").write(r.text)
        print(name, r.status_code, len(r.text))
    except Exception as e:
        print(name, "실패", e)
    time.sleep(1)
try:
    import yfinance as yf
    e = yf.Ticker("NVDA").get_earnings_dates(limit=60)
    e.to_csv(os.path.join(OUT, "nvda_earnings.csv"))
    print("NVDA", len(e))
except Exception as ex:
    print("NVDA 실패", ex)
