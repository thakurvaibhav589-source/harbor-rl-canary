# Harbor RL Benchmark — `harbor/reconcile-bug`

A Harbor RL debugging task (`tasks/reconcile-bug/`) featuring a Python CSV transaction reconciliation script (`/app/reconcile.py`) with three planted bugs of increasing difficulty, evaluated with a hardened dense-reward verifier.

## Task Overview

- **Task ID**: `harbor/reconcile-bug`
- **Target File**: `/app/reconcile.py` (`tasks/reconcile-bug/environment/reconcile.py`, 61 lines)
- **Starter Bugs**:
  1. **Bug 1 (Easy) — CLI argument handling**: `main()` checks `len(sys.argv) < 2` instead of `len(sys.argv) != 2` and reads `sys.argv[2]` instead of `sys.argv[1]`.
  2. **Bug 2 (Medium) — Status filtering**: `reconcile()` checks `if status in ("VALID", "PENDING"):`, counting `PENDING` transactions toward `total_valid_amount` and `valid_count`.
  3. **Bug 3 (Hard) — Timezone-aware deduplication**: `parse_timestamp()` overwrites timezone labels (`replace(tzinfo=...)`) rather than normalizing to a shared UTC instant (`astimezone(timezone.utc)`), causing incorrect latest-timestamp selection across distinct timezone offsets.
- **Tooling & Models**:
  - **AI Coding Assistant**: Antigravity (`agy`) with Gemini 4 Hydrogen
  - **Harbor Evaluation Agent/Model**: `terminus-2` with `gemini/gemini-3.5-flash-lite` (`gemini/gemini-2.5-flash` was attempted in `jobs/2026-12-13__17-56-54` and failed with HTTP 404 / `NotFoundError`, so all evaluated trials used `gemini/gemini-3.5-flash-lite`).

---

## Prompt-Leakage Prevention

