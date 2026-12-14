import json,sys,urllib.parse
r=json.load(open(sys.argv[1]))['result'];c=r['candles']
print(sys.argv[1],len(c),c[0],c[-1],sorted({x.get('sessionType') for x in c}),r.get('nextDateTime'))
