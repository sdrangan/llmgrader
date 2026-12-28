# Expected results

With 500 points to fit and 500 to test, the numbers change a little from one seed to the next.
The reference uses seed 1.

| Quantity | Reference | Typical range |
|---|---|---|
| Mean of the points | (-0.33, 0.38) | (-0.3 ± 0.15, 0.4 ± 0.1) |
| Best width, on new points | 0.20 | 0.15 to 0.35 |
| Log-likelihood per new point, best width | -2.28 | -2.4 to -2.2 |
| Peak of the KDE at width 0.1 | 0.37 | 0.3 to 0.5 |
| Peak of the KDE at width 0.25 | 0.25 | 0.2 to 0.28 |
| Peak of the KDE at width 1.5 | 0.040 | 0.035 to 0.045 |
| Peak of the true density | 0.32 | exact |

## Common mistakes

- The left cluster is not tilted: the 0.4 off the diagonal of its covariance was left out.
- The width is scored on the points used in the fit. The smallest width then always wins.
- SciPy's `gaussian_kde` takes `bw_method` as a multiple of the spread of the data, not as the width.
