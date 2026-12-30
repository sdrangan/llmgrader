# Density estimation lab

Run `python lab_build.py`. My points use seed 7.

## Which width is best?

I used **h = 0.27**. I fitted the KDE on 500 points and scored it on the 500 others. At 0.1 the estimate follows single
points, so new points often land in the gaps and get a low density. At 1.5 everything is blurred: the two clusters
become one, and the peak is far too low.
