import os

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

os.makedirs("results", exist_ok=True)
SEED = 7
N = 500


def sample(n, rng):
    left = rng.random(n) < 0.6
    a = rng.multivariate_normal([-1.5, 0], [[0.6, 0.4], [0.4, 0.5]], n)
    b = rng.multivariate_normal([1.5, 1], 0.2*np.eye(2), n)
    return np.where(left[:, None], a, b)


def kde(q, data, h):
    d2 = ((q[:, None, :] - data[None, :, :])**2).sum(-1)
    return np.exp(-d2/(2*h**2)).mean(1)/(2*np.pi*h**2)


rng = np.random.default_rng(SEED)
Xtr, Xts = sample(N, rng), sample(N, rng)

plt.figure(figsize=(5, 4))
plt.plot(Xtr[:, 0], Xtr[:, 1], ".", ms=4, color="tab:blue")
plt.xlabel("x"); plt.ylabel("y"); plt.axis("equal"); plt.grid()
plt.savefig("results/scatter.png", dpi=100)

gx, gy = np.linspace(-4.5, 4, 90), np.linspace(-3, 3.5, 90)
G = np.array([(x, y) for y in gy for x in gx])
density = [kde(G, Xtr, h) for h in (0.1, 0.25, 1.5)]
fig, ax = plt.subplots(1, 3, figsize=(12, 3.6))
for a, h, d in zip(ax, (0.1, 0.25, 1.5), density):
    c = a.contourf(gx, gy, d.reshape(90, 90), 20)
    a.set_title(f"h = {h}"); a.set_xlabel("x"); a.set_ylabel("y"); fig.colorbar(c, ax=a)
fig.tight_layout(); fig.savefig("results/kde.png", dpi=90)

htest = np.linspace(0.06, 1.2, 30)
loglike = [np.log(kde(Xts, Xtr, h) + 1e-300).mean() for h in htest]
hbest = htest[np.argmax(loglike)]
plt.figure(figsize=(5, 3.6))
plt.plot(htest, loglike); plt.plot(hbest, max(loglike), "ro")
plt.xlabel("h"); plt.ylabel("average log density of the check points"); plt.grid(); plt.tight_layout()
plt.savefig("results/width.png", dpi=100)
print(f"best h = {hbest:.2f}, score {max(loglike):.2f}")
