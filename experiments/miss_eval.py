import pandas as pd,numpy as np,warnings;warnings.filterwarnings("ignore")
import engine as E
o=pd.read_pickle('evrisk.pkl')
F,fp,fr=E.build_frame(pd.Timestamp("2026-12-09"))
ppi=set(pd.to_datetime([l.strip() for l in open('ppi_dates.csv')]))
def prep(mode):
    d=o[mode].copy()
    d['s']=np.where(d.p>.55,1,np.where(d.p<.45,-1,0))
    d=d[d.s!=0].copy()
    d['r']=np.where(d.s>0,d.L,d.S); d['hit']=(np.sign(d.L)==d.s)
    d['conf']=(d.p-.5).abs()
    X=F.reindex(d.index)
    d['vol20']=X.get('SOXL_vol20'); d['vix']=X.get('VIX'); d['vixch']=X.get('VIX_ch')
    d['r1']=X.get('SOXL_r1'); d['r5']=X.get('SOXL_r5'); d['ma20']=X.get('SOXL_ma20'); d['ma200']=X.get('SOXL_ma200');d['rsi']=X.get('SOXL_rsi')
    d['dow']=d.index.dayofweek; d['ppi']=d.index.isin(ppi)
    d['agree']=np.sign(d.r1)==d.s   # 추세추종(어제 방향) 여부
    return d
print([c for c in F.columns if c.startswith('SOXL_') or c.startswith('VIX')][:30])
for mode in ('pre','reg'):
    d=prep(mode)
    print(f"\n===== {mode}: 거래 {len(d)} 적중 {d.hit.mean()*100:.1f}% =====")
    def tab(col,bins=None,q=None):
        x=d[[col,'hit','r']].dropna()
        g=pd.qcut(x[col],q,duplicates='drop') if q else (pd.cut(x[col],bins) if bins is not None else x[col])
        for per,(a,b) in (('개발',('2014','2024-12-31')),('시험',('2025','2027'))):
            y=x[(x.index>=a)&(x.index<=b)]; gg=g.loc[y.index]
            t=y.groupby(gg).agg(n=('hit','size'),hit=('hit','mean'),avg=('r','mean'))
            t['hit']=(t.hit*100).round(1);t['avg']=((t.avg-E.COST)*100).round(2)
            print(f"-- {col} {per}\n{t.to_string()}")
    tab('conf',q=4); tab('vol20',q=4); tab('vix',q=4); tab('vixch',q=4); tab('r1',q=4); tab('ma200',q=4); tab('rsi',q=4); tab('dow'); tab('s'); tab('agree')
rules={'A 200일선-10%↓관망':lambda d:d.ma200<-.10,'B 어제와같은방향 관망':lambda d:d.agree,'A+B':lambda d:(d.ma200<-.10)|d.agree,
 'A만 강한신호는 유지':lambda d:(d.ma200<-.10)&(d.conf<.09),'B만 강한신호는 유지':lambda d:d.agree&(d.conf<.09)}
P=[('2014','2016'),('2017','2019'),('2020','2022'),('2023','2024'),('2025','2026')]
for mode in ('pre','reg'):
    d=prep(mode);print(f"\n##### {mode}  기간별: 적중%(거래수) / 손익$")
    def row(m,lab):
        s=[]
        for a,b in P:
            y=d[(d.index>=a)&(d.index<=b+'-12-31')];k=y[~m.loc[y.index]]
            s.append(f"{k.hit.mean()*100:4.1f}({len(k):3d})/{((k.r-E.COST)*E.STAKE).sum():+5.0f}")
        print(f"{lab:22s}"," | ".join(s))
    row(pd.Series(False,index=d.index),'현재')
    for k,f in rules.items(): row(f(d),k)
