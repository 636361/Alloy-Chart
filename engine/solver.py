"""
Small, dependency-free linear algebra used by the charge calculator.

* lstsq(A, b)  - least-squares solution via Householder QR with column
                 pivoting (rank-revealing, numerically stable).
* nnls(A, b)   - non-negative least squares (Lawson & Hanson, 1974).
* rank(A)      - numerical rank.

Matrices are plain lists of rows.  Problem sizes here are tiny (a few
elements x a few master alloys), so clarity is preferred over speed.
"""

import math

EPS = 1e-12


def _householder_qr_pivot(A):
    """Return (R, Q^T-apply function, perm, rank) for A (m x n)."""
    m = len(A)
    n = len(A[0]) if m else 0
    R = [row[:] for row in A]
    perm = list(range(n))
    reflectors = []
    col_norms = [math.sqrt(sum(R[i][j] ** 2 for i in range(m))) for j in range(n)]
    ref_norm = max(col_norms) if col_norms else 0.0
    tol = max(m, n) * EPS * max(ref_norm, 1.0)
    rank = 0
    for k in range(min(m, n)):
        # column pivoting: bring the column with largest remaining norm forward
        best, best_j = -1.0, k
        for j in range(k, n):
            s = math.sqrt(sum(R[i][j] ** 2 for i in range(k, m)))
            if s > best:
                best, best_j = s, j
        if best <= tol:
            break
        if best_j != k:
            for row in R:
                row[k], row[best_j] = row[best_j], row[k]
            perm[k], perm[best_j] = perm[best_j], perm[k]
        x = [R[i][k] for i in range(k, m)]
        alpha = -math.copysign(math.sqrt(sum(v * v for v in x)), x[0] if x[0] != 0 else 1.0)
        v = x[:]
        v[0] -= alpha
        vnorm2 = sum(t * t for t in v)
        if vnorm2 > 0:
            for j in range(k, n):
                d = sum(v[i - k] * R[i][j] for i in range(k, m))
                f = 2.0 * d / vnorm2
                for i in range(k, m):
                    R[i][j] -= f * v[i - k]
        reflectors.append((k, v, vnorm2))
        rank += 1

    def apply_qt(b):
        y = b[:]
        for k, v, vnorm2 in reflectors:
            if vnorm2 == 0:
                continue
            d = sum(v[i - k] * y[i] for i in range(k, m))
            f = 2.0 * d / vnorm2
            for i in range(k, m):
                y[i] -= f * v[i - k]
        return y

    return R, apply_qt, perm, rank


def lstsq(A, b):
    """Minimum-residual solution of A x = b (basic solution if rank-deficient)."""
    m = len(A)
    n = len(A[0]) if m else 0
    if n == 0:
        return []
    R, apply_qt, perm, r = _householder_qr_pivot(A)
    y = apply_qt(list(b))
    z = [0.0] * n
    for i in range(r - 1, -1, -1):
        s = y[i] - sum(R[i][j] * z[j] for j in range(i + 1, r))
        z[i] = s / R[i][i]
    x = [0.0] * n
    for k in range(n):
        x[perm[k]] = z[k]
    # one step of iterative refinement for extra accuracy
    res = [b[i] - sum(A[i][j] * x[j] for j in range(n)) for i in range(m)]
    if any(abs(t) > 0 for t in res):
        y2 = apply_qt(res)
        z2 = [0.0] * n
        for i in range(r - 1, -1, -1):
            s = y2[i] - sum(R[i][j] * z2[j] for j in range(i + 1, r))
            z2[i] = s / R[i][i]
        for k in range(n):
            x[perm[k]] += z2[k]
    return x


def rank(A):
    if not A or not A[0]:
        return 0
    return _householder_qr_pivot(A)[3]


def nnls(A, b, max_iter=None):
    """Solve min ||A x - b|| subject to x >= 0 (Lawson-Hanson active set)."""
    m = len(A)
    n = len(A[0]) if m else 0
    if n == 0:
        return []
    max_iter = max_iter or 30 * n + 50
    scale = max(1.0, max(abs(v) for v in b) if b else 1.0)
    tol = 1e-10 * scale

    def residual(x):
        return [b[i] - sum(A[i][j] * x[j] for j in range(n)) for i in range(m)]

    def gradient(x):
        r = residual(x)
        return [sum(A[i][j] * r[i] for i in range(m)) for j in range(n)]

    x = [0.0] * n
    P, Z = [], list(range(n))
    w = gradient(x)
    it = 0
    while Z and max(w[j] for j in Z) > tol and it < max_iter:
        it += 1
        t = max(Z, key=lambda j: w[j])
        Z.remove(t)
        P.append(t)
        while True:
            it += 1
            sub = [[A[i][j] for j in P] for i in range(m)]
            sP = lstsq(sub, b)
            s = [0.0] * n
            for idx, j in enumerate(P):
                s[j] = sP[idx]
            if all(s[j] > 0 for j in P) or it > max_iter:
                x = s
                break
            alpha = min(x[j] / (x[j] - s[j]) for j in P if s[j] <= 0)
            x = [x[j] + alpha * (s[j] - x[j]) for j in range(n)]
            for j in P[:]:
                if x[j] <= tol * 1e-3:
                    x[j] = 0.0
                    P.remove(j)
                    Z.append(j)
            if not P:
                break
        w = gradient(x)
    return [max(0.0, v) for v in x]
