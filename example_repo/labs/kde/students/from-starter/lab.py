"""Lab: density estimation. Run it from this folder: python lab.py"""
import os

import matplotlib.pyplot as plt
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KernelDensity

# Use your own seed, so that your points are yours
seed = 2026
rng = np.random.default_rng(seed)
os.makedirs("results", exist_ok=True)     # copy_results copies from here to results_final
n = 1000                               # 500 to fit, and 500 to test

# ---- Part 1: the points ----

# TODO:  Set the means and covariances of the two clusters.
#   mu[k] is the mean of cluster k, and cov[k] is its covariance
prob = np.array([0.6, 0.4])
mu = np.array([[-1.5, 0], [1.5, 1]])
cov = np.array([[[0.6, 0.4], [0.4, 0.5]], [[0.2, 0], [0, 0.2]]])

# TODO:  Draw n points. First pick a cluster for each point.
#   X[i,:] is point i
X = np.zeros((n, 2))
cluster = np.zeros(n, dtype=int)
for i in range(n):
    if rng.random() > prob[0]:
        cluster[i] = 1
    X[i, :] = rng.multivariate_normal(mu[cluster[i]], cov[cluster[i]])

# TODO:  Split the points into halves for training and test
Xtr, Xts = train_test_split(X, test_size=0.5, random_state=seed)

# TODO:  Create a 2D scatter plot of the training points, with labeled axes
scatter_file = "results/scatter.png"
fig, ax = plt.subplots(figsize=(5.4, 4.2))
ax.plot(Xtr[:, 0], Xtr[:, 1], 'k+')
ax.set_xlabel('x')
ax.set_ylabel('y')
fig.savefig(scatter_file, dpi=110, bbox_inches="tight")

# ---- Part 2: the density ----

# TODO:  Fit a KDE with a Gaussian kernel for each width.
#   Evaluate the density at the grid points G, append it to density, and plot it in axes ax.
#   density[k][i] is the density at G[i,:] for widths[k]
kde_file = "results/kde.png"
widths = [0.1, 0.25, 1.5]
density = []
x, y = np.linspace(-4.5, 4, 120), np.linspace(-3, 3.5, 120)
G = np.array([[xi, yi] for yi in y for xi in x])
fig, axes = plt.subplots(1, len(widths), figsize=(12, 3.6))
for ax, h in zip(axes, widths):
    ax.set(title=f"Width {h}", xlabel="x", ylabel="y")
    model = KernelDensity(bandwidth=h, kernel="gaussian")
    model.fit(Xtr)
    density.append(np.exp(model.score_samples(G)))
    Z = density[-1].reshape(120, 120)
    c = ax.contour(x, y, Z, 12)
    fig.colorbar(c, ax=ax)
fig.savefig(kde_file, dpi=100, bbox_inches="tight")

# ---- Part 3: the best width ----

# TODO:  Find the average log-likelihood per point for each width in htest,
#   using points that were not used in the fit. Set hbest to the best width
width_file = "results/width.png"
htest = np.geomspace(0.05, 2, 25)
loglike = []
for h in htest:
    model = KernelDensity(bandwidth=h).fit(Xtr)
    loglike.append(np.mean(model.score_samples(Xts)))
hbest = htest[np.argmax(loglike)]
fig, ax = plt.subplots(figsize=(5.4, 3.6))
ax.semilogx(htest, loglike, "o-")
ax.set(xlabel="Kernel width", ylabel="Log-likelihood per test point", title=f"Best width: {hbest:.2f}")
ax.grid()
fig.savefig(width_file, dpi=110, bbox_inches="tight")
