| Track | Label source | Mode | n | Errors | nDCG@10 [95% CI] | Difference vs vector [95% CI] | p50/p95 ms |
|---|---|---|---:|---:|---|---|---|
| places | silver | bm25 | 300 | 0 | 0.244 [0.213, 0.277] | -0.265 [-0.310, -0.217] (regression) | 23.7/27.0 |
| places | silver | fts | 300 | 0 | 0.000 [0.000, 0.000] | -0.508 [-0.543, -0.467] (regression) | 7.8/8.4 |
| places | silver | hybrid | 300 | 0 | 0.508 [0.468, 0.544] | 0.000 [0.000, 0.000] (inconclusive) | 27.6/30.6 |
| places | silver | hybrid+rerank | 300 | 0 | 0.308 [0.279, 0.338] | -0.200 [-0.235, -0.160] (regression) | 78.3/100.0 |
| places | silver | hybrid+rerank+MMR | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 76.0/92.7 |
| places | silver | hybrid+rerank+MMR+multi-query | 300 | 0 | 0.309 [0.278, 0.339] | -0.199 [-0.236, -0.158] (regression) | 789.2/1126.7 |
| places | silver | model:bge_base | 300 | 0 | 0.327 [0.297, 0.357] | -0.181 [-0.221, -0.139] (regression) | 95.4/115.9 |
| places | silver | model:bge_small | 300 | 0 | 0.348 [0.318, 0.377] | -0.160 [-0.198, -0.118] (regression) | 83.8/100.5 |
| places | silver | model:e5_small | 300 | 0 | 0.345 [0.315, 0.374] | -0.163 [-0.199, -0.122] (regression) | 83.6/101.7 |
| places | silver | model:minilm | 300 | 0 | 0.329 [0.299, 0.358] | -0.179 [-0.216, -0.140] (regression) | 81.4/100.7 |
| places | silver | sweep:candidate_pool_size:160 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 85.5/99.6 |
| places | silver | sweep:candidate_pool_size:40 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 74.8/88.6 |
| places | silver | sweep:fts_weight:0.5 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 77.9/99.2 |
| places | silver | sweep:fts_weight:2.0 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 79.8/95.9 |
| places | silver | sweep:mmr_lambda:0.5 | 300 | 0 | 0.294 [0.265, 0.323] | -0.214 [-0.250, -0.173] (regression) | 77.3/92.4 |
| places | silver | sweep:mmr_lambda:0.9 | 300 | 0 | 0.306 [0.277, 0.335] | -0.202 [-0.238, -0.163] (regression) | 76.8/90.8 |
| places | silver | sweep:rerank_depth:20 | 300 | 0 | 0.371 [0.340, 0.400] | -0.137 [-0.170, -0.101] (regression) | 61.9/78.1 |
| places | silver | sweep:rerank_depth:80 | 300 | 0 | 0.252 [0.223, 0.283] | -0.256 [-0.297, -0.212] (regression) | 107.6/131.2 |
| places | silver | sweep:rrf_k:30 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 78.5/94.5 |
| places | silver | sweep:rrf_k:90 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 77.5/92.7 |
| places | silver | sweep:vector_weight:0.5 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 78.3/92.8 |
| places | silver | sweep:vector_weight:2.0 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 79.2/93.7 |
| places | silver | text:v1:bge_instruction | 300 | 0 | 0.307 [0.279, 0.336] | -0.201 [-0.237, -0.161] (regression) | 82.0/117.6 |
| places | silver | text:v1:interest_template | 300 | 0 | 0.258 [0.230, 0.287] | -0.250 [-0.288, -0.208] (regression) | 76.8/97.0 |
| places | silver | text:v1:raw | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 77.4/91.8 |
| places | silver | text:v2_no_meta:bge_instruction | 300 | 0 | 0.327 [0.299, 0.357] | -0.181 [-0.217, -0.140] (regression) | 81.5/98.9 |
| places | silver | text:v2_no_meta:interest_template | 300 | 0 | 0.311 [0.282, 0.341] | -0.197 [-0.239, -0.154] (regression) | 81.9/102.5 |
| places | silver | text:v2_no_meta:raw | 300 | 0 | 0.348 [0.318, 0.377] | -0.160 [-0.198, -0.118] (regression) | 81.6/97.5 |
| places | silver | text:v3_tags:bge_instruction | 300 | 0 | 0.347 [0.317, 0.380] | -0.161 [-0.197, -0.120] (regression) | 79.2/97.2 |
| places | silver | text:v3_tags:interest_template | 300 | 0 | 0.337 [0.308, 0.368] | -0.171 [-0.212, -0.127] (regression) | 76.5/96.2 |
| places | silver | text:v3_tags:raw | 300 | 0 | 0.365 [0.335, 0.396] | -0.143 [-0.179, -0.101] (regression) | 82.9/98.7 |
| places | silver | vector | 300 | 0 | 0.508 [0.468, 0.544] | not run / baseline | 26.4/29.4 |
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
