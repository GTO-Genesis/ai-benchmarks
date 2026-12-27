# Verification

This folder contains exact-CFR audits and standalone PioSOLVER reproduction scripts for the `bet-sizing-v1` benchmark.

## 1. Single-Size vs. Multi-Size Tree EV Loss

The main benchmark scores candidate choices under a single-size-only strategy (how close a chosen size gets to the exact-CFR optimal single size). This audit quantifies the baseline EV cost of simplifying to a single-size-only strategy in the first place, measuring how much EV is given up when reducing a full 5-size GTO tree (`[33%, 50%, 75%, 100%, all-in]` filtered to legal sizes) down to the single best bet or raise size from that menu (`% of pot`; lower is better). Every number in this section is pure exact CFR across 745 matched clean-menu spots (245 Flop, 250 Turn, 250 River; the remaining 5 deep-stack flop spots were too large to solve as 5-size multi-size trees).

Simplifying to the best single size stays close to the full 5-size GTO tree across formats, stack depths (SPR), and decision nodes (median loss: Flop `0.0000%`, Turn `0.0000%`, River `0.0206%`):

<img src="single_size_simplification_cost_breakdown.png" alt="Single-Size vs. Multi-Size EV Loss Breakdown" width="740">

Picking the right single size still matters hugely: against the same 5-size GTO tree, the best single size loses **4x to 36x less EV** overall by street (3.3x to 210x across Bet, Raise, and Reraise nodes) than a fixed `75%` bet/raise baseline (`b75`/`r75`, all-in when short) on every street:

<img src="best_vs_b75_r75.png" alt="Best Single Size vs. Fixed 75% (b75/r75)" width="740">

| Street | Spots | Best Single Mean | Median | P90 | P99 | Fixed 75% Mean | Per-Spot Results |
|---|---:|---:|---:|---:|---:|---:|---|
| **Flop** | 245 | 0.0086% | 0.0000% | 0.0164% | 0.1373% | 0.3047% | [`single_size_simplification_flop.csv`](single_size_simplification_flop.csv) |
| **Turn** | 250 | 0.0124% | 0.0000% | 0.0398% | 0.1636% | 0.2001% | [`single_size_simplification_turn.csv`](single_size_simplification_turn.csv) |
| **River** | 250 | 0.0842% | 0.0206% | 0.2528% | 0.5231% | 0.3327% | [`single_size_simplification_river.csv`](single_size_simplification_river.csv) |

Both `simplification_cost_pct` and `fixed_75_cost_pct` are clamped at `0` (`max(0, (multi_size_ev - single_ev) / pot_in_play * 100)`). On raked (non-zero-sum) pots, restricting root bet sizes can shift both players to a lower-rake Nash equilibrium where `best_single_ev > multi_size_ev`, whereas on pure zero-sum unraked (`0%` rake) spots no such shift occurs (unraked `0%` control means: Flop `0.0037%`, Turn `0.0183%`, River `0.1075%`).

## 2. Solver Convergence Audit

To verify that our primary exact-CFR solves (`<= 0.02%` dEV) introduce negligible noise, we re-solved 75 stratified spots (25 per street) 4x tighter to `<= 0.005%` dEV and measured how much EV the `0.02%` top pick gives up on the tighter curve ([`noise_floor_results.csv`](noise_floor_results.csv)).

| Street | Spots | Mean Noise Floor (% pot) | Max Noise (% pot) |
|---|---:|---:|---:|
| **Flop** | 25 | 0.00006% | 0.00127% |
| **Turn** | 25 | 0.00001% | 0.00021% |
| **River** | 25 | 0.00004% | 0.00096% |

This confirms that EV differences across candidate bet sizes are real signal and not solver noise (roughly 300x to 2,000x smaller than the measured EV losses).

## 3. PioSOLVER 3 Pro Verification

Our exact CFR engine is independently cross-checked against **PioSOLVER 3 Pro** in [`solver-engine-ai/verification/`](../../solver-engine-ai/verification/).

To reproduce any spot or multi-size comparison yourself in PioSOLVER 2/3 (or export plain-text `.upi` scripts), use the MIT-licensed scripts in [`scripts/`](scripts/) (zero external Python dependencies):
- [`verify_spot.py`](scripts/verify_spot.py): reproduces candidate-size exact solves from `methodology/spots_{flop,turn,river}.json`.
- [`verify_multisize.py`](scripts/verify_multisize.py): reproduces the 5-size vs. single-size tree comparison.
