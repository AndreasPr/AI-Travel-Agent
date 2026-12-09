| Track | Label source | Mode | n | Errors | nDCG@10 [95% CI] | Difference vs vector [95% CI] | p50/p95 ms |
|---|---|---|---:|---:|---|---|---|
| prose | gold | bm25 | 29 | 0 | 0.403 [0.262, 0.553] | -0.377 [-0.531, -0.203] (regression) | 80.2/81.9 |
| prose | gold | bm25:contextual_header | 29 | 0 | 0.403 [0.262, 0.553] | -0.377 [-0.531, -0.203] (regression) | 77.6/81.5 |
| prose | gold | fts | 29 | 0 | 0.238 [0.144, 0.348] | -0.542 [-0.658, -0.414] (regression) | 27.7/31.4 |
| prose | gold | fts:contextual_header | 29 | 0 | 0.238 [0.144, 0.348] | -0.542 [-0.658, -0.414] (regression) | 24.5/29.6 |
| prose | gold | hybrid | 29 | 0 | 0.584 [0.475, 0.697] | -0.197 [-0.303, -0.081] (regression) | 58.4/104.0 |
| prose | gold | hybrid(bm25) | 29 | 0 | 0.614 [0.493, 0.744] | -0.166 [-0.283, -0.051] (regression) | 110.2/114.7 |
| prose | gold | hybrid(bm25):contextual_header | 29 | 0 | 0.610 [0.486, 0.742] | -0.170 [-0.296, -0.057] (regression) | 112.7/118.4 |
| prose | gold | hybrid+rerank | 29 | 0 | 0.775 [0.663, 0.873] | -0.006 [-0.133, 0.125] (inconclusive) | 177.7/191.9 |
| prose | gold | hybrid+rerank+filters | 29 | 0 | 0.736 [0.631, 0.841] | -0.044 [-0.171, 0.092] (inconclusive) | 282.0/1187.7 |
| prose | gold | hybrid+rerank+filters:contextual_header | 29 | 0 | 0.708 [0.596, 0.821] | -0.073 [-0.217, 0.068] (inconclusive) | 296.0/425.3 |
| prose | gold | hybrid+rerank:contextual_header | 29 | 0 | 0.765 [0.649, 0.868] | -0.015 [-0.144, 0.114] (inconclusive) | 177.8/196.1 |
| prose | gold | hybrid:contextual_header | 29 | 0 | 0.587 [0.478, 0.702] | -0.194 [-0.299, -0.085] (regression) | 58.6/67.3 |
| prose | gold | vector | 29 | 0 | 0.780 [0.676, 0.870] | not run / baseline | 36.7/1033.4 |
| prose | gold | vector+rerank | 29 | 0 | 0.756 [0.641, 0.860] | -0.024 [-0.158, 0.109] (inconclusive) | 177.4/258.7 |
| prose | gold | vector+rerank:contextual_header | 29 | 0 | 0.762 [0.653, 0.860] | -0.018 [-0.152, 0.114] (inconclusive) | 157.4/176.7 |
| prose | gold | vector:contextual_header | 29 | 0 | 0.692 [0.586, 0.790] | -0.088 [-0.156, -0.019] (regression) | 37.5/41.0 |

Exploratory comparisons; intervals are not corrected for multiple comparisons. Silver and gold are never averaged.
Places held-out gold: not run; pending M18 and R2b. No production default is selected from this report.
