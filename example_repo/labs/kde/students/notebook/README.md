Everything is in `lab.ipynb` (Restart & Run All). Needs numpy, scipy and matplotlib.

**Part (c).** The best kernel width is 0.22, from the log-likelihood of 500 validation points. If the width is too small,
the KDE overfits: it is only high right at the training points. If it is too large, it underfits: the two clusters are
smeared into one, and the density is spread over places with no points.
