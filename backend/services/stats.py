"""
가설 검정용 통계 함수 (표준 라이브러리만 사용).

표본이 작으므로 정규 근사 대신 정확 검정과 순열·부트스트랩을 쓴다.
난수는 시드를 고정해 같은 데이터면 항상 같은 값이 나온다.
"""
import math
import random
from itertools import combinations
from statistics import mean, median

SEED = 20261224
MAX_EXACT = 20000  # 조합 수가 이 이하이면 전수 계산


def sign_test_p(successes, n):
    """양측 이항(부호) 검정 p. 귀무가설: 성공 확률 50%"""
    if n == 0:
        return None
    tail = sum(math.comb(n, k) for k in range(min(successes, n - successes) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def perm_test_p(a, b, stat=mean, iters=10000):
    """두 집단의 통계량 차이에 대한 양측 순열검정 p. 한쪽이 2건 미만이면 None"""
    if len(a) < 2 or len(b) < 2:
        return None
    observed = abs(stat(a) - stat(b))
    pooled, k = list(a) + list(b), len(a)
    eps = 1e-12
    if math.comb(len(pooled), k) <= MAX_EXACT:
        hits = total = 0
        index = range(len(pooled))
        for chosen in combinations(index, k):
            picked = set(chosen)
            x = [pooled[i] for i in chosen]
            y = [pooled[i] for i in index if i not in picked]
            hits += abs(stat(x) - stat(y)) >= observed - eps
            total += 1
        return hits / total
    rng = random.Random(SEED)
    hits = 0
    for _ in range(iters):
        rng.shuffle(pooled)
        hits += abs(stat(pooled[:k]) - stat(pooled[k:])) >= observed - eps
    return (hits + 1) / (iters + 1)


def boot_ci(xs, stat=median, iters=5000, level=0.95):
    """부트스트랩 백분위 신뢰구간 (하한, 상한). 3건 미만이면 None"""
    if len(xs) < 3:
        return None
    rng = random.Random(SEED)
    values = sorted(stat(rng.choices(xs, k=len(xs))) for _ in range(iters))
    cut = (1 - level) / 2
    return values[int(cut * iters)], values[min(iters - 1, int((1 - cut) * iters))]


def _ranks(xs):
    """평균 순위 (동점은 평균)"""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def pearson(xs, ys):
    """피어슨 상관. 3건 미만이거나 한쪽 분산이 0이면 None"""
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    mx, my = mean(xs), mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(sxx * syy)


def spearman(xs, ys, iters=10000):
    """스피어만 순위상관과 순열 p → (rho, p). 계산 불가면 (None, None)"""
    if len(xs) != len(ys) or len(xs) < 4:
        return None, None
    rx, ry = _ranks(xs), _ranks(ys)
    rho = pearson(rx, ry)
    if rho is None:
        return None, None
    rng = random.Random(SEED)
    hits = 0
    for _ in range(iters):
        rng.shuffle(ry)
        hits += abs(pearson(rx, ry)) >= abs(rho) - 1e-12
    return rho, (hits + 1) / (iters + 1)
