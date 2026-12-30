"""Part 1: the points."""
import matplotlib.pyplot as plt
import numpy as np


class Points:
    def __init__(self, seed=1):
        self.seed = seed                # use your own, so that your points are yours
        self.n = 1000                   # 500 to fit, and 500 to test
        self.prob = np.array([0.6, 0.4])
        self.mu = np.array([[-1.5, 0], [1.5, 1]])

    def draw(self):
        """Draw the points, and split them into halves"""
        rng = np.random.default_rng(self.seed)
        # TODO:  Set the covariances of the two clusters: cov[k] is the covariance of cluster k
        # BEGIN SOLUTION
        cov = np.array([[[0.6, 0.4], [0.4, 0.5]],
                        [[0.2, 0.0], [0.0, 0.2]]])
        # BEGIN TODO
        # cov = ...
        # END SOLUTION

        # TODO:  Draw self.n points. First pick a cluster for each point.
        #   Then set self.Xtr and self.Xts to the first and the second half. Each row is a point
        # BEGIN SOLUTION
        cluster = rng.choice(2, size=self.n, p=self.prob)
        X = np.array([rng.multivariate_normal(self.mu[k], cov[k]) for k in cluster])
        self.Xtr, self.Xts = X[:self.n//2], X[self.n//2:]
        # BEGIN STUB
        # self.Xtr = ...
        # self.Xts = ...
        # END SOLUTION

    def plot(self):
        """Plot the training points"""
        # TODO:  Create a scatter plot of self.Xtr, with labeled axes, and return the figure
        # BEGIN SOLUTION
        fig, ax = plt.subplots(figsize=(5.4, 4.2))
        ax.scatter(self.Xtr[:, 0], self.Xtr[:, 1], s=9, alpha=0.6)
        ax.set(xlabel="x", ylabel="y", title=f"{len(self.Xtr)} points", aspect="equal")
        return fig
        # END SOLUTION
