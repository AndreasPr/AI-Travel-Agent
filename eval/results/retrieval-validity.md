| Track | Label source | Mode | n | Errors | nDCG@10 [95% CI] | Difference vs vector [95% CI] | p50/p95 ms | empty_fts_rate | Hybrid differs rate | Neighborhoods@10 | Categories@10 | Mean pairwise similarity |
|---|---|---|---:|---:|---|---|---|---|---|---|---|---|
| places | silver | bm25 | 300 | 0 | 0.274 [0.237, 0.310] | -0.246 [-0.292, -0.198] (regression) | 22.9/26.6 | not measured / n/a | not measured / n/a | 4.290 | 3.700 | 0.669 |
| places | silver | fts | 300 | 0 | 0.000 [0.000, 0.000] | -0.521 [-0.557, -0.483] (regression) | 7.9/8.6 | 1.000 | not measured / n/a | 0.000 | 0.000 | not measured / n/a |
| places | silver | fts(or_terms) | 300 | 0 | 0.452 [0.420, 0.486] | -0.069 [-0.116, -0.017] (regression) | 14.4/20.9 | 0.000 | not measured / n/a | 2.417 | 3.483 | 0.693 |
| places | silver | hybrid | 300 | 0 | 0.521 [0.480, 0.561] | 0.000 [0.000, 0.000] (inconclusive) | 28.1/38.4 | 1.000 | 0.000 | 2.367 | 3.027 | 0.731 |
| places | silver | hybrid(or_terms) | 300 | 0 | 0.571 [0.533, 0.609] | 0.050 [0.020, 0.082] (improvement) | 33.0/41.4 | 0.000 | 1.000 | 1.917 | 3.457 | 0.720 |
| places | silver | hybrid+rerank | 300 | 0 | 0.277 [0.246, 0.308] | -0.244 [-0.280, -0.205] (regression) | 79.0/109.2 | 1.000 | 0.000 | 4.027 | 3.450 | 0.702 |
| places | silver | hybrid+rerank(header_text) | 300 | 0 | 0.652 [0.612, 0.694] | 0.132 [0.095, 0.168] (improvement) | 77.0/96.1 | 1.000 | 0.000 | 1.903 | 2.920 | 0.716 |
| places | silver | hybrid+rerank+MMR | 300 | 0 | 0.270 [0.240, 0.302] | -0.250 [-0.287, -0.213] (regression) | 75.4/88.9 | 1.000 | 0.000 | 4.127 | 3.597 | 0.701 |
| places | silver | model:bge_base | 300 | 0 | 0.301 [0.269, 0.332] | -0.220 [-0.257, -0.183] (regression) | 92.7/114.3 | 1.000 | 0.000 | 3.830 | 3.637 | 0.632 |
| places | silver | model:bge_small | 300 | 0 | 0.298 [0.267, 0.329] | -0.223 [-0.259, -0.185] (regression) | 82.0/99.2 | 1.000 | 0.000 | 3.573 | 3.707 | 0.682 |
| places | silver | model:e5_small | 300 | 0 | 0.296 [0.266, 0.327] | -0.225 [-0.260, -0.187] (regression) | 84.5/104.4 | 1.000 | 0.000 | 3.247 | 3.863 | 0.845 |
| places | silver | model:minilm | 300 | 0 | 0.291 [0.261, 0.323] | -0.229 [-0.266, -0.191] (regression) | 79.9/98.5 | 1.000 | 0.000 | 3.730 | 3.447 | 0.528 |
| places | silver | no-rerank:hybrid:model:bge_base | 300 | 0 | 0.549 [0.515, 0.586] | 0.028 [-0.012, 0.070] (inconclusive) | 55.0/62.5 | 0.000 | 1.000 | 1.743 | 3.363 | 0.666 |
| places | silver | no-rerank:hybrid:model:bge_small | 300 | 0 | 0.517 [0.480, 0.554] | -0.004 [-0.037, 0.031] (inconclusive) | 41.5/48.9 | 0.000 | 1.000 | 1.450 | 3.650 | 0.720 |
| places | silver | no-rerank:hybrid:model:e5_small | 300 | 0 | 0.599 [0.563, 0.634] | 0.078 [0.036, 0.123] (improvement) | 41.0/46.7 | 0.000 | 1.000 | 1.463 | 3.707 | 0.861 |
| places | silver | no-rerank:hybrid:model:minilm | 300 | 0 | 0.508 [0.472, 0.545] | -0.012 [-0.049, 0.027] (inconclusive) | 37.4/42.3 | 0.000 | 1.000 | 2.057 | 3.127 | 0.581 |
| places | silver | no-rerank:hybrid:text:v1:bge_instruction | 300 | 0 | 0.561 [0.524, 0.597] | 0.041 [0.006, 0.074] (improvement) | 32.2/36.3 | 0.000 | 1.000 | 1.860 | 3.513 | 0.717 |
| places | silver | no-rerank:hybrid:text:v1:interest_template | 300 | 0 | 0.574 [0.535, 0.615] | 0.054 [0.020, 0.087] (improvement) | 32.4/35.8 | 0.000 | 1.000 | 1.867 | 3.560 | 0.720 |
| places | silver | no-rerank:hybrid:text:v1:raw | 300 | 0 | 0.571 [0.533, 0.609] | 0.050 [0.020, 0.082] (improvement) | 32.3/35.8 | 0.000 | 1.000 | 1.917 | 3.457 | 0.720 |
| places | silver | no-rerank:hybrid:text:v2_no_meta:bge_instruction | 300 | 0 | 0.510 [0.472, 0.548] | -0.011 [-0.047, 0.025] (inconclusive) | 41.9/49.5 | 0.000 | 1.000 | 1.440 | 3.740 | 0.718 |
| places | silver | no-rerank:hybrid:text:v2_no_meta:interest_template | 300 | 0 | 0.537 [0.501, 0.576] | 0.017 [-0.021, 0.057] (inconclusive) | 41.7/46.1 | 0.000 | 1.000 | 1.427 | 3.777 | 0.719 |
| places | silver | no-rerank:hybrid:text:v2_no_meta:raw | 300 | 0 | 0.517 [0.480, 0.554] | -0.004 [-0.037, 0.031] (inconclusive) | 42.4/48.1 | 0.000 | 1.000 | 1.450 | 3.650 | 0.720 |
| places | silver | no-rerank:hybrid:text:v3_tags:bge_instruction | 300 | 0 | 0.566 [0.529, 0.604] | 0.046 [0.010, 0.085] (improvement) | 41.3/47.3 | 0.000 | 1.000 | 1.450 | 3.760 | 0.724 |
| places | silver | no-rerank:hybrid:text:v3_tags:interest_template | 300 | 0 | 0.596 [0.560, 0.631] | 0.075 [0.037, 0.114] (improvement) | 42.0/50.0 | 0.000 | 1.000 | 1.397 | 3.727 | 0.729 |
| places | silver | no-rerank:hybrid:text:v3_tags:raw | 300 | 0 | 0.568 [0.532, 0.607] | 0.047 [0.013, 0.085] (improvement) | 41.2/46.9 | 0.000 | 1.000 | 1.437 | 3.647 | 0.729 |
| places | silver | no-rerank:vector:model:bge_base | 300 | 0 | 0.453 [0.416, 0.492] | -0.067 [-0.100, -0.036] (regression) | 42.9/46.9 | not measured / n/a | not measured / n/a | 2.547 | 3.143 | 0.680 |
| places | silver | no-rerank:vector:model:bge_small | 300 | 0 | 0.383 [0.345, 0.423] | -0.138 [-0.160, -0.114] (regression) | 32.1/43.9 | not measured / n/a | not measured / n/a | 1.870 | 3.090 | 0.742 |
| places | silver | no-rerank:vector:model:e5_small | 300 | 0 | 0.565 [0.529, 0.600] | 0.044 [0.013, 0.078] (improvement) | 30.4/33.5 | not measured / n/a | not measured / n/a | 1.740 | 3.223 | 0.870 |
| places | silver | no-rerank:vector:model:minilm | 300 | 0 | 0.334 [0.299, 0.373] | -0.187 [-0.218, -0.156] (regression) | 27.9/33.9 | not measured / n/a | not measured / n/a | 2.853 | 2.310 | 0.621 |
| places | silver | no-rerank:vector:text:v1:bge_instruction | 300 | 0 | 0.538 [0.499, 0.578] | 0.017 [0.004, 0.030] (improvement) | 26.4/29.9 | not measured / n/a | not measured / n/a | 2.283 | 3.207 | 0.727 |
| places | silver | no-rerank:vector:text:v1:interest_template | 300 | 0 | 0.538 [0.498, 0.579] | 0.018 [-0.000, 0.037] (inconclusive) | 26.2/28.7 | not measured / n/a | not measured / n/a | 2.407 | 3.120 | 0.735 |
| places | silver | no-rerank:vector:text:v1:raw | 300 | 0 | 0.521 [0.480, 0.561] | 0.000 [0.000, 0.000] (inconclusive) | 26.3/28.7 | not measured / n/a | not measured / n/a | 2.367 | 3.027 | 0.731 |
| places | silver | no-rerank:vector:text:v2_no_meta:bge_instruction | 300 | 0 | 0.409 [0.372, 0.446] | -0.111 [-0.135, -0.087] (regression) | 31.6/40.2 | not measured / n/a | not measured / n/a | 1.707 | 3.430 | 0.738 |
| places | silver | no-rerank:vector:text:v2_no_meta:interest_template | 300 | 0 | 0.411 [0.374, 0.451] | -0.109 [-0.137, -0.080] (regression) | 30.7/33.9 | not measured / n/a | not measured / n/a | 1.803 | 3.147 | 0.744 |
| places | silver | no-rerank:vector:text:v2_no_meta:raw | 300 | 0 | 0.383 [0.345, 0.423] | -0.138 [-0.160, -0.114] (regression) | 31.4/35.5 | not measured / n/a | not measured / n/a | 1.870 | 3.090 | 0.742 |
| places | silver | no-rerank:vector:text:v3_tags:bge_instruction | 300 | 0 | 0.506 [0.466, 0.543] | -0.015 [-0.041, 0.013] (inconclusive) | 30.4/34.5 | not measured / n/a | not measured / n/a | 1.650 | 3.413 | 0.746 |
| places | silver | no-rerank:vector:text:v3_tags:interest_template | 300 | 0 | 0.480 [0.441, 0.518] | -0.041 [-0.067, -0.012] (regression) | 31.4/34.8 | not measured / n/a | not measured / n/a | 1.843 | 3.343 | 0.751 |
| places | silver | no-rerank:vector:text:v3_tags:raw | 300 | 0 | 0.457 [0.420, 0.494] | -0.064 [-0.088, -0.037] (regression) | 30.5/33.9 | not measured / n/a | not measured / n/a | 1.777 | 3.273 | 0.750 |
| places | silver | text:v1:bge_instruction | 300 | 0 | 0.275 [0.244, 0.306] | -0.246 [-0.279, -0.209] (regression) | 78.4/104.8 | 1.000 | 0.000 | 3.930 | 3.653 | 0.702 |
| places | silver | text:v1:interest_template | 300 | 0 | 0.241 [0.210, 0.274] | -0.280 [-0.315, -0.240] (regression) | 75.5/91.4 | 1.000 | 0.000 | 3.850 | 3.843 | 0.704 |
| places | silver | text:v1:raw | 300 | 0 | 0.270 [0.240, 0.302] | -0.250 [-0.287, -0.213] (regression) | 76.7/92.2 | 1.000 | 0.000 | 4.127 | 3.597 | 0.701 |
| places | silver | text:v2_no_meta:bge_instruction | 300 | 0 | 0.286 [0.256, 0.317] | -0.235 [-0.270, -0.198] (regression) | 81.9/100.0 | 1.000 | 0.000 | 3.443 | 3.780 | 0.688 |
| places | silver | text:v2_no_meta:interest_template | 300 | 0 | 0.293 [0.260, 0.326] | -0.228 [-0.264, -0.189] (regression) | 78.9/99.1 | 1.000 | 0.000 | 3.453 | 3.847 | 0.683 |
| places | silver | text:v2_no_meta:raw | 300 | 0 | 0.298 [0.267, 0.329] | -0.223 [-0.259, -0.185] (regression) | 84.6/103.0 | 1.000 | 0.000 | 3.573 | 3.707 | 0.682 |
| places | silver | text:v3_tags:bge_instruction | 300 | 0 | 0.300 [0.269, 0.332] | -0.220 [-0.257, -0.184] (regression) | 82.3/102.9 | 1.000 | 0.000 | 3.363 | 3.783 | 0.697 |
| places | silver | text:v3_tags:interest_template | 300 | 0 | 0.313 [0.281, 0.345] | -0.208 [-0.247, -0.168] (regression) | 82.1/102.2 | 1.000 | 0.000 | 3.437 | 3.843 | 0.692 |
| places | silver | text:v3_tags:raw | 300 | 0 | 0.316 [0.285, 0.347] | -0.205 [-0.241, -0.167] (regression) | 80.0/104.6 | 1.000 | 0.000 | 3.497 | 3.803 | 0.692 |
| places | silver | vector | 300 | 0 | 0.521 [0.480, 0.561] | not run / baseline | 26.1/31.2 | not measured / n/a | not measured / n/a | 2.367 | 3.027 | 0.731 |
| prose | gold | bm25 | 29 | 0 | 0.403 [0.262, 0.553] | -0.377 [-0.531, -0.203] (regression) | 80.2/81.9 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.635 |
| prose | gold | bm25:contextual_header | 29 | 0 | 0.403 [0.262, 0.553] | -0.377 [-0.531, -0.203] (regression) | 77.6/81.5 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.635 |
| prose | gold | fts | 29 | 0 | 0.238 [0.144, 0.348] | -0.542 [-0.658, -0.414] (regression) | 27.7/31.4 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.647 |
| prose | gold | fts:contextual_header | 29 | 0 | 0.238 [0.144, 0.348] | -0.542 [-0.658, -0.414] (regression) | 24.5/29.6 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.647 |
| prose | gold | hybrid | 29 | 0 | 0.584 [0.475, 0.697] | -0.197 [-0.303, -0.081] (regression) | 58.4/104.0 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.686 |
| prose | gold | hybrid(bm25) | 29 | 0 | 0.614 [0.493, 0.744] | -0.166 [-0.283, -0.051] (regression) | 110.2/114.7 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.682 |
| prose | gold | hybrid(bm25):contextual_header | 29 | 0 | 0.610 [0.486, 0.742] | -0.170 [-0.296, -0.057] (regression) | 112.7/118.4 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.680 |
| prose | gold | hybrid+rerank | 29 | 0 | 0.775 [0.663, 0.873] | -0.006 [-0.133, 0.125] (inconclusive) | 177.7/191.9 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.705 |
| prose | gold | hybrid+rerank+filters | 29 | 0 | 0.736 [0.631, 0.841] | -0.044 [-0.171, 0.092] (inconclusive) | 282.0/1187.7 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.701 |
| prose | gold | hybrid+rerank+filters:contextual_header | 29 | 0 | 0.708 [0.596, 0.821] | -0.073 [-0.217, 0.068] (inconclusive) | 296.0/425.3 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.702 |
| prose | gold | hybrid+rerank:contextual_header | 29 | 0 | 0.765 [0.649, 0.868] | -0.015 [-0.144, 0.114] (inconclusive) | 177.8/196.1 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.702 |
| prose | gold | hybrid:contextual_header | 29 | 0 | 0.587 [0.478, 0.702] | -0.194 [-0.299, -0.085] (regression) | 58.6/67.3 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.683 |
| prose | gold | vector | 29 | 0 | 0.780 [0.676, 0.870] | not run / baseline | 36.7/1033.4 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.712 |
| prose | gold | vector+rerank | 29 | 0 | 0.756 [0.641, 0.860] | -0.024 [-0.158, 0.109] (inconclusive) | 177.4/258.7 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.705 |
| prose | gold | vector+rerank:contextual_header | 29 | 0 | 0.762 [0.653, 0.860] | -0.018 [-0.152, 0.114] (inconclusive) | 157.4/176.7 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.703 |
| prose | gold | vector:contextual_header | 29 | 0 | 0.692 [0.586, 0.790] | -0.088 [-0.156, -0.019] (regression) | 37.5/41.0 | not measured / n/a | not measured / n/a | 0.000 | 0.000 | 0.710 |

Header-text rerank is exploratory and silver-biased. Prose header and parent-window results are provisional until prose-label-queue.csv is labeled.
Exploratory comparisons; intervals are not corrected for multiple comparisons. Silver and gold are never averaged.
Places held-out gold: not run; pending M18 and R2b. No production default is selected from this report.
