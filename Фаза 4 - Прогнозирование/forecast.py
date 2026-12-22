"""Дискретная недельная модель. Python 3.9+, без внешних зависимостей."""
import math, json
from datetime import date
from pathlib import Path
from collections import Counter
import random

BASE = Path(__file__).resolve().parent
DATA = json.loads((BASE/'input.json').read_text(encoding='utf-8'))
N, SEED = 100_000, 42173

def simulate(weeks, tasks, n=N, seed=SEED, check_dates=True):
    """weeks содержит понедельник, число закрытий и доступные минуты команды."""
    count = [w[1] for w in weeks]
    budget = [w[2] for w in weeks]
    triples = [row[3] for row in tasks]
    assert n > 0 and triples and min(count) >= 0 and max(count) > 0
    assert min(budget) >= 0 and max(budget) > 0
    assert all(0 <= a <= m <= b and b > 0 for a,m,b in triples)
    assert all(int(x)==x for x in count)
    assert not check_dates or all((date.fromisoformat(w[0])-
                date.fromisoformat(v[0])).days==7
               for v,w in zip(weeks,weeks[1:]))
    # Три независимых потока. Нулевые недели тоже могут выпадать.
    r1,r2,rt = [random.Random(seed+i) for i in range(3)]
    def finish(goal, samples, rng):
        k = 0
        while goal > 0:
            goal -= rng.choice(samples)
            k += 1
        return k
    first,second = Counter(), Counter()
    for _ in range(n):
        first[finish(len(tasks),count,r1)] += 1
        # В random.triangular порядок параметров: минимум, максимум, мода.
        total = sum(rt.triangular(a,b,m) for a,m,b in triples)
        second[finish(total,budget,r2)] += 1
    def describe(h):
        cdf = [0]
        for k in range(1,max(h)+1):
            cdf.append(cdf[-1]+h[k])
        assert cdf[-1] == n
        def quantile(p):
            return next(i for i,v in enumerate(cdf) if v >= math.ceil(n*p/100))
        k = quantile(80)
        assert cdf[k-1] < .8*n <= cdf[k]
        return dict(avg=sum(i*j for i,j in h.items())/n, p50=quantile(50),
                    p80=k,p90=quantile(90),before=cdf[k-1]/n,at=cdf[k]/n,
                    freq=[h[i] for i in range(len(cdf))],cdf=[x/n for x in cdf])
    return [describe(first),describe(second)]

def run(data=DATA):
    weeks,tasks=data['weeks'],data['tasks']
    result={'base':simulate(weeks,tasks)}
    if 'publication_weeks' in data:
        prior=data['publication_weeks']
        assert [w[:2] for w in prior]==[w[:2] for w in weeks]
        assert sum(w[2] for w in prior)==sum(w[2] for w in weeks)
        result['publication']=simulate(prior,tasks)
    if len(weeks)>2 and max(x[1] for x in weeks[:-2]) and max(x[2] for x in weeks[:-2]):
        result['short']=simulate(weeks[:-2],tasks,seed=SEED+20)
    # Отдельная проверка, если все работы последних двух фаз отнести к неделям публикации.
    if len(weeks)==10 and [sum(w[i] for w in weeks) for i in [1,2]]==[35,6050] and weeks[0][0]=='2026-10-05':
        grouped=[[w[0],*{0:(12,2130),4:(1,60),7:(22,3860)}.get(i,(0,0))] for i,w in enumerate(weeks)]
        result['grouped']=simulate(grouped,tasks,seed=SEED+30)
    for label,models in result.items():
        print(label, '   P50   P80   P90    F(P80-1)   F(P80)')
        for i,m in enumerate(models,1):
            print(f"Модель {i} {m['p50']:4} {m['p80']:5} {m['p90']:5}    {m['before']:7.2%}   {m['at']:7.2%}")
    return result

if __name__ == '__main__':
    result=run()
    (BASE/'forecast_results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
