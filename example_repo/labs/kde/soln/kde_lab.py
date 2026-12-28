"""Reference solution: draw 2D points, and estimate their density.

Run it from the lab folder:  python soln/kde_lab.py
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import multivariate_normal
from sklearn.neighbors import KernelDensity

# The distribution: two Gaussian clusters
WEIGHTS = [0.6, 0.4]
MEANS = [[-1.5, 0.0], [1.5, 1.0]]
COVS = [[[0.6, 0.4], [0.4, 0.5]], [[0.2, 0.0], [0.0, 0.2]]]
WIDTHS = [0.1, 0.25, 1.5]


def draw_points(n, rng):
    """n points, as an (n, 2) array. Each point first picks a cluster."""
    cluster = rng.choice(len(WEIGHTS), size=n, p=WEIGHTS)
    return np.array([rng.multivariate_normal(MEANS[k], COVS[k]) for k in cluster])


def kde(points, width):
    """A Gaussian kernel of standard deviation `width` on every point."""
    return KernelDensity(kernel="gaussian", bandwidth=width).fit(points)


def grid(m=121):
    x, y = np.linspace(-4.5, 4, m), np.linspace(-3, 3.5, m)
    X, Y = np.meshgrid(x, y)
    return X, Y, np.column_stack([X.ravel(), Y.ravel()])


def main(out, seed=1, n=500):
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    train, test = draw_points(n, rng), draw_points(n, rng)

    fig, ax = plt.subplots(figsize=(5.4, 4.2))
    ax.scatter(*train.T, s=9, color="#57068C", alpha=.6)
    ax.set(xlabel="x", ylabel="y", title=f"{n} points", xlim=(-4.5, 4), ylim=(-3, 3.5), aspect="equal")
    fig.tight_layout(); fig.savefig(out/"scatter.png", dpi=110)

    X, Y, G = grid()
    truth = sum(w*multivariate_normal(m, c).pdf(G) for w, m, c in zip(WEIGHTS, MEANS, COVS))
    panels = [(f"KDE, width {h}", np.exp(kde(train, h).score_samples(G))) for h in WIDTHS] + [("True density", truth)]
    fig, axes = plt.subplots(1, 4, figsize=(14, 3.4))
    for ax, (title, z) in zip(axes, panels):
        im = ax.pcolormesh(X, Y, z.reshape(X.shape), cmap="magma", shading="auto")
        ax.set(title=title, xlabel="x", ylabel="y", aspect="equal"); fig.colorbar(im, ax=ax, shrink=.75)
    fig.tight_layout(); fig.savefig(out/"kde.png", dpi=100)

    # Choose the width by the log-likelihood of points that were not used in the fit
    hs = np.geomspace(0.05, 2, 25)
    ll = [kde(train, h).score(test)/n for h in hs]
    best = hs[int(np.argmax(ll))]
    fig, ax = plt.subplots(figsize=(5.4, 3.6))
    ax.semilogx(hs, ll, "o-", color="#57068C"); ax.axvline(best, color="#B4570F", ls="--")
    ax.set(xlabel="Kernel width h", ylabel="Held-out log-likelihood per point", title=f"Best width: {best:.2f}"); ax.grid(alpha=.4)
    fig.tight_layout(); fig.savefig(out/"width.png", dpi=110)

    print(f"mean {train.mean(0).round(2)}, best width {best:.2f}, log-likelihood {max(ll):.2f}")
    for h in WIDTHS: print(f"  width {h}: {kde(train, h).score(test)/n:.2f}, peak {np.exp(kde(train, h).score_samples(G)).max():.3f}")
    print(f"  true density: peak {truth.max():.3f}")


if __name__ == "__main__":
    main(Path("plots"), *(int(a) for a in sys.argv[1:]))
