Fix `/app/reconcile.py` so that it accurately reconciles transaction records from a CSV file and prints a JSON summary to standard output.

## Execution

The script must be runnable as:

```bash
python /app/reconcile.py <input.csv>
```

It must accept **exactly one** command-line argument (the path to the input CSV file). If zero arguments or more than one argument are provided, it must print a usage or error message and exit with a non-zero status code.

## CSV Input Schema

The input file is a UTF-8 CSV with a header row containing the following columns:

- `tx_id`: Transaction identifier string.
- `timestamp`: ISO-8601 timezone-aware timestamp string (for example, `2026-03-01T10:00:00-05:00`, `2026-03-01T14:00:00+00:00`, or `2026-03-01T14:00:00Z`).
- `amount`: Decimal transaction amount.
- `status`: Transaction status (`VALID`, `FAILED`, or `PENDING`).

## Business Rules

1. **Deduplication**: If multiple rows share the same `tx_id`, keep only the single record with the latest `timestamp` before computing counts and totals.
2. **Timezone-Aware Timestamp Comparison**: Timestamp comparisons must evaluate the actual point in time across different timezone offsets rather than comparing naive wall-clock times or raw strings.
3. **Status Filtering**:
   - `VALID`: Counts toward `valid_count` and adds `amount` to `total_valid_amount`.
   - `FAILED`: Counts toward `failed_count` and does not contribute to `total_valid_amount`.
   - `PENDING`: Excluded from `valid_count`, `failed_count`, and `total_valid_amount`.
4. **Numeric Precision & Rounding**: Compute `total_valid_amount` using exact decimal arithmetic (avoiding binary floating-point drift) and round to 2 decimal places.

## Expected JSON Output

Print a single JSON object to stdout with the exact keys:

```json
{
  "total_valid_amount": 0.0,
  "valid_count": 0,
  "failed_count": 0
}
```

- `total_valid_amount`: JSON number rounded to 2 decimal places.
- `valid_count`: Integer count of deduplicated `VALID` transactions.
- `failed_count`: Integer count of deduplicated `FAILED` transactions.
