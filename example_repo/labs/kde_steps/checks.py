"""The lab's checks. lab_build.py runs them after the steps that they look at.

They look at the variables Xtr, Xts, G, density, htest, loglike and hbest, so keep those names.
A check is a first look, and not a grade.
"""
import numpy as np

from llmgrader_lab.steps import Checks


class KdeChecks:
    def __init__(self, points, density, width):
        self.points, self.density, self.width = points, density, width

    def points_check(self):
        """Look at the points"""
        c = Checks()
        X, Xts = np.asarray(self.points.Xtr), np.asarray(self.points.Xts)
        if not c.that("n-points", X.shape == Xts.shape == (500, 2),
                      f"Xtr has shape {X.shape} and Xts has {Xts.shape}. Each should be (500, 2)", ok="500 points in each half"):
            return c
        left = X[X[:, 0] < 0.3]                 # about halfway between the clusters
        share = len(left) / len(X)
        c.that("cluster-sizes", abs(share - 0.6) < 0.09,
               f"{share:.0%} of the points are in the left cluster, and about 60% is expected",
               ok=f"{share:.0%} of the points are in the left cluster")
        r = np.corrcoef(left.T)[0, 1]
        c.that("cluster-shape", r > 0.5,
               f"the left cluster should be tilted. Its x and y have a correlation of {r:.2f}, and about 0.7 is expected",
               ok="the left cluster is tilted")
        return c

    def density_check(self):
        """Look at the three densities"""
        c = Checks()
        X, G = np.asarray(self.points.Xtr), np.asarray(self.density.G)
        found = [np.ravel(d) for d in self.density.density]
        sizes = [len(d) for d in found]
        if not c.that("one-per-width", sizes == [len(G)] * 3,
                      f"density should have 3 estimates, each with one number for each of the {len(G)} points of G. "
                      f"It has the sizes {sizes}"):
            return c
        # At the widest width, much of the density is outside the grid.
        x, y = (np.unique(np.round(G[:, i], 9)) for i in (0, 1))
        cell = (x[1] - x[0]) * (y[1] - y[0])
        total = [float(d.sum() * cell) for d in found[:2]]
        c.that("sums-to-one", all(abs(t - 1) < 0.03 for t in total),
               f"a density should add up to 1 over the plane. Yours add up to {total[0]:.2f} and {total[1]:.2f}, "
               "at widths 0.1 and 0.25", ok="each density adds up to about 1")
        # A kernel of standard deviation h adds h**2 to the variance of the points.
        p = found[1] / found[1].sum()
        added = float(p @ G[:, 0]**2 - (p @ G[:, 0])**2 - X[:, 0].var())
        c.that("width-is-std", 0.03 < added < 0.1,
               f"a kernel with a standard deviation of 0.25 adds 0.06 to the variance of x. Yours adds {added:.2f}")
        return c

    def width_check(self):
        """Look at the scores of the widths"""
        c = Checks()
        h, score = np.ravel(self.width.htest), np.ravel(self.width.loglike)
        best = float(self.width.hbest)
        if not c.that("one-score-per-width", len(h) == len(score) and len(h) > 2 and np.isfinite(score).all(),
                      f"htest has {len(h)} widths, and loglike has {np.isfinite(score).sum()} numbers"):
            return c
        top = float(h[np.argmax(score)])
        c.that("best-has-top-score", np.isclose(best, top), f"hbest is {best:.2f}, and the top score is at {top:.2f}",
               ok=f"the best width is {best:.2f}")
        c.that("best-is-inside", h.min() < top < h.max(),
               f"the best width, {top:.2f}, is the {'smallest' if top == h.min() else 'largest'} one tried, so a better one "
               "may lie beyond it. Which points give the score?")
        c.that("score-per-point", -3 < score.max() < -1, f"the top score is {score.max():.1f}, and an average "
               "log-likelihood per point is near -2.3")
        return c
