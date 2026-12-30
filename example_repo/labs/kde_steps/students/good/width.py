"""Part 3: the best width."""
import matplotlib.pyplot as plt
import numpy as np

from density import kde


class Width:
    def __init__(self, points):
        self.points = points
        self.htest = np.geomspace(0.05, 2, 25)

    def score(self):
        """Score each width"""
        # TODO:  Set self.loglike[i] to the average log-likelihood per point for the width htest[i],
        #   using points that were not used in the fit. Set self.hbest to the best width
        self.loglike = np.zeros(len(self.htest))
        for i, h in enumerate(self.htest):
            self.loglike[i] = np.mean(np.log(kde(self.points.Xtr, self.points.Xts, h)))
        self.hbest = self.htest[self.loglike.argmax()]

    def plot(self):
        """Plot the score against the width"""
        fig, ax = plt.subplots(figsize=(5.4, 3.6))
        ax.semilogx(self.htest, self.loglike, "o-")
        ax.set(xlabel="Kernel width", ylabel="Log-likelihood per test point", title=f"Best width: {self.hbest:.2f}")
        ax.grid()
        return fig
