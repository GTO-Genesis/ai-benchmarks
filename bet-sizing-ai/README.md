# Bet Sizing AI

Bet Sizing AI suggests optimal bet and raise sizes on Flop, Turn, and River in [GTO Genesis](https://gtogenesis.com).

Every release is evaluated on the same frozen, 100%-published 1,500-spot benchmark suite ([methodology](methodology/README.md), [manifest](methodology/spots_manifest.json)) using **EV Lost (% of pot)**: assuming a single-size-only strategy, how much EV a player gives up by using the AI-suggested size instead of the exact-CFR optimal single size from the legal sizing menu (lower is better).

Across all three streets, `v2` cuts mean EV loss by **24% to 63%** compared to `v1`, improving accuracy consistently across all four formats (`6-Max Cash`, `8-Max Straddle`, `HU Cash`, `Stress`) and every decision type (`Unopened Bet`, `Facing Bet`, `Facing Raise`):

![Flop EV Loss Breakdown Comparison (v1 vs. v2)](benchmarks/flop/ev_loss_breakdown_comparison.png)

![Turn EV Loss Breakdown Comparison (v1 vs. v2)](benchmarks/turn/ev_loss_breakdown_comparison.png)

![River EV Loss Breakdown Comparison (v1 vs. v2)](benchmarks/river/ev_loss_breakdown_comparison.png)

## Release Summary

### Flop

| Release | Date | Mean EV Lost | Median | P95 | Plot | Breakdown |
|---|---|---:|---:|---:|---|---|
| [`v2`](benchmarks/flop/v2/) | Nov. 23rd, 2026 | 0.0172% | 0.0000% | 0.0791% | [Open](benchmarks/flop/v2/ev_loss.png) | [Open](benchmarks/flop/v2/ev_loss_breakdown.png) |
| [`v1`](benchmarks/flop/v1/) | Nov. 14th, 2026 | 0.0339% | 0.0001% | 0.2021% | [Open](benchmarks/flop/v1/ev_loss.png) | [Open](benchmarks/flop/v1/ev_loss_breakdown.png) |

### Turn

| Release | Date | Mean EV Lost | Median | P95 | Plot | Breakdown |
|---|---|---:|---:|---:|---|---|
| [`v2`](benchmarks/turn/v2/) | Nov. 23rd, 2026 | 0.0211% | 0.0000% | 0.1144% | [Open](benchmarks/turn/v2/ev_loss.png) | [Open](benchmarks/turn/v2/ev_loss_breakdown.png) |
| [`v1`](benchmarks/turn/v1/) | Nov. 14th, 2026 | 0.0577% | 0.0071% | 0.2763% | [Open](benchmarks/turn/v1/ev_loss.png) | [Open](benchmarks/turn/v1/ev_loss_breakdown.png) |

### River

| Release | Date | Mean EV Lost | Median | P95 | Plot | Breakdown |
|---|---|---:|---:|---:|---|---|
| [`v2`](benchmarks/river/v2/) | Nov. 18th, 2026 | 0.0198% | 0.0000% | 0.1076% | [Open](benchmarks/river/v2/ev_loss.png) | [Open](benchmarks/river/v2/ev_loss_breakdown.png) |
| [`v1`](benchmarks/river/v1/) | Nov. 14th, 2026 | 0.0259% | 0.0000% | 0.1542% | [Open](benchmarks/river/v1/ev_loss.png) | [Open](benchmarks/river/v1/ev_loss_breakdown.png) |

Per-street EV loss distributions across all 500 spots show `v2` shifting errors tightly toward `0.00%` of pot compared to `v1`:

![Flop EV Loss Comparison (v1 vs. v2)](benchmarks/flop/ev_loss_comparison.png)

![Turn EV Loss Comparison (v1 vs. v2)](benchmarks/turn/ev_loss_comparison.png)

![River EV Loss Comparison (v1 vs. v2)](benchmarks/river/ev_loss_comparison.png)

## Reproducibility

Our exact CFR engine is independently verified against **PioSOLVER 3 Pro** in [`solver-engine-ai/verification/`](../solver-engine-ai/verification/). Because the main benchmarks above evaluate single-size-only strategies against the exact-CFR optimal single size, [`verification/`](verification/) also measures the baseline EV cost of simplifying to a single size in the first place (against a full 5-size GTO tree), alongside a fixed `75%` baseline, a 75-spot convergence audit, and standalone scripts to reproduce any solve yourself.

**Baseline cost of simplifying to a single size:** Comparing the exact-CFR best single size against a full 5-size GTO tree (`[33%, 50%, 75%, 100%, all-in]`) across 745 matched clean-menu spots (245 Flop, 250 Turn, 250 River; the remaining 5 deep-stack flop spots were too large to solve multi-size) shows that simplifying to a single size gives up very little EV across formats, stack depths (SPR), and decision nodes:

<img src="verification/single_size_simplification_cost_breakdown.png" alt="Single-Size vs. Multi-Size EV Loss Breakdown" width="720">

**Why picking the right single size still matters:** Against that same 5-size GTO tree, the best single size loses **4x to 36x less EV** overall by street (3.3x to 210x across Bet, Raise, and Reraise nodes) than a fixed `75%` bet/raise baseline (`b75`/`r75`, all-in when short) on every street:

<img src="verification/best_vs_b75_r75.png" alt="Best Single Size vs. Fixed 75% (b75/r75)" width="720">

- **Single-Size vs. Multi-Size Tree EV Loss (745 spots):** Flop `0.0086%` mean (`0.0000%` median, `0.0164%` P90), Turn `0.0124%` mean (`0.0000%` median, `0.0398%` P90), River `0.0842%` mean (`0.0206%` median, `0.2528%` P90), vs. `0.3047%` / `0.2001%` / `0.3327%` for fixed `75%` (full table and per-spot CSVs in [`verification/`](verification/)).
- **Solver Convergence Audit (`<= 0.005%` dEV across 75 spots):** `0.00001%` to `0.00006%` mean noise floor across streets ([`noise_floor_results.csv`](verification/noise_floor_results.csv)).
- **Run any solve yourself** with zero external Python dependencies using [`verification/scripts/`](verification/scripts/):

```bash
# 1. Verify a spot's candidate sizes (or add --export-upi ./upi to emit raw Pio UPI scripts)
python verification/scripts/verify_spot.py --pio "C:\PioSOLVER\PioSOLVER3-pro.exe" --spots flop_001 turn_005 river_017

# 2. Verify a single-size vs. 5-size multi-size tree comparison
python verification/scripts/verify_multisize.py --pio "C:\PioSOLVER\PioSOLVER3-pro.exe" --spots flop_001 turn_041 river_001
```

## Limitations and Scope

The main release tables above measure **single-size selection EV loss** against the exact-CFR optimal single size from each spot's legal candidate menu, not the EV gap to an unconstrained multi-size tree. [`verification/`](verification/) separately bounds the baseline EV cost of simplifying from a 5-size GTO tree (`[33%, 50%, 75%, 100%, all-in]`) to a single size across 745 matched clean-menu spots (excluding 5 deep-stack flop spots that were too large to solve multi-size). Full flop strategy exploitability (Nash Distance) is benchmarked separately in [`solver-engine-ai/`](../solver-engine-ai/).

## Repository Layout

- [`methodology/README.md`](methodology/README.md): Metric definition, 1,500-spot sampling rules, panel and menu design, continuation trees, and external-solver verification guide.
- [`spots_flop.json`](methodology/spots_flop.json), [`spots_turn.json`](methodology/spots_turn.json), [`spots_river.json`](methodology/spots_river.json): Complete spot definitions (one line per spot: boards, pots, stacks, rake, legal sizing menus, and exact starting ranges).
- [`methodology/spots_manifest.json`](methodology/spots_manifest.json): Frozen manifest with spot counts and SHA-256 checksums for all street files.
- [`methodology/trees.json`](methodology/trees.json): Static SPR-keyed continuation tree profiles used for exact CFR evaluation.
- `benchmarks/{flop,turn,river}/`: Per-street v1 vs. v2 comparison charts (`ev_loss_comparison.png`, `ev_loss_breakdown_comparison.png`), plus `v1/` and `v2/` release folders each containing `metadata.json`, full 500-spot `results.csv`, per-release plots (`ev_loss.png`, `ev_loss_breakdown.png`), and 5 featured spot `artifacts/`.
- [`verification/`](verification/): Single-size vs. multi-size EV loss study (`single_size_simplification_cost_breakdown.png`, `best_vs_b75_r75.png`, and per-spot CSVs), 75-spot convergence audit, and link to our PioSOLVER engine cross-check.
- [`verification/scripts/`](verification/scripts/): Standalone MIT-licensed scripts ([`verify_spot.py`](verification/scripts/verify_spot.py) and [`verify_multisize.py`](verification/scripts/verify_multisize.py)) to reproduce any spot or multi-size comparison in PioSOLVER 2/3 (or export raw `.upi` scripts).

## Independent Verification

All 1,500 spot definitions, exact starting ranges, candidate sizing menus, and static continuation trees ([`trees.json`](methodology/trees.json)) are published in [`methodology/`](methodology/). Any spot can be loaded into an external exact solver (such as PioSOLVER or GTO+) to verify the reported exact-CFR EVs and EV Lost directly. See [Section 5 of the methodology](methodology/README.md#5-how-to-verify-in-an-external-solver) for details.
