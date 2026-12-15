# Robotics -- Homework 1 Solutions

## Problem 1

(a)
\[
R(\theta) = \begin{bmatrix} \cos\theta & -\sin\theta \\ \sin\theta & \cos\theta \end{bmatrix}
\]

(b) With \(c_1 = \cos 30^\circ = \sqrt{3}/2\), \(s_1 = 1/2\), \(c_2 = \cos 60^\circ = 1/2\),
\(s_2 = \sqrt{3}/2\):

\[
R(30^\circ)R(60^\circ) =
\begin{bmatrix} c_1c_2 - s_1s_2 & -(c_1s_2 + s_1c_2) \\ s_1c_2 + c_1s_2 & c_1c_2 - s_1s_2 \end{bmatrix}
= \begin{bmatrix} 0 & -1 \\ 1 & 0 \end{bmatrix} = R(90^\circ),
\]

since \(c_1c_2 - s_1s_2 = \sqrt{3}/4 - \sqrt{3}/4 = 0\) and \(s_1c_2 + c_1s_2 = 1/4 + 3/4 = 1\).

Grading: (b) needs the product computed, not just the angle-addition identity quoted.

## Problem 2

(a)
\[
T_{WB} = \begin{bmatrix} 0 & -1 & 0 & 2 \\ 1 & 0 & 0 & 1 \\ 0 & 0 & 1 & 0 \\ 0 & 0 & 0 & 1 \end{bmatrix}
\]

(b) \(p_W = T_{WB}\,[1, 0, 0, 1]^T = [2, 2, 0, 1]^T\), so \(p_W = (2, 2, 0)\).

Grading: in (b), carry forward an error in \(T_{WB}\) from (a) without a second deduction.
