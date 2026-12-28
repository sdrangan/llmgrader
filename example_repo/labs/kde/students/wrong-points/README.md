# Density estimation lab

Run `python lab.py`. It uses seed 7 and writes the three plots.

- **Points:** [plots/scatter.png](plots/scatter.png)
- **KDE at three widths:** [plots/kde.png](plots/kde.png)
- **Choosing the width:** [plots/width.png](plots/width.png)

## Which width is best?

I used **h = 0.26**. I fitted the KDE on 500 points and scored it on 500 other points. The average log
density is highest there (-2.54). At 0.1 the estimate follows single points, so new points often land in the
gaps and get a low density. At 1.5 everything is blurred: the two clusters become one, and the peak is far
too low.
