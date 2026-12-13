# Rescored LLM Trials Summary

All six existing LLM trials (`gemini/gemini-3.5-flash-lite` via `terminus-2`) were recovered from their saved `trajectory.json` logs and independently evaluated against both:
- `jobs_summary/rescored_trials/binary_test_suite.py` (original 7-test binary criteria)
- `tasks/reconcile-bug/tests/test_state.py` (hardened 10-test dense verifier: CLI `0.20`, status/amount `0.30`, dedup/timezone `0.50`)

## Group Summary

| Group | Job Directory | Mean Binary Reward | Mean Dense Reward |
| --- | --- | ---: | ---: |
| Baseline | `jobs/2026-12-13__18-00-35` | 1.000 | 1.000 |
| Ablation | `jobs/2026-12-13__18-23-10` | 1.000 | 1.000 |

## Per-Trial Results

| Group | Trial ID | Snapshot Status | Binary Reward | Binary Advantage | Dense Reward | CLI (0.20) | Status/Amount (0.30) | Dedup/TZ (0.50) | Dense Advantage |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | `reconcile-bug__E3jCNHB` | recovered | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| Baseline | `reconcile-bug__HjqF2kb` | recovered | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| Baseline | `reconcile-bug__U53XHkJ` | recovered | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| Ablation | `reconcile-bug__KLarHdQ` | recovered | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| Ablation | `reconcile-bug__eejAWGz` | recovered | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| Ablation | `reconcile-bug__rnavETB` | recovered | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
