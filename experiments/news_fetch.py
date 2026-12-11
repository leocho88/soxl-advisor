"""뉴스 감성 실험용: GDELT DOC 2.0 API에서 반도체 관련 영어 기사 보도량·평균 감성(tone) 일별 시계열 (2017~).
출력: news/<이름>_<mode>.csv (date_utc, value)
요청 사이 6초 대기(GDELT 권장 속도).
"""
import json, os, sys, time, urllib.parse, urllib.request, datetime as dt
import pandas as pd

Q = {
    "semi": '(semiconductor OR "chip stocks" OR chipmaker) sourcelang:english',
    "nvda": 'nvidia sourcelang:english',
    "export": '("export controls" OR "chip ban") (chip OR semiconductor) sourcelang:english',
}
MODES = ["timelinetone", "timelinevolraw"]
os.makedirs("news", exist_ok=True)

def windows():
    s = dt.date(2017, 1, 1)
    end = dt.date.today()
    while s < end:
        e = min(s + dt.timedelta(days=365), end)
        yield s, e
        s = e

def get(q, mode, s, e):
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode({
        "query": q, "mode": mode, "format": "json",
        "startdatetime": s.strftime("%Y%m%d000000"), "enddatetime": e.strftime("%Y%m%d000000")})
    for k in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-script"}), timeout=60).read()
            j = json.loads(r)
            rows = []
            for ser in j.get("timeline", []):
                for p in ser.get("data", []):
                    rows.append((p["date"][:8], p.get("value"), p.get("norm")))
                break
            print("ok", mode, s, len(rows), rows[:1], flush=True)
            return rows
        except Exception as ex:
            print("retry", mode, s, repr(ex)[:200], flush=True); time.sleep(10 * (k + 1))
    return []

for name, q in Q.items():
    for mode in MODES:
        out = []
        for s, e in windows():
            out += get(q, mode, s, e)
            time.sleep(6)
        df = pd.DataFrame(out, columns=["date", "value", "norm"]).drop_duplicates("date", keep="last")
        df.to_csv(f"news/{name}_{mode}.csv", index=False)
        sys.stdout.flush()
        print(name, mode, len(df), df.head(2).values.tolist(), df.tail(2).values.tolist())
