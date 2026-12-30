"""Part 1: the points."""
import matplotlib.pyplot as plt
import numpy as np


class Points:
    def __init__(self, seed=7):
        self.seed = seed                # use your own, so that your points are yours
        self.n = 1000                   # 500 to fit, and 500 to test
        self.prob = np.array([0.6, 0.4])
        self.mu = np.array([[-1.5, 0], [1.5, 1]])

    def draw(self):
        """Draw the points, and split them into halves"""
        rng = np.random.default_rng(self.seed)
        # TODO:  Set the covariances of the two clusters: cov[k] is the covariance of cluster k
        cov = [np.array([[0.6, 0.0], [0.0, 0.5]]), 0.2*np.eye(2)]

        # TODO:  Draw self.n points. First pick a cluster for each point.
        #   Then set self.Xtr and self.Xts to the first and the second half. Each row is a point
        left = rng.random(self.n) < self.prob[0]
        a, b = (rng.multivariate_normal(self.mu[k], cov[k], self.n) for k in (0, 1))
        X = np.where(left[:, None], a, b)
        self.Xtr, self.Xts = np.split(X, 2)

    def plot(self):
        """Plot the training points"""
        # TODO:  Create a scatter plot of self.Xtr, with labeled axes, and return the figure
        fig, ax = plt.subplots(figsize=(5, 4))
        ax.plot(*self.Xtr.T, ".", ms=4, color="tab:green")
        ax.set_xlabel("x"); ax.set_ylabel("y"); ax.axis("equal"); ax.grid()
        return fig
