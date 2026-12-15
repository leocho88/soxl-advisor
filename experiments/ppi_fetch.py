"""PPI 발표일 원본 받기(분석용): FRED 발표 달력(rid=46, Producer Price Index) 연도별 + BLS 일정."""
import os, time, requests
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ppi")
os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 soxl-advisor research"}
pages = {f"fred_{y}.html": f"https://fred.stlouisfed.org/releases/calendar?rid=46&y={y}" for y in range(2013, 2028)}
pages["bls_schedule.html"] = "https://www.bls.gov/schedule/news_release/ppi.htm"
pages["bls_archive.html"] = "https://www.bls.gov/bls/news-release/ppi.htm"
for n, u in pages.items():
    try:
        r = requests.get(u, headers=H, timeout=30)
        open(os.path.join(OUT, n), "w", encoding="utf-8").write(r.text)
        print(n, r.status_code, len(r.text))
    except Exception as e:
        print(n, "실패", e)
    time.sleep(1)
