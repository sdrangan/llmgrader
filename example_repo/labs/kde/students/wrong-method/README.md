# Density estimation lab

Run `python lab.py`. It uses seed 7 and writes the three plots in `results/`.

- **Points:** [results_final/scatter.png](results_final/scatter.png)
- **KDE at three widths:** [results_final/kde.png](results_final/kde.png)
- **Choosing the width:** [results_final/width.png](results_final/width.png)

## Which width is best?

I used **h = 0.22**. The average log density is a little higher at the small widths, but there the plot has
too many bumps to be right, so I took a width in the middle. At 0.1 the estimate follows single points, so new points often land in the
gaps and get a low density. At 1.5 everything is blurred: the two clusters become one, and the peak is far
too low.
