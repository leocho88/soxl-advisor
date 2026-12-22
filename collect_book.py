"""매일 19:30~20:30 KST: SOXL·SOXS·SOXX 호가(매수/매도 1호가·잔량·스프레드)와 체결 흐름 기록.

추천에는 아직 쓰지 않음. 6개월~1년 쌓인 뒤 분석용.
- 호가: 나스닥 공개 시세(api.nasdaq.com) + 야후(yfinance) 두 곳에서 각각 받음(받힌 것만 기록)
- 체결 흐름: 구간이 끝나면 야후 1분봉(프리마켓 포함)으로 분당 거래량·가격 저장, 나스닥 프리마켓 체결 원본도 저장
실행: python collect_book.py [--test]   (--test: 시간과 무관하게 2회만 받아 봄)
결과: book/YYYY-MM-DD_quotes.csv, book/YYYY-MM-DD_1m.csv, book/YYYY-MM-DD_nasdaq_pre.json
"""
import json
import os
import sys
import time

import pandas as pd
import requests

TICKERS = ["SOXL", "SOXS", "SOXX"]
KST = "Asia/Seoul"
START, END = "19:30", "20:30"
EVERY = 180  # 초
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "book")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9", "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}


def now():
    return pd.Timestamp.now(tz=KST)


def num(x):
    if x is None:
        return None
    s = str(x).replace("$", "").replace(",", "").strip()
    if s in ("", "N/A", "--"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def get(url, tries=2):
    """나스닥 응답이 느린 날(12/18·12/21 전부 시간 초과)에 대비해 20초씩 2번 시도."""
    err = None
    for i in range(tries):
        try:
            r = requests.get(url, headers=UA, timeout=20)
            r.raise_for_status()
            return r
        except Exception as e:  # noqa
            err = e
            time.sleep(3 * (i + 1))
    raise err


def nasdaq(t):
    r = get(f"https://api.nasdaq.com/api/quote/{t}/info?assetclass=etf")
    d = (r.json().get("data") or {})
    p = d.get("primaryData") or {}
    return {"source": "nasdaq", "last": num(p.get("lastSalePrice")), "bid": num(p.get("bidPrice")), "ask": num(p.get("askPrice")),
            "bid_size": num(p.get("bidSize")), "ask_size": num(p.get("askSize")), "volume": num(p.get("volume")),
            "quote_time": p.get("lastTradeTimestamp"), "realtime": p.get("isRealTime")}


def yahoo(t):
    import yfinance as yf
    i = yf.Ticker(t).info
    return {"source": "yahoo", "last": i.get("preMarketPrice") or i.get("regularMarketPrice"), "bid": i.get("bid"), "ask": i.get("ask"),
            "bid_size": i.get("bidSize"), "ask_size": i.get("askSize"), "volume": i.get("regularMarketVolume"),
            "quote_time": i.get("preMarketTime") or i.get("regularMarketTime"), "realtime": None}


def snap(path):
    rows = []
    for t in TICKERS:
        for f in (nasdaq, yahoo):
            ts = now()
            try:
                r = f(t)
            except Exception as e:  # noqa
                r = {"source": f.__name__, "error": str(e)[:120]}
            r.update({"ts_kst": ts.strftime("%Y-%m-%d %H:%M:%S"), "ticker": t})
            b, a = r.get("bid"), r.get("ask")
            r["spread_bp"] = round((a - b) / ((a + b) / 2) * 1e4, 2) if b and a and a > b > 0 else None
            l = r.get("last")
            r["valid"] = bool(b and a and l and a >= b and abs((a + b) / 2 / l - 1) < 0.05)  # 엉뚱한 값(장 마감 후 등) 거르기
            r["imbalance"] = (round((r["bid_size"] - r["ask_size"]) / (r["bid_size"] + r["ask_size"]), 3)
                              if r.get("bid_size") and r.get("ask_size") else None)
            rows.append(r)
    df = pd.DataFrame(rows)
    cols = ["ts_kst", "ticker", "source", "bid", "ask", "bid_size", "ask_size", "spread_bp", "imbalance", "valid", "last", "volume",
            "quote_time", "realtime", "error"]
    df = df.reindex(columns=cols)
    df.to_csv(path, mode="a", header=not os.path.exists(path), index=False)
    ok = df[df["bid"].notna()].groupby("source").size().to_dict()
    print(now().strftime("%H:%M:%S"), "호가 받음:", ok, "오류:", df["error"].dropna().tolist()[:3])


def flow(day, prefix):
    """체결 흐름: 야후 1분봉(19:00~20:40 KST)과 나스닥 프리마켓 체결 원본."""
    import yfinance as yf
    a = pd.Timestamp(f"{day} 19:00", tz=KST); b = pd.Timestamp(f"{day} 20:40", tz=KST)
    out = []
    for t in TICKERS:
        try:
            h = yf.Ticker(t).history(period="1d", interval="1m", prepost=True)
            h = h.tz_convert(KST)
            h = h[(h.index >= a) & (h.index <= b)][["Open", "High", "Low", "Close", "Volume"]]
            h.insert(0, "ticker", t)
            out.append(h)
        except Exception as e:  # noqa
            print("1분봉 실패", t, e)
    if out:
        pd.concat(out).to_csv(prefix + "_1m.csv", index_label="ts_kst")
        print("1분봉", sum(len(x) for x in out), "행")
    raw = {}
    for t in TICKERS:
        try:
            r = get(f"https://api.nasdaq.com/api/quote/{t}/extended-trading?markettype=pre&assetclass=etf&time=0")
            raw[t] = r.json().get("data")
        except Exception as e:  # noqa
            raw[t] = {"error": str(e)[:200]}
    with open(prefix + "_nasdaq_pre.json", "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False)


def main():
    test = "--test" in sys.argv
    day = now().strftime("%Y-%m-%d")
    folder = os.path.join(OUT, "test") if test else OUT
    os.makedirs(folder, exist_ok=True)
    prefix = os.path.join(folder, day)
    if test:
        for k in range(2):
            snap(prefix + "_quotes.csv")
            if k == 0:
                time.sleep(20)
        flow(day, prefix)
        return
    if now().dayofweek >= 5:
        print("주말이라 수집 안 함"); return
    start = pd.Timestamp(f"{day} {START}", tz=KST); end = pd.Timestamp(f"{day} {END}", tz=KST)
    if now() > end + pd.Timedelta(minutes=5):
        print("오늘 수집 시간이 지났어요"); return
    while now() < start:
        time.sleep(min(60, (start - now()).total_seconds()))
    while now() <= end + pd.Timedelta(seconds=30):
        snap(prefix + "_quotes.csv")
        time.sleep(EVERY - (time.time() % EVERY) + 1)  # 3분 정각 간격으로 맞춤
    time.sleep(60)
    flow(day, prefix)


if __name__ == "__main__":
    main()
