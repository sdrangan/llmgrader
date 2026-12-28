# KDE lab

To run: `pip install scikit-learn matplotlib`, then `python lab.py`

The best width was 0.23. I trained on half of the points and tested on the other half.

When the width is too small, the density is just a bump on each training point, so it does badly on test points that
fall between them. That is why the curve drops quickly on the left side.
