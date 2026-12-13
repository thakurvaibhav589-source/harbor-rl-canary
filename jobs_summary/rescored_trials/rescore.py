import json
import os
import re
import subprocess
from decimal import Decimal
from pathlib import Path

ROOT = Path("/home/vaibhav/projects/harbor-rl-canary")
OUT_DIR = ROOT / "jobs_summary" / "rescored_trials"
BINARY_TEST = OUT_DIR / "binary_test_suite.py"
DENSE_TEST = ROOT / "tasks" / "reconcile-bug" / "tests" / "test_state.py"

GROUPS = [
    ("baseline", ROOT / "jobs" / "2026-12-13__18-00-35"),
    ("ablation", ROOT / "jobs" / "2026-12-13__18-23-10"),
]

DENSE_COMPONENTS = [
    (
        "cli",
        Decimal("0.20"),
        [
            "test_cli_missing_argument",
            "test_cli_extra_arguments",
            "test_cli_single_valid_dynamic_csvs",
        ],
    ),
    (
        "status_amount",
        Decimal("0.30"),
        [
            "test_status_filtering_and_json_output",
            "test_amount_precision_and_rounding",
            "test_status_amount_randomized",
            "test_empty_csv_returns_zero_summary",
        ],
    ),
    (
        "dedup_timezone",
        Decimal("0.50"),
        [
            "test_duplicate_tx_id_latest_timestamp_same_timezone",
            "test_duplicate_tx_id_across_different_timezone_offsets",
            "test_duplicate_tx_id_timezone_randomized",
        ],
    ),
]


def recover_reconcile_py(trajectory_path: Path) -> str | None:
    data = json.loads(trajectory_path.read_text(encoding="utf-8"))
    recovered = None
    last_write_step = None
    for step in data.get("steps", []):
        if step.get("source") != "agent":
            continue
        sid = step.get("step_id")
        for tc in step.get("tool_calls", []):
            ks = tc.get("arguments", {}).get("keystrokes", "")
            if "> /app/reconcile.py" in ks:
                m = re.search(
                    r"cat << 'EOF' > /app/reconcile\.py\n(.*?)\nEOF",
                    ks,
                    re.S,
                )
                if m:
                    recovered = m.group(1) + "\n"
                    last_write_step = sid
            elif last_write_step is not None and (
                re.search(r"(?:^|\s|&&|;)sed\s+", ks) or ">> /app/reconcile.py" in ks
            ):
                if "/app/reconcile.py" in ks:
                    return None
    return recovered


def run_pytest(test_file: Path, reconcile_script: Path, ctrf_out: Path) -> tuple[int, str]:
    env = os.environ.copy()
    env["RECONCILE_SCRIPT"] = str(reconcile_script)
    cmd = [
        "uvx",
        "--python",
        str(ROOT / ".venv" / "bin" / "python"),
        "--with",
        "pytest==8.4.1",
        "--with",
        "pytest-json-ctrf==0.3.5",
        "pytest",
        "--ctrf",
        str(ctrf_out),
        str(test_file),
        "-rA",
    ]
    proc = subprocess.run(cmd, cwd=test_file.parent, env=env, capture_output=True, text=True)
    return proc.returncode, proc.stdout + "\n" + proc.stderr


def score_dense(ctrf_path: Path) -> tuple[Decimal, dict[str, str]]:
    data = json.loads(ctrf_path.read_text(encoding="utf-8"))
    tests = {
        t["name"].split("::")[-1]: t.get("status")
        for t in data.get("results", {}).get("tests", [])
        if "name" in t
    }
    total = Decimal("0.00")
    breakdown = {}
    for name, weight, req in DENSE_COMPONENTS:
        passed = all(tests.get(t) == "passed" for t in req)
        earned = weight if passed else Decimal("0.00")
        total += earned
        breakdown[name] = f"{earned:.2f}/{weight:.2f}"
    return total, breakdown


def main():
    results = []
    for group_name, job_dir in GROUPS:
        for trial_dir in sorted(p for p in job_dir.iterdir() if p.is_dir()):
            traj_path = trial_dir / "agent" / "trajectory.json"
            if not traj_path.exists():
                continue
            trial_id = trial_dir.name
            out_trial_dir = OUT_DIR / group_name / trial_id
            out_trial_dir.mkdir(parents=True, exist_ok=True)

            code = recover_reconcile_py(traj_path)
            if code is None:
                results.append(
                    {
                        "group": group_name,
                        "trial_id": trial_id,
                        "status": "unavailable",
                        "binary_reward": None,
                        "dense_reward": None,
                    }
                )
                continue

            snap_path = out_trial_dir / "reconcile.py"
            snap_path.write_text(code, encoding="utf-8")

            bin_ctrf = out_trial_dir / "binary_ctrf.json"
            bin_rc, bin_out = run_pytest(BINARY_TEST, snap_path, bin_ctrf)
            (out_trial_dir / "binary_stdout.txt").write_text(bin_out, encoding="utf-8")
            binary_reward = Decimal("1.000") if bin_rc == 0 else Decimal("0.000")

            dense_ctrf = out_trial_dir / "dense_ctrf.json"
            _, dense_out = run_pytest(DENSE_TEST, snap_path, dense_ctrf)
            (out_trial_dir / "dense_stdout.txt").write_text(dense_out, encoding="utf-8")
            dense_reward, breakdown = score_dense(dense_ctrf)

            results.append(
                {
                    "group": group_name,
                    "trial_id": trial_id,
                    "status": "recovered",
                    "snapshot": str(snap_path.relative_to(ROOT)),
                    "binary_reward": float(binary_reward),
                    "dense_reward": float(dense_reward),
                    "dense_breakdown": breakdown,
                }
            )

    group_stats = {}
    for group_name, _ in GROUPS:
        g_trials = [r for r in results if r["group"] == group_name and r["status"] == "recovered"]
        mean_bin = sum(r["binary_reward"] for r in g_trials) / len(g_trials)
        mean_dense = sum(r["dense_reward"] for r in g_trials) / len(g_trials)
        group_stats[group_name] = {
            "mean_binary_reward": round(mean_bin, 6),
            "mean_dense_reward": round(mean_dense, 6),
        }
        for r in g_trials:
            r["binary_advantage"] = round(r["binary_reward"] - mean_bin, 6)
            r["dense_advantage"] = round(r["dense_reward"] - mean_dense, 6)

    summary = {"groups": group_stats, "trials": results}
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
