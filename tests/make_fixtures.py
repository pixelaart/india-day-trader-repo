import json, random, sys
from datetime import datetime, timedelta, timezone
IST=timezone(timedelta(hours=5,minutes=30))
def gen(path, start=24000, days=70, interval=5, seed=3, end_date=(2026,11,27), partial_last=None):
    rnd=random.Random(seed); ts=[];o=[];h=[];l=[];c=[];v=[]
    d=datetime(*end_date,tzinfo=IST); ds=[]
    while len(ds)<days:
        if d.weekday()<5: ds.append(d)
        d-=timedelta(days=1)
    ds.reverse(); p=start
    for di,d in enumerate(ds):
        n=75 if interval==5 else 1
        if interval==1440: pass
        for i in range(n):
            t=d.replace(hour=9,minute=15,second=0)+timedelta(minutes=5*i)
            op=p*(1+rnd.gauss(0,0.0003)); cl=op*(1+rnd.gauss(0,0.0012))
            hi=max(op,cl)*(1+abs(rnd.gauss(0,0.0006))); lo=min(op,cl)*(1-abs(rnd.gauss(0,0.0006)))
            ts.append(int(t.timestamp()));o.append(op);h.append(hi);l.append(lo);c.append(cl);v.append(rnd.randint(1000,5000)); p=cl
    json.dump({"chart":{"result":[{"timestamp":ts,"indicators":{"quote":[{"open":o,"high":h,"low":l,"close":c,"volume":v}]}}]}},open(path,'w'))
gen('tests/nifty5m.json')
# daily
rnd=random.Random(5); ts=[];o=[];h=[];l=[];c=[];v=[]; p=100; d=datetime(2026,11,27,tzinfo=IST); ds=[]
while len(ds)<120:
    if d.weekday()<5: ds.append(d)
    d-=timedelta(days=1)
ds.reverse()
for d in ds:
    op=p; cl=op*(1+rnd.gauss(0.001,0.012)); ts.append(int(d.replace(hour=9,minute=15).timestamp()))
    o.append(op);h.append(max(op,cl)*1.005);l.append(min(op,cl)*.995);c.append(cl);v.append(rnd.randint(900,1100)*1000);p=cl
v[-1]*=3; c[-1]=max(c[-21:-1])*1.02; h[-1]=c[-1]*1.003
json.dump({"chart":{"result":[{"timestamp":ts,"indicators":{"quote":[{"open":o,"high":h,"low":l,"close":c,"volume":v}]}}]}},open('tests/daily.json','w'))
