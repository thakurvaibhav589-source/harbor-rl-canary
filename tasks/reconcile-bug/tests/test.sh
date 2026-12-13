#!/bin/bash

mkdir -p /logs/verifier

apt-get update
apt-get install -y curl

curl -LsSf https://astral.sh/uv/0.9.7/install.sh | sh

source $HOME/.local/bin/env

uvx \
  --with pytest==8.4.1 \
  --with pytest-json-ctrf==0.3.5 \
  pytest --ctrf /logs/verifier/ctrf.json /tests/test_state.py -rA

python3 - <<'EOF'
import json
from decimal import Decimal
from pathlib import Path

ctrf_path = Path("/logs/verifier/ctrf.json")
reward_path = Path("/logs/verifier/reward.txt")

COMPONENTS = [
    (
        "cli",
        Decimal("0.20"),
        [
            "test_state.py::test_cli_missing_argument",
            "test_state.py::test_cli_extra_arguments",
            "test_state.py::test_cli_single_valid_dynamic_csvs",
        ],
    ),
    (
        "status_amount",
        Decimal("0.30"),
        [
            "test_state.py::test_status_filtering_and_json_output",
            "test_state.py::test_amount_precision_and_rounding",
            "test_state.py::test_status_amount_randomized",
            "test_state.py::test_empty_csv_returns_zero_summary",
        ],
    ),
    (
        "dedup_timezone",
        Decimal("0.50"),
        [
            "test_state.py::test_duplicate_tx_id_latest_timestamp_same_timezone",
            "test_state.py::test_duplicate_tx_id_across_different_timezone_offsets",
            "test_state.py::test_duplicate_tx_id_timezone_randomized",
        ],
    ),
]

if not ctrf_path.exists():
    print("CTRF report missing; writing reward 0.000")
    reward_path.write_text("0.000\n", encoding="utf-8")
    raise SystemExit(0)

try:
    data = json.loads(ctrf_path.read_text(encoding="utf-8"))
    tests = {
        t["name"]: t.get("status")
        for t in data.get("results", {}).get("tests", [])
        if "name" in t
    }
except Exception as exc:
    print(f"Failed to parse CTRF report ({exc}); writing reward 0.000")
    reward_path.write_text("0.000\n", encoding="utf-8")
    raise SystemExit(0)

total_score = Decimal("0.00")
for name, weight, required_tests in COMPONENTS:
    passed = all(tests.get(test_name) == "passed" for test_name in required_tests)
    earned = weight if passed else Decimal("0.00")
    total_score += earned
    print(f"Component {name}: {'PASS' if passed else 'FAIL'} -> {earned}/{weight}")

total_score = max(Decimal("0.00"), min(Decimal("1.00"), total_score))
print(f"Total dense reward: {total_score:.3f}")
reward_path.write_text(f"{total_score:.3f}\n", encoding="utf-8")
EOF
