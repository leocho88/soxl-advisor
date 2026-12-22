"""12/22 개선 점검: ① 신호 세기별 금액 조절 ② 비용 가정 민감도. miss_eval.py의 prep()을 재사용.
실행: miss_eval.py와 같은 폴더 조건에서 python size_cost_eval.py
결과(요약): 약한 신호(확신 55~56.5%)가 보통 신호보다 나쁘지 않아 금액 조절은 손실을 줄이지 못함 → 미채택.
비용 0.25→0.35→0.45%: 20:30 방식 +$8.0k→+$6.5k→+$5.1k(유지), 정규장 +$3.3k→+$1.1k→−$1.1k(취약).
"""
exec(open(__file__.replace("size_cost_eval.py","miss_eval.py")).read().split("print([c for c")[0])
P=[('2014','2016'),('2017','2019'),('2020','2022'),('2023','2024'),('2025','2026')]
def mdd(x):c=x.cumsum();return (c-c.cummax()).min()
schemes={'고정 1배':lambda c:1.0,
 '약 0.5 / 보통 1 / 강 1.5':lambda c:0.5 if c<.065 else (1.5 if c>=.09 else 1.0),
 '약 0.5 / 나머지 1':lambda c:0.5 if c<.065 else 1.0,
 '확신 비례(0.05→0.5, 0.15→1.5)':lambda c:min(1.5,max(.5,.5+(c-.05)*10)),
 '강 신호만 1.5':lambda c:1.5 if c>=.09 else 1.0}
for mode in ('pre','reg'):
    d=prep(mode)
    if mode=='pre': d=d[~d.agree]
    print(f"\n##### {mode}  (기간별 손익$ / 최대낙폭$, 평균 투입 배수)")
    for k,f in schemes.items():
        w=d.conf.map(f); pnl=(d.r-E.COST)*E.STAKE*w
        s=[f"{pnl[(d.index>=a)&(d.index<=b+'-12-31')].sum():+5.0f}/{mdd(pnl[(d.index>=a)&(d.index<=b+'-12-31')]):5.0f}" for a,b in P]
        # 투입 1달러당 수익
        print(f"{k:28s} 평균{w.mean():.2f}배 |"," | ".join(s),f"|| 합 {pnl.sum():+.0f} 낙폭 {mdd(pnl):.0f} 1$당 {pnl.sum()/(w.sum()*E.STAKE)*100:+.2f}%")

import pandas as pd
P=[('2014','2016'),('2017','2019'),('2020','2022'),('2023','2024'),('2025','2026')]
for mode in ('pre','reg'):
    d=prep(mode)
    if mode=='pre': d=d[~d.agree]
    d['b']=pd.cut(d.conf,[0,.065,.09,1],labels=['약','보통','강'])
    print('\n',mode)
    for b,g in d.groupby('b'):
        row=[]
        for a,z in P:
            h=g[(g.index>=a)&(g.index<=z+'-12-31')]
            row.append(f"{(h.r>0).mean()*100:4.0f}%/{(h.r-E.COST).mean()*100:+.2f}({len(h)})")
        print(b,len(g),f"적중{(g.r>0).mean()*100:.1f}% 평균{(g.r-E.COST).mean()*100:+.2f}%",' | '.join(row))

for mode in ('pre','reg'):
    d=prep(mode)
    if mode=='pre': d=d[~d.agree]
    for c in (0.0025,0.0035,0.0045):
        pnl=(d.r-c)*E.STAKE
        s=[f"{pnl[(d.index>=a)&(d.index<=b+'-12-31')].sum():+6.0f}" for a,b in P]
        print(mode,c,' '.join(s),f"합 {pnl.sum():+.0f}  거래당 {pnl.mean():+.1f}$")
