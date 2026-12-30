# Expected results

With 500 points to fit and 500 to test, the numbers change a little from one seed to the next.
The reference uses seed 1, and the ranges are from 100 seeds.

| Quantity | Reference | Typical range |
|---|---|---|
| Best width, on new points | 0.20 | 0.15 to 0.3 |
| Log-likelihood per new point, best width | -2.26 | -2.4 to -2.2 |
| Peak of the KDE at width 0.1 | 0.40 | 0.3 to 0.55 |
| Peak of the KDE at width 0.25 | 0.23 | 0.2 to 0.31 |
| Peak of the KDE at width 1.5 | 0.039 | 0.035 to 0.045 |

## Common mistakes

- The left cluster is not tilted: the 0.4 off the diagonal of its covariance was left out.
- The width is scored on the points used in the fit. The smallest width then always wins.
- SciPy's `gaussian_kde` takes `bw_method` as a multiple of the spread of the data, not as the width.
