"""PPI 발표일 날 적중률 점검(12/15). 날짜 출처: ALFRED PPIACO 빈티지(2013~2025.09) + BLS 발표 목록(2019~2027 예정), 두 출처 2019~2025.09 완전 일치.
GitHub 공개 저장소의 사본(Snow-Ouyang/Market-Regime-Clustering, khaleelkhancsg/instant-chart-strategy-replays)에서 받음 — FRED·BLS는 자동 요청을 막음."""
import engine as E
v=pd.read_csv('/tmp/ext/PPI%20vintage.csv')
b=open('/tmp/ext/bls.txt').read()
ppi=set(x for x in v.realtime_start_date if x>='2013')
ppi|=set(b.split('\nppi ')[1].split('\n')[0].split())
ppi|=set(re.findall(r'(\d{4}-\d{2}-\d{2})@',b.split('ppi-next')[1].split('\n')[0]))
ppi=sorted(ppi);pd.Series(ppi).to_csv('/tmp/an/ppi_dates.csv',index=False,header=False)
print(len(ppi),ppi[:2],ppi[-3:])
P=set(pd.to_datetime(ppi))
out=pd.read_pickle('evrisk.pkl')
def stat(x,th=0.05):
    s=np.where(x.p>.5+th,1,np.where(x.p<.5-th,-1,0)); t=s!=0
    r=np.where(s>0,x.L,np.where(s<0,x.S,0))
    return f"날 {len(x):4d} |SOXL| {x.L.abs().mean()*100:4.1f}% 거래 {t.sum():4d} 적중 {(np.sign(x.L[t])==s[t]).mean()*100:5.1f}% 거래당 {((r-E.COST)[t]).mean()*100:+.2f}% 합계 ${((r-E.COST)[t]*E.STAKE).sum():+7.0f}"
for mode,df in out.items():
    df=df.copy();df['ppi']=df.index.isin(P)
    print(f"\n=== {mode} ===")
    for per,(a,bb) in {"전체 2014~":("2014","2027"),"2017~":("2017","2027"),"개발 2014~2024":("2014","2025"),"시험 2025~":("2025","2027")}.items():
        x=df[(df.index>=a)&(df.index<bb)]
        print(per);print("  평소(이벤트없음)",stat(x[(x.ev=="")&~x.ppi]));print("  PPI 날       ",stat(x[x.ppi]));print("  PPI만(CPI·FOMC 겹침 제외)",stat(x[x.ppi&(x.ev=="")]))
