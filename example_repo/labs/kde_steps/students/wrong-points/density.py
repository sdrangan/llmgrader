"""Part 2: the density of the points."""
import matplotlib.pyplot as plt
import numpy as np


def kde(X, G, h):
    """The Gaussian KDE of the points X with width h, at each row of G"""
    # TODO:  Put a round Gaussian with standard deviation h on each point of X, and
    #   return their average at each point of G
    total = np.zeros(len(G))
    for point in X:
        total += np.exp(-((G - point)**2).sum(axis=1)/(2*h**2))
    return total/(len(X)*2*np.pi*h**2)


class Density:
    def __init__(self, points):
        self.points = points            # points.Xtr has the points to fit
        self.widths = [0.1, 0.25, 1.5]
        self.x, self.y = np.linspace(-4.5, 4, 100), np.linspace(-3, 3.5, 80)
        self.G = np.array([[xi, yi] for yi in self.y for xi in self.x])     # each row is a point of the grid

    def fit(self):
        """Fit a KDE with each width"""
        # TODO:  Set self.density to a list: density[k][i] is the density at G[i,:] for widths[k]
        self.density = []
        for h in self.widths:
            self.density.append(kde(self.points.Xtr, self.G, h))

    def plot(self):
        """Plot the three densities"""
        fig, axes = plt.subplots(1, len(self.widths), figsize=(12, 3.6))
        for ax, h, p in zip(axes, self.widths, self.density):
            ax.set(title=f"Width {h}", xlabel="x", ylabel="y")
            # TODO:  Plot the density p in the axes ax
            c = ax.contourf(self.x, self.y, p.reshape(len(self.y), -1), 20)
            fig.colorbar(c, ax=ax)
        return fig
