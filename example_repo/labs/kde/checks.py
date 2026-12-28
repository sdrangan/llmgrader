"""The lab's checks. llmgrader_lab runs them on your code:

    llmgrader_lab check labs/kde --part 1

They look at the variables that lab.py leaves, so keep the names Xtr, G, density,
htest, loglike and hbest. A check is a first look, and not a grade.
"""
import numpy as np


def points(checks):
    """Part 1: the points that are fitted."""
    v = checks.run("lab.py")
    X = np.asarray(v["Xtr"])
    if not checks.that("n-points", X.shape == (500, 2), f"Xtr has shape {X.shape}, not (500, 2)"):
        return
    left = X[X[:, 0] < 0.3]                 # about halfway between the clusters
    share = len(left) / len(X)
    checks.that("cluster-sizes", abs(share - 0.6) < 0.09,
                f"{share:.0%} of the points are in the left cluster, and about 60% is expected")
    r = np.corrcoef(left.T)[0, 1]
    checks.that("cluster-shape", r > 0.5,
                f"the left cluster should be tilted. Its x and y have a correlation of {r:.2f}, and about 0.7 is expected")


def density(checks):
    """Part 2: density[k] is the estimate for width k, at each point of the grid G."""
    v = checks.run("lab.py")
    X, G = np.asarray(v["Xtr"]), np.asarray(v["G"])
    found = [np.ravel(d) for d in v["density"]]
    sizes = [len(d) for d in found]
    if not checks.that("one-per-width", sizes == [len(G)] * 3,
                       f"density should have 3 estimates, each with one number for each of the {len(G)} points of G. "
                       f"It has the sizes {sizes}"):
        return
    # At the widest width, much of the density is outside the grid.
    x, y = (np.unique(np.round(G[:, i], 9)) for i in (0, 1))
    cell = (x[1] - x[0]) * (y[1] - y[0])
    total = [float(d.sum() * cell) for d in found[:2]]
    checks.that("sums-to-one", all(abs(t - 1) < 0.03 for t in total),
                f"a density should add up to 1 over the plane. Yours add up to {total[0]:.2f} and {total[1]:.2f}, "
                "at widths 0.1 and 0.25")
    # A kernel of standard deviation h adds h**2 to the variance of the points.
    p = found[1] / found[1].sum()
    added = float(p @ G[:, 0]**2 - (p @ G[:, 0])**2 - X[:, 0].var())
    checks.that("width-is-std", 0.03 < added < 0.1,
                f"a kernel with a standard deviation of 0.25 adds 0.06 to the variance of x. Yours adds {added:.2f}")


def width(checks):
    """Part 3: loglike[i] is the score of the width htest[i], and hbest is the best width."""
    v = checks.run("lab.py")
    h, score, best = np.ravel(v["htest"]), np.ravel(v["loglike"]), float(v["hbest"])
    if not checks.that("one-score-per-width", len(h) == len(score) and len(h) > 2 and np.isfinite(score).all(),
                       f"htest has {len(h)} widths, and loglike has {np.isfinite(score).sum()} numbers"):
        return
    top = float(h[np.argmax(score)])
    checks.that("best-has-top-score", np.isclose(best, top), f"hbest is {best:.2f}, and the top score is at {top:.2f}")
    checks.that("best-is-inside", h.min() < top < h.max(),
                f"the best width, {top:.2f}, is the {'smallest' if top == h.min() else 'largest'} one tried, so a better one "
                "may lie beyond it. Which points give the score?")
    checks.that("score-per-point", -3 < score.max() < -1, f"the top score is {score.max():.1f}, and an average "
                "log-likelihood per point is near -2.3")
