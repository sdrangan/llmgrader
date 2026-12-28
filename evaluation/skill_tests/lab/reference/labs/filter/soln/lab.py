"""Smooth a noisy step with a moving average, and choose its length."""
import os

import matplotlib.pyplot as plt
import numpy as np

seed = 1
rng = np.random.default_rng(seed)
t = np.arange(200)
clean = (t >= 100).astype(float)
noisy = clean + 0.3 * rng.standard_normal(len(t))
os.makedirs("plots", exist_ok=True)


def smooth(x, length):
    """The average of the length samples around each one."""
    # TODO: pad x at both ends, so that the result has its length, then average
    # BEGIN SOLUTION
    padded = np.pad(x, length // 2, mode="edge")
    return np.convolve(padded, np.ones(length) / length, mode="valid")
    # BEGIN STUB
    # return x
    # END SOLUTION


fig, axes = plt.subplots(1, 3, figsize=(12, 3.2), sharey=True)
for ax, length in zip(axes, [3, 15, 61]):
    ax.plot(t, noisy, ".", ms=3, color="0.6")
    ax.plot(t, smooth(noisy, length))
    ax.set(title=f"Length {length}", xlabel="Sample")
fig.savefig("plots/smooth.png", dpi=100, bbox_inches="tight")

# TODO: the mean squared error of each length against clean, and the best length
lengths = np.arange(1, 62, 2)
# BEGIN SOLUTION
errors = [np.mean((smooth(noisy, m) - clean) ** 2) for m in lengths]
best = lengths[np.argmin(errors)]
# BEGIN TODO
# errors = ...
# best = ...
# END SOLUTION
fig, ax = plt.subplots(figsize=(5, 3.2))
ax.plot(lengths, errors, "o-", ms=3)
ax.set(xlabel="Length", ylabel="Mean squared error", title=f"Best length: {best}")
ax.grid()
fig.savefig("plots/error.png", dpi=100, bbox_inches="tight")
