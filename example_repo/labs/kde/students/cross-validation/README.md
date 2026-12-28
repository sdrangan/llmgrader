# Density estimation

```
python3 lab.py      # writes results/scatter.png, results/kde.png, results/width.png
```

The bandwidth is chosen by 5-fold cross-validation, so every point is scored by a model that did not see it.
**Best bandwidth: 0.249** (held-out log-likelihood -2.222 per point).

* *Undersmoothing* (0.1): the surface has a spike at each group of points. This follows the sample, not the distribution,
  and the held-out folds get low density in between.
* *Oversmoothing* (1.5): the two hills merge into a single flat one, and the peak drops to about 0.04.
