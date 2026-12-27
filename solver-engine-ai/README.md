# Solver Engine AI

Solver Engine AI is the neural network behind real-time custom flop solves in [GTO Genesis](https://gtogenesis.com) (introduced in [Meet GTO Genesis AI](https://gtogenesis.com/blog/gto-genesis-ai)). It estimates hand EVs at the flop-to-turn transition so flop strategies can be solved in real time, while turn and river play in GTO Genesis is solved with exact CFR.

Every release is evaluated on the same frozen, 100%-published 1,000-spot benchmark suite ([methodology](methodology/README.md), [spots.json](methodology/spots.json)) using **Nash Distance (% of pot)**, the EV a player gives up by playing the AI flop strategy against a maximally exploitative opponent (lower is better).

![Flop Nash Distance by Release](benchmarks/nash_distance_comparison.png)

## Release Summary

| Release | Date | Mean ND | Median ND | P95 ND | P99 ND | <0.2% Pot | <0.5% Pot | Plot | Strategies |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| [`v2`](benchmarks/v2/) | Dec. 19th, 2026 | 0.1118% | 0.0817% | 0.3233% | 0.6560% | 88.80% | 97.90% | [Open](benchmarks/v2/nash_distance.png) | [All 1,000](https://github.com/GTO-Genesis/ai-benchmarks/releases/download/solver-engine-v2/strategies-v2.jsonl.gz) |
| [`v1.1`](benchmarks/v1.1/) | Dec. 6th, 2026 | 0.1484% | 0.1121% | 0.3768% | 0.6133% | 78.10% | 98.00% | [Open](benchmarks/v1.1/nash_distance.png) | [All 1,000](https://github.com/GTO-Genesis/ai-benchmarks/releases/download/solver-engine-v1.1/strategies-v1.1.jsonl.gz) |
| [`v1`](benchmarks/v1/) | Dec. 1st, 2026 | 0.1549% | 0.1186% | 0.3964% | 0.6558% | 76.20% | 97.10% | [Open](benchmarks/v1/nash_distance.png) | [All 1,000](https://github.com/GTO-Genesis/ai-benchmarks/releases/download/solver-engine-v1/strategies-v1.jsonl.gz) |

## Reproducibility

To verify that our internal exact CFR referee agrees with an independent commercial solver, we cross-check benchmark spots directly in **PioSOLVER 3 Pro (`v3.12.2.1`)**, covering both unconstrained reference EVs and node-locked flop exploitability (Nash Distance) across `v1`, `v1.1`, and `v2`.

![EV Parity: GTO Genesis CFR vs. PioSOLVER 3 Pro CFR](verification/pio_ev_parity.png)

![Nash Distance Parity: GTO Genesis CFR vs. PioSOLVER 3 Pro CFR](verification/pio_nd_parity.png)

- **EV Parity (`Ref` + locked solves; 66 reference solves and 66 locked spots × 3 releases, 264 OOP + 264 IP EV points):** OOP `R² = 1.000000` (`MAE = 0.0028%` pot), IP `R² = 1.000000` (`MAE = 0.0041%` pot).
- **Nash Distance Parity (`v1`/`v1.1`/`v2`; 198 OOP + 198 IP exploitability checks):** OOP `R² = 0.998702` (`MAE = 0.0030%` pot), IP `R² = 0.998579` (`MAE = 0.0038%` pot).
- Full per-spot table ([`pio_verification_results.csv`](verification/pio_verification_results.csv)) and hardware disclosure: [`verification/`](verification/) *(more spots will be added as they finish solving)*.
- **Run any solve yourself** with zero external Python dependencies using [`verification/scripts/`](verification/scripts/):

```bash
# 1. Verify an exact reference solve (or add --export-upi ./upi to emit the raw Pio UPI script)
python verification/scripts/verify_reference.py --pio "C:\PioSOLVER\PioSOLVER3-pro.exe" --spots p2_8max_245

# 2. Verify a node-locked exploitability solve (Nash Distance)
python verification/scripts/verify_nash_distance.py --pio "C:\PioSOLVER\PioSOLVER3-pro.exe" --spots p2_8max_245 --versions v2 --download
```

## Repository Layout

- [`methodology/README.md`](methodology/README.md): Metric definition, 1,000-spot sampling rules, panel breakdown, tree profiles, rake/Stackelberg notes, and external-solver verification guide.
- [`methodology/spots.json`](methodology/spots.json): Complete spot definitions (one line per spot, 0-based `id` `0..999`, boards, pots, stacks, rake, trees, and exact starting ranges) for all 1,000 spots.
- [`methodology/spots_manifest.json`](methodology/spots_manifest.json): Lightweight category index mapping panels, stress buckets, rake, flop sizings, pot types, trimmed spots, and featured spots to 0-based spot IDs (`0..999`).
- [`benchmarks/reference/`](benchmarks/reference/): Exact full-tree CFR baseline `metadata.json`, full 1,000-spot `results.csv`, `nash_distance.png` chart, and flop-only reference strategy `artifacts/` for 5 featured spots spanning 6-Max, 8-Max, Heads-Up, and Stress (full 1,000-spot archive: [`strategies-reference.jsonl.gz`](https://github.com/GTO-Genesis/ai-benchmarks/releases/download/solver-engine-reference/strategies-reference.jsonl.gz)).
- `benchmarks/<version>/`: Per-release `metadata.json`, full 1,000-spot `results.csv` (indexed by 0-based `id`), `nash_distance.png` chart, and flop-only strategy `artifacts/` for the 5 featured spots (plus full 1,000-spot `.jsonl.gz` strategy archives hosted on GitHub Releases, linked with SHA-256 checksums in each `artifacts/index.json`).
- [`verification/`](verification/): Independent PioSOLVER 3 Pro CFR cross-check (`pio_verification_results.csv`, OOP/IP EV & Nash Distance parity scatterplots, and methodology/hardware disclosure).
- [`verification/scripts/`](verification/scripts/): Standalone MIT-licensed scripts ([`verify_reference.py`](verification/scripts/verify_reference.py) and [`verify_nash_distance.py`](verification/scripts/verify_nash_distance.py)) to reproduce any reference or node-locked solve in PioSOLVER 2/3 (or export raw `.upi` scripts).

## Independent Verification

Complete flop-only strategies for all 1,000 spots are published on [GitHub Releases](https://github.com/GTO-Genesis/ai-benchmarks/releases) as `strategies-<version>.jsonl.gz` (plus `SHA256SUMS.txt`) for every model release and the exact CFR reference baseline. Any spot in [`spots.json`](methodology/spots.json) can be loaded into an external exact solver (such as PioSOLVER or GTO+) and node-locked to the published flop strategies to verify the reported EVs and Nash Distance directly. See [Section 6 of the methodology](methodology/README.md#6-how-to-verify-in-an-external-solver) for format details and an extraction snippet.
