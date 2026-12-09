# Local downstream experiment

Ten fixed prompts per mode, one seed (42), local Ollama. Hotels are synthetic. Missing travel/selection data is excluded from those means and its denominator is shown. This small experiment does not establish causality.

| Mode | Status | n | Plan error rate | Neighborhoods | Interest coverage | Daily travel min (n) | Selection fallback rate (n) |
|---|---|---:|---:|---:|---:|---|---|
| fts_only | complete | 10 | 0.600 | 3.500 | 0.700 | 33.07142857142857 (7) | 0 (7) |
| hybrid | complete | 10 | 0.000 | 5.000 | 1.000 | 53.41166666666667 (10) | 0 (10) |
| hybrid+rerank | complete | 10 | 0.000 | 4.600 | 1.000 | 55.64 (10) | 0 (10) |
| hybrid+rerank+MMR | complete | 10 | 0.000 | 4.600 | 1.000 | 55.64 (10) | 0.3 (10) |
