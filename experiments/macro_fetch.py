"""거시 실험용 일봉 (2010~): 달러, 금리, 원자재, 신용."""
import os, yfinance as yf
os.makedirs("macro", exist_ok=True)
T = ["DX-Y.NYB", "^IRX", "^FVX", "^TNX", "^TYX", "CL=F", "HG=F", "GC=F", "HYG", "TLT", "KRW=X", "LQD"]
for t in T:
    d = yf.download(t, start="2010-01-01", interval="1d", auto_adjust=False, progress=False)
    if hasattr(d.columns, "levels"):
        d.columns = d.columns.get_level_values(0)
    d[["Open", "High", "Low", "Close"]].to_csv(f"macro/{t.replace('^','IDX_').replace('=','_').replace('.','_')}.csv")
    print(t, len(d), d.index[-1] if len(d) else None)
