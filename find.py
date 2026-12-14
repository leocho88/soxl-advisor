import json,sys
d=json.load(open('search.json'))
def walk(o):
    if isinstance(o,dict):
        if str(o.get('symbol','')).upper()=='SOXL' and (o.get('productCode') or o.get('code')): yield o.get('productCode') or o.get('code')
        for v in o.values(): yield from walk(v)
    elif isinstance(o,list):
        for v in o: yield from walk(v)
print(next(walk(d),''))
