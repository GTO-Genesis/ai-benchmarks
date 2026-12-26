# Independent PioSOLVER Verification Scripts

Zero-dependency Python 3.9+ scripts (MIT licensed) to reproduce any of the 1,000 benchmark spots from [`../../methodology/spots.json`](../../methodology/spots.json) in **PioSOLVER 2 or 3 (Pro or Edge)** on Windows (including macOS via Parallels / VMware / Windows VM). Exporting raw `.upi` scripts via `--export-upi` works on Windows, macOS, and Linux without PioSOLVER installed.

Run from the `solver-engine-ai/` directory:

## 1. Verify an Exact Reference Solve

```bash
python verification/scripts/verify_reference.py \
  --pio "C:\PioSOLVER\PioSOLVER3-pro.exe" \
  --spots p2_8max_245
```

Or export a plain-text `.upi` script (no PioSOLVER executable required) to inspect or run directly:

```bash
python verification/scripts/verify_reference.py \
  --spots p2_8max_245 \
  --export-upi ./upi_scripts
```

## 2. Verify a Node-Locked Exploitability Solve (Nash Distance)

```bash
python verification/scripts/verify_nash_distance.py \
  --pio "C:\PioSOLVER\PioSOLVER3-pro.exe" \
  --spots p2_8max_245 \
  --versions v2 \
  --download
```

- `--download` automatically fetches `strategies-<version>.jsonl.gz` from GitHub Releases into `.pio-cache/` (not needed for the 5 featured spots already in `benchmarks/<version>/artifacts/`).
- Pass multiple spots or 0-based IDs (`--spots 0 24 p2_8max_245`) and/or multiple releases (`--versions v1 v1.1 v2`).
- Add `--export-upi ./upi_scripts` to also save the exact plain-text `.upi` scripts (including `set_strategy` + `lock_node`).
- Add `--max-ram-mb 12000` to automatically skip trees larger than your available RAM.