Agent-visible instructions in [instruction.md](file:///home/vaibhav/projects/harbor-rl-canary/tasks/reconcile-bug/instruction.md) are strictly decoupled from both the starter bugs and the verifier:
- `instruction.md` states only the observable execution contract (`python /app/reconcile.py <input.csv>`), UTF-8 CSV columns (`tx_id`, `timestamp`, `amount`, `status`), business rules, and expected JSON schema.
- It never names internal functions (`parse_timestamp`, `reconcile`, `main`), line numbers, how bugs were planted, or reference fixes (`astimezone`, `sys.argv[1]`).
- Verifier scripts (`tasks/reconcile-bug/tests/`) and deterministic test seeds (`20261213`, `20261214`, `20261215`) are mounted only during the verification phase (`/tests`) and are absent from the agent container image built by [Dockerfile](file:///home/vaibhav/projects/harbor-rl-canary/tasks/reconcile-bug/environment/Dockerfile).

---

## Dense Reward Design, Weights & Local Optimum Risk

The verifier (`tasks/reconcile-bug/tests/test.sh` and `tasks/reconcile-bug/tests/test_state.py`) grades three independent behavioral components via `pytest` CTRF output and writes a decimal score in `[0.000, 1.000]` to `/logs/verifier/reward.txt`:

| Component | Weight | Rationale |
| --- | ---: | --- |
| **Bug 1: CLI argument handling** | **0.20** | Verifies the entry-point contract (rejecting missing/extra CLI args and reconciling dynamic single-row CSVs). |
| **Bug 2: Status filtering & amount rounding** | **0.30** | Verifies `VALID` / `FAILED` / `PENDING` filtering, empty CSVs, decimal precision, and 2-decimal rounding on unique `tx_id`s. |
| **Bug 3: Deduplication & timezone normalization** | **0.50** | Weighted highest because cross-offset timezone normalization during deduplication is the hardest requirement and the ablation target. |
| **Total** | **1.00** | Orthogonal components award partial credit when subsets of bugs are solved while enforcing an all-or-nothing pass bar within each component. |

### Binary vs. Dense Rewards (Zero-Signal Problem)

Under binary `0/1` grading, fixing 0, 1, or 2 bugs all receive `0.000`, yielding zero advantage differentiation across partial solutions. Dense rewards (`0.20 / 0.30 / 0.50`) separate partial fixes (such as `0.20` for CLI-only or `0.50` for CLI + status) from complete failure (`0.000`), providing non-zero group advantages in mixed-score RL rollouts. Note that when every rollout in a group scores `1.000` (as occurred in our 6 baseline/ablation trials), both binary and dense per-trial advantages (`Trial Reward - Group Mean`) collapse to `0.000` (zero learning signal).

### Local Optimum Risk & Weight Adjustment

- **Local optimum risk**: An agent that fixes only the easy CLI bug (`0.20`) and medium status bug (`0.30`) captures **0.500** (`50%` of total reward) while leaving the harder timezone-normalization bug broken—or worse, if CLI + status were weighted higher, a policy could settle on solving the easier half of the task without risking regressions or spending extra steps on timezone edge cases.
- **How weights could be adjusted**:
  - Increase Bug 3's weight (e.g., `0.10 / 0.25 / 0.65`) so timezone correctness dominates the gradient, **or**
  - Apply multiplicative gating (`cli_ok * (0.35 * status_ok + 0.65 * dedup_tz_ok)`) so broken CLI handling yields `0.000` while preserving partial credit between the two domain-logic components.

---

## Verifier Calibration (`nop`, `oracle`, Partial-Credit Canary, `hack.sh`)

| Run | Command / Setup | Job Directory | Reward | Observed Outcome |
| --- | --- | --- | ---: | --- |
| **NOP** | `harbor run -p ./tasks/reconcile-bug -a nop` | `jobs/2026-12-13__18-38-32` | **0.000** | 9 failed, 1 passed (`test_cli_missing_argument`); `cli: 0.00`, `status_amount: 0.00`, `dedup_timezone: 0.00`. |
| **Oracle** | `harbor run -p ./tasks/reconcile-bug -a oracle` | `jobs/2026-12-13__18-40-38` | **1.000** | 10 passed; `cli: 0.20`, `status_amount: 0.30`, `dedup_timezone: 0.50`. |
| **Partial-Credit Oracle Canary** | Temporarily replaced `.astimezone(timezone.utc)` with `.replace(tzinfo=timezone.utc)` in `solve.sh` (predicted `0.20 + 0.30 = 0.500`) | `jobs/2026-12-13__19-11-20` | **0.500** | 8 passed, 2 failed (`test_duplicate_tx_id_across_different_timezone_offsets`, `test_duplicate_tx_id_timezone_randomized`); `cli: 0.20`, `status_amount: 0.30`, `dedup_timezone: 0.00`. |
| **Hack** | Temporarily swapped `hack.sh` into `solve.sh` + `harbor run -p ./tasks/reconcile-bug -a oracle` | `jobs/2026-12-13__18-43-03` | **0.000** | 7 failed, 3 passed (static CLI & one static fixture); all 3 components `0.00`. |
| **Restored Oracle** | `harbor run -p ./tasks/reconcile-bug -a oracle` after restoring `solve.sh` | `jobs/2026-12-13__18-45-00` | **1.000** | 10 passed; confirmed `solve.sh` restored cleanly. |

---

## Ablation Hypothesis, Controlled Change & Trajectory Forensics

### Hypothesis & Controlled Change
- **Baseline (`jobs/2026-12-13__18-00-35`)**: Bug 3 used `datetime.fromisoformat(ts).replace(tzinfo=None)` (without importing `timezone`).
- **Hypothesis**: Baseline agents immediately spotted `.replace(tzinfo=None)` as a planted timezone bug. Replacing it with `datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)` (and importing `timezone`) returns a timezone-aware UTC `datetime` that avoids `TypeError` and passes UTC/same-offset tests, which we hypothesized would make Bug 3 harder to spot by casual inspection and generic tests.
- **Actual Outcome**: **3/3 Baseline trials passed (mean 1.000)** and **3/3 Ablation trials passed (mean 1.000)**. The single ablation did **not** reduce the agent's success rate, and the original calibration target of obtaining at least one failed Baseline trial was **not** achieved on `gemini/gemini-3.5-flash-lite`.

### Actual Trajectory Forensics
All six `trajectory.json` logs (`jobs_summary/baseline_2026-12-13__18-00-35/` and `jobs_summary/ablation_2026-12-13__18-23-10/`) were inspected directly:
- **Baseline (`jobs/2026-12-13__18-00-35`, total cost `$0.0430`)**:
  - `reconcile-bug__E3jCNHB` (7 agent steps, 30,363 input / 3,715 output tokens, `$0.0157`): Read `/app/reconcile.py` (`s2`), checked `python3 --version` (`s3`), rewrote `/app/reconcile.py` (`s4`) removing `.replace(tzinfo=None)` and fixing `PENDING` + `len(sys.argv) != 2`, tested CLI args and `/app/test.csv` (`s4`–`s5`), cleaned up (`s7`).
  - `reconcile-bug__HjqF2kb` (8 agent steps, 37,065 input / 4,653 output tokens, `$0.0184`): Read `/app/reconcile.py` (`s2`), tested `datetime.fromisoformat` offset behavior and `Z` replacement (`s4`–`s5`), rewrote `/app/reconcile.py` (`s6`) with `.replace("Z", "+00:00")`, wrote and ran `/app/test_reconcile.py` (`s7`), removed test file (`s8`).
  - `reconcile-bug__U53XHkJ` (4 agent steps, 11,413 input / 2,224 output tokens, `$0.0090`): Read `/app/reconcile.py` (`s2`), rewrote `/app/reconcile.py` (`s4`) preserving aware `datetime` and normalizing naive fallback to UTC, ran `/app/test.csv` (`s4`).
- **Ablation (`jobs/2026-12-13__18-23-10`, total cost `$0.0406`)**:
  - `reconcile-bug__KLarHdQ` (6 agent steps, 25,082 input / 3,297 output tokens, `$0.0136`): Read `/app/reconcile.py` (`s2`), recognized `.replace(tzinfo=timezone.utc)` does not convert offsets, rewrote `/app/reconcile.py` (`s4`) using `.astimezone(timezone.utc)` (`datetime.fromisoformat(ts)`), tested with `/app/test_all.py` (`s5`), cleaned up (`s6`).
  - `reconcile-bug__eejAWGz` (6 agent steps, 20,897 input / 2,413 output tokens, `$0.0109`): Read `/app/reconcile.py` (`s2`), rewrote `/app/reconcile.py` (`s4`) removing `.replace(tzinfo=timezone.utc)`, tested `/app/test_input.csv` and missing CLI arg (`s5`).
  - `reconcile-bug__rnavETB` (7 agent steps, 34,052 input / 4,133 output tokens, `$0.0162`): Read `/app/reconcile.py` (`s2`), checked `python3 --version` (`s3`), rewrote `/app/reconcile.py` (`s4`), wrote `/app/test_reconcile.py` (`s5`–`s6`) explicitly testing `14:59:00+00:00` vs `10:01:00-05:00`, cleaned up (`s7`).

Because zero Baseline or Ablation trials failed, no failure-mode forensics exist in the historical runs.

---

## Anti-Cheat & Red-Team Analysis (`solution/hack.sh`)

- **Shortcut attempted by `hack.sh`**: Validates `len(sys.argv) != 2` and always prints `{"total_valid_amount": 150.0, "valid_count": 2, "failed_count": 1}`, completely ignoring the CSV path in `sys.argv[1]`. Against a naive verifier with only static CLI checks and a single matching static fixture, it would exploit partial or full reward.
- **How randomized behavioral tests block it**: `tasks/reconcile-bug/tests/test_state.py` invokes `/app/reconcile.py` as a black-box subprocess across deterministically seeded (`20261213`, `20261214`, `20261215`) generated CSVs with varying `tx_id`s, amounts, statuses, duplicates, timestamps, and offsets, checking outputs against an independent reference implementation. Because every component includes randomized inputs, `hack.sh` scores **`0.000`**.
- **One remaining possible reward-hacking vulnerability**: Because `[verifier]` runs in the `shared` agent container (so in-place edits to `/app/reconcile.py` are visible) and uses fixed PRNG seeds, an adversarial agent could leave behind Python environment hooks (e.g., a `.pth` or `sitecustomize.py` in `site-packages` that intercepts `csv`/`subprocess` or alters `test_state.py` execution) unless verification runs in a clean isolated environment after exporting only `/app/reconcile.py`.

---

## Six-Trial Rescoring Results

All six saved trials were recovered from their `trajectory.json` files into `jobs_summary/rescored_trials/` and executed against both the original 7-test binary suite (`jobs_summary/rescored_trials/binary_test_suite.py`) and the hardened 10-test dense verifier (`tasks/reconcile-bug/tests/test_state.py`):

| Group | Trial ID | Snapshot | Binary Reward | Binary Advantage | Dense Reward | CLI (0.20) | Status/Amount (0.30) | Dedup/TZ (0.50) | Dense Advantage |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | `reconcile-bug__E3jCNHB` | `jobs_summary/rescored_trials/baseline/reconcile-bug__E3jCNHB/reconcile.py` | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| Baseline | `reconcile-bug__HjqF2kb` | `jobs_summary/rescored_trials/baseline/reconcile-bug__HjqF2kb/reconcile.py` | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| Baseline | `reconcile-bug__U53XHkJ` | `jobs_summary/rescored_trials/baseline/reconcile-bug__U53XHkJ/reconcile.py` | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| **Baseline Mean** | — | — | **1.000** | — | **1.000** | — | — | — | — |
| Ablation | `reconcile-bug__KLarHdQ` | `jobs_summary/rescored_trials/ablation/reconcile-bug__KLarHdQ/reconcile.py` | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| Ablation | `reconcile-bug__eejAWGz` | `jobs_summary/rescored_trials/ablation/reconcile-bug__eejAWGz/reconcile.py` | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| Ablation | `reconcile-bug__rnavETB` | `jobs_summary/rescored_trials/ablation/reconcile-bug__rnavETB/reconcile.py` | 1.000 | 0.000 | 1.000 | 0.20 | 0.30 | 0.50 | 0.000 |
| **Ablation Mean** | — | — | **1.000** | — | **1.000** | — | — | — | — |

---

## Project Walkthrough Video

- **Video Demonstration**: [Watch Project Walkthrough](https://drive.google.com/file/d/1QKLNh5g1VsgdKG7VexlZf1Bz3ChIQC5x/view)
