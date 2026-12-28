#!/usr/bin/env python3
"""Mixture of two Gaussians: sampling, KDE and bandwidth selection by cross-validation."""
from dataclasses import dataclass
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.model_selection import GridSearchCV, KFold
from sklearn.neighbors import KernelDensity

OUT = Path(__file__).parent / "results"


@dataclass
class Cluster:
    mean: tuple
    cov: tuple

    def transform(self, z):
        """Turn standard normal points into points of this cluster."""
        return np.asarray(self.mean) + z @ np.linalg.cholesky(np.asarray(self.cov)).T


LEFT = Cluster((-1.5, 0.0), ((0.6, 0.4), (0.4, 0.5)))
RIGHT = Cluster((1.5, 1.0), ((0.2, 0.0), (0.0, 0.2)))


def draw(n, rng):
    z = rng.standard_normal((n, 2))
    is_left = rng.uniform(size=n) > 0.6
    return np.where(is_left[:, None], LEFT.transform(z), RIGHT.transform(z))


def plot_points(points):
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.scatter(points[:, 0], points[:, 1], marker="x", s=12, linewidths=0.7, color="darkgreen")
    ax.set(xlabel="$x_1$", ylabel="$x_2$")
    fig.savefig(OUT / "scatter.png", dpi=100, bbox_inches="tight")


def plot_surfaces(points, widths):
    gx, gy = np.meshgrid(np.linspace(-4.5, 4, 70), np.linspace(-3, 3.5, 70))
    grid = np.column_stack([gx.ravel(), gy.ravel()])
    fig = plt.figure(figsize=(13, 4.2))
    found = []
    for i, width in enumerate(widths, start=1):
        model = KernelDensity(bandwidth=width).fit(points)
        ax = fig.add_subplot(1, len(widths), i, projection="3d")
        found.append(np.exp(model.score_samples(grid)))
        ax.plot_surface(gx, gy, found[-1].reshape(gx.shape), cmap="viridis")
        ax.set(title=f"bandwidth = {width}", xlabel="$x_1$", ylabel="$x_2$")
    fig.savefig(OUT / "kde.png", dpi=90, bbox_inches="tight")
    return grid, found


def choose_width(points):
    grid = {"bandwidth": np.logspace(-1.3, 0.3, 24)}
    search = GridSearchCV(KernelDensity(), grid, cv=KFold(5, shuffle=True, random_state=0)).fit(points)
    widths = search.cv_results_["param_bandwidth"].astype(float)
    per_point = search.cv_results_["mean_test_score"] / (len(points) / 5)
    fig, ax = plt.subplots(figsize=(5, 3.6))
    ax.semilogx(widths, per_point, marker=".")
    ax.set(xlabel="bandwidth", ylabel="held-out log-likelihood per point (5 folds)")
    fig.savefig(OUT / "width.png", dpi=100, bbox_inches="tight")
    return widths, per_point, search.best_params_["bandwidth"]


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    Xtr = draw(1000, np.random.default_rng(99))[:500]
    plot_points(Xtr)
    G, density = plot_surfaces(Xtr, [0.1, 0.25, 1.5])
    htest, loglike, hbest = choose_width(Xtr)
    print("best bandwidth %.3f, score %.3f" % (hbest, max(loglike)))
