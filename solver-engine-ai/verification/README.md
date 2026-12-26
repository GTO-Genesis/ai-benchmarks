# Independent PioSOLVER 3 Pro CFR Cross-Check

This folder verifies that **GTO Genesis CFR** (the exact CFR referee used to grade all 1,000 spots in [`benchmarks/`](../benchmarks/)) matches **PioSOLVER 3 Pro (`v3.12.2.1`)** on both unconstrained reference EVs and node-locked flop exploitability (Nash Distance). Every PioSOLVER solve reconstructs the exact board, pot, stack, rake (including flop-fold raking), starting ranges, and full flop/turn/river betting tree from [`methodology/spots.json`](../methodology/spots.json) (auto-scaled to integer chips `< 65535`), solved to `<= 0.02%` dEV (`1,500`-step cap with `v4` floor plateau stop) for reference solves and `<= 0.05%` dEV (`1,200`-step cap, `set_isomorphism 0 0`) for node-locked solves.

Currently includes **34** reference solves and **34** locked spots × 3 releases (**238** PioSOLVER solves total; full per-solve data in [`pio_verification_results.csv`](pio_verification_results.csv)); more spots will be added as they finish solving.

## 1. EV Parity (OOP & IP)

Every point compares GTO Genesis CFR against PioSOLVER 3 Pro CFR in `% of flop pot`, colored by solve type (`Ref`, `v1`, `v1.1`, `v2`).

![EV Parity: GTO Genesis CFR vs. PioSOLVER 3 Pro CFR](pio_ev_parity.png)

## 2. Nash Distance Parity (OOP & IP)

Every point compares the node-locked flop exploitability (`(ref_ev - locked_ev) / pot * 100`) measured by GTO Genesis CFR against PioSOLVER 3 Pro CFR across `v1`, `v1.1`, and `v2`.

![Nash Distance Parity: GTO Genesis CFR vs. PioSOLVER 3 Pro CFR](pio_nd_parity.png)

## Summary

| Check | Side | Points | R² (vs y = x) | Mean Bias (% pot) | MAE (% pot) | Max Abs Diff (% pot) |
|---|---|---:|---:|---:|---:|---:|
| EV Parity (`Ref` + locked) | OOP | 136 | 1.000000 | -0.0003% | 0.0027% | 0.0080% |
| EV Parity (`Ref` + locked) | IP | 136 | 1.000000 | +0.0013% | 0.0048% | 0.0520% |
| Nash Distance (`v1`/`v1.1`/`v2`) | OOP | 102 | 0.999311 | +0.0000% | 0.0023% | 0.0134% |
| Nash Distance (`v1`/`v1.1`/`v2`) | IP | 102 | 0.989519 | -0.0005% | 0.0040% | 0.0274% |

## Run Any Solve Yourself

Use the MIT-licensed scripts in [`scripts/`](scripts/) (zero external Python dependencies):
- [`verify_reference.py`](scripts/verify_reference.py) — reproduces an exact reference solve in PioSOLVER (or exports the raw `.upi` setup script via `--export-upi`).
- [`verify_nash_distance.py`](scripts/verify_nash_distance.py) — node-locks our published flop strategies in PioSOLVER and computes OOP & IP Nash Distance (or exports the raw `.upi` scripts via `--export-upi`).

## Hardware Disclosure

Our local PioSOLVER verification host has 32 GB RAM (22 GB VM, `<= 19 GB` Pio tree cap), covering 738 of the 1,000 benchmark spots across all four panels (`6max`, `8max`, `hu`, `stress`), raked and unraked pots, and `K = 1..4` flop sizings. The remaining 262 deep-stack wide-range trees require 20–65 GB RAM in PioSOLVER and can be verified directly with our scripts on any 64 GB+ workstation.
