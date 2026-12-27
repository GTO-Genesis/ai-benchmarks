# Independent PioSOLVER Verification Scripts

Zero-dependency Python 3.9+ scripts (MIT licensed) to reproduce any of the 1,500 benchmark spots from [`methodology/`](../../methodology/) in **PioSOLVER 2 or 3 (Pro or Edge)** on Windows (including macOS via Parallels / VMware / Windows VM). Exporting raw `.upi` scripts via `--export-upi` works on Windows, macOS, and Linux without PioSOLVER installed.

Run from the `bet-sizing-ai/` directory:

## 1. Verify a Spot's Candidate Sizes

```bash
python verification/scripts/verify_spot.py \
  --pio "C:\PioSOLVER\PioSOLVER3-pro.exe" \
  --spots flop_001 turn_005 river_017
```

Or export plain-text `.upi` scripts (no PioSOLVER executable required):

```bash
python verification/scripts/verify_spot.py \
  --spots flop_001 turn_005 river_017 \
  --export-upi ./upi_scripts
```

- By default, solves the release's picked size and best exact-CFR size (`--version v2`, or pass `--version v1`).
- Pass `--sizes 33 50 allin` (or `reference`) for specific sizes, or `--all-sizes` for the full menu.
- Pass `--max-ram-mb 12000` to automatically skip trees larger than your available RAM.

## 2. Verify a Single-Size vs. Multi-Size Tree Comparison

```bash
python verification/scripts/verify_multisize.py \
  --pio "C:\PioSOLVER\PioSOLVER3-pro.exe" \
  --spots flop_001 turn_041 river_001
```

- Add `--export-upi ./upi_multisize` to emit the raw `.upi` scripts for both the 5-size and best single-size trees without PioSOLVER.
- Add `--max-ram-mb 12000` to skip trees larger than your available RAM.

## UPI Mapping Notes

- **Mid-street and facing-bet nodes:** Because PioSOLVER always starts postflop trees from OOP's root decision, `u_ip`, `f_ip`, `f_oop`, and `facing_raise` spots are mapped using a forced single-action prefix (with passive branches pruned via `remove_line`) and `set_isomorphism 0 0` for explicit 1,326-combo ranges. Hero's EV from `calc_results` matches directly with zero offset.
- **Uncapped raked spots:** Where `rake_cap` is `null`, the scripts pass a cap larger than the maximum possible pot so PioSOLVER applies uncapped rake rather than treating `0` as unraked.
