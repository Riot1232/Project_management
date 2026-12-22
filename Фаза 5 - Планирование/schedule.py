"""Планирование A2. Python 3.9+, внешних зависимостей нет."""
from pathlib import Path
from datetime import date, timedelta
from collections import Counter
import json, random, math, bisect

BASE = Path(__file__).resolve().parent
DATA = json.loads((BASE/'project.json').read_text(encoding='utf-8'))
RULES = 'SLK FREE LST LFT LSTLFT GRPW LPT MIS GRD GRWC GCRWC ROT'.split()
SEED, TRIALS = 52341, 5000

def stamp(start,t,end=False):
    # Правая граница интервала открыта. После 13:00 перерыв до 14:00.
    day,hour=divmod(t-int(end),8)
    d=start+timedelta(days=day//5*7+day%5)
    return f"{d:%d.%m.%Y} {9+hour+int(hour>=4)+int(end):02d}:00"

def solve(data=DATA,n=TRIALS,seed=SEED):
    items=data['items']
    start=date.fromisoformat(data['start'])
    assert start.weekday()==0, 'Старт проекта должен быть в понедельник'
    roles=list(data['roles'])
    limits={i+1:dict(zip(roles,a)) for i,a in enumerate(data['limits'])}
    ids=[t['id'] for t in items]
    assert len(set(ids))==len(ids)
    pred={t['id']:t['after'] for t in items}
    d={t['id']:t['hours'] for t in items}
    team={t['id']:t['team'] for t in items}
    phase={t['id']:t['stage'] for t in items}
    succ={i:[j for j in ids if i in pred[j]] for i in ids}
    need={i:len(team[i]) for i in ids}
    for t in items:
        i=t['id']
        assert d[i]>0 and int(d[i])==d[i] and need[i]==len(set(team[i]))>0
        assert all(0<limits[phase[i]][r]<=40 for r in team[i])
        assert all(j in ids and phase[j]<=phase[i] for j in pred[i])
        assert sum(t['uc_hours'])==need[i]*d[i] and min(t['uc_hours'])>=0
    assert [sum(t['uc_hours'][j] for t in items) for j in range(len(data['uc']))]==[u[2] for u in data['uc']]

    def order(priority):
        ranks={i:k for k,i in enumerate(priority)}
        ready={i for i in ids if not pred[i]}
        rest={i:len(pred[i]) for i in ids}
        seq=[]
        while ready:
            i=min(ready,key=lambda j:(phase[j],ranks[j]))
            ready.remove(i)
            seq.append(i)
            for k in succ[i]:
                rest[k]-=1
                if rest[k]==0:ready.add(k)
        assert len(seq)==len(ids),'В графе есть цикл'
        return seq

    # Прямой и обратный проходы CPM без ресурсных ограничений.
    topo=order(ids)
    es,ef,ls,lf,free={},{},{},{},{}
    for i in topo:
        es[i]=max((ef[j] for j in pred[i]),default=0)
        ef[i]=es[i]+d[i]
    lower=max(ef.values())
    for i in reversed(topo):
        lf[i]=min((ls[j] for j in succ[i]),default=lower)
        ls[i]=lf[i]-d[i]
        free[i]=min((es[j] for j in succ[i]),default=lower)-ef[i]
    # Знак минус нужен для сортировки по убыванию. Запас каждой роли равен 1.
    scores={}
    for i in ids:
        scores[i]=[ls[i]-es[i],free[i],ls[i],lf[i],ls[i]+lf[i],
                   -d[i]-sum(d[j] for j in succ[i]),-d[i],-len(succ[i]),
                   -d[i]*need[i],-need[i],-need[i]-sum(need[j] for j in succ[i]),
                   -need[i]/d[i]]
    # Для каждой роли распределяем недельный лимит между днями.
    # Первые дни получают по одному часу остатка. Смена начинается в 09:00.
    def calendar(p,r,full):
        m=40 if full else limits[p][r]
        hours=[8*day+h for day in range(5) for h in range(m//5+int(day<m%5))]
        return [40*w+h for w in range(sum(d.values())//max(1,m)+len(ids)+2) for h in hours]
    calendars={(full,p,r):calendar(p,r,full) for full in (True,False)
               for p in limits for r in roles if limits[p][r]}
    # Совместные работы используют одинаковые окна двух разработчиков.
    assert all(len({limits[phase[i]][r] for r in team[i]})==1 for i in ids)
    def schedule(seq,full):
        slots={}
        finish={}
        offset=0
        for p in limits:
            busy={r:[] for r in roles}
            for i in seq:
                if phase[i]!=p:continue
                earliest=max([offset]+[finish[j] for j in pred[i]])
                cal=calendars[full,p,team[i][0]]
                pos=bisect.bisect_left(cal,earliest-offset)
                # Серийная схема SGS с поиском первого свободного интервала
                # в рабочих часах роли. Задачи не прерываются другими задачами.
                for a,b in sorted(x for r in team[i] for x in busy[r]):
                    if pos+d[i]<=a:break
                    pos=max(pos,b)
                for r in team[i]:busy[r].append((pos,pos+d[i]))
                slots[i]=[offset+h for h in cal[pos:pos+d[i]]]
                finish[i]=slots[i][-1]+1
            offset=max(finish.values())
            if not full:offset=40*math.ceil(offset/40)
        return max(finish.values()),slots
    def verify(slots,full):
        used=set()
        weeks=Counter()
        for i in ids:
            ts=slots[i]
            assert len(ts)==d[i] and ts==sorted(ts)
            assert all(slots[j][-1]<ts[0] for j in pred[i])
            for h in ts:
                for r in team[i]:
                    assert (h,r) not in used
                    used.add((h,r))
                    weeks[phase[i],r,h//40]+=1
        assert all(v<=(40 if full else limits[p][r]) for (p,r,w),v in weeks.items())
        assert len(used)==sum(u[2] for u in data['uc'])
    phases={p:[i for i in ids if phase[i]==p] for p in limits}
    fixed={}
    cache={}
    best=None
    def trial(label,priority):
        nonlocal best
        seq=order(priority)
        # Кэш только для полностью совпадающих топологических списков.
        key=tuple(seq)
        if key not in cache:
            a,straight=schedule(seq,True)
            b,actual=schedule(seq,False)
            verify(straight,True)
            verify(actual,False)
            cache[key]=(a,b)
        a,b=cache[key]
        if best is None or (a,b)<best[:2]:
            best=(a,b,label,seq)
        return [a,b]
    for k,label in enumerate(RULES):
        fixed[label]=trial(label,sorted(ids,key=lambda i:(scores[i][k],i)))
    rng=random.Random(seed)
    hist=Counter()
    for j in range(n):
        perm=ids.copy()
        rng.shuffle(perm)
        hist[tuple(trial('RND '+str(j+1),perm))]+=1
    a,b,winner,seq=best
    _,straight=schedule(seq,True)
    _,actual=schedule(seq,False)
    print('CPM:',lower,'ч. Правила (полное и частичное участие):',fixed)
    print('Случайные списки, (часы 5/2, часы с лимитами):',hist)
    print('Выбран',winner,seq)
    print('Полная доступность:',a,stamp(start,a,True))
    print('С лимитами:',b,stamp(start,b,True))
    for p,g in phases.items():
        print('Этап',p,sum(d[i]*need[i] for i in g),'чел.-ч')
        for s in [straight,actual]:
            print(stamp(start,min(s[i][0] for i in g)),stamp(start,max(s[i][-1] for i in g)+1,True))
    return dict(cpm=lower,times={i:[es[i],ef[i],ls[i],lf[i],ls[i]-es[i],free[i]] for i in ids},
                fixed=fixed,random=[[a,b,v] for (a,b),v in sorted(hist.items())],
                winner=winner,order=seq,full=straight,limited=actual,seed=seed,n=n)
if __name__=='__main__':
    result=solve()
    (BASE/'plan_results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
