# Solver Engine AI - Benchmark Methodology (`solver-engine-v1`)

This document describes the frozen, 100%-published benchmark suite used to evaluate **Solver Engine AI** across releases on an identical population of **1,000 heads-up postflop spots** (deterministic generator seed `20261222`).

---

## 1. Metric: Nash Distance

**Nash Distance** measures how much EV a player gives up by using the AI-assisted flop strategy against a maximally exploitative opponent, expressed as a percentage of the flop pot. Lower is better.

For every spot:
1. Solve the full postflop game tree with exact CFR to establish reference EVs for both OOP and IP.
2. Solve the flop with Solver Engine AI to obtain flop strategies for both players.
3. Lock all OOP flop decision nodes to the AI flop strategy and let IP play a maximally exploitative exact CFR response across the entire tree. Record OOP's resulting EV.
4. Repeat with all IP flop decision nodes locked to the AI flop strategy and OOP maximally exploiting. Record IP's resulting EV.
5. Compute each player's Nash Distance as `(ref_ev - locked_ev) / pot * 100`. The spot's Nash Distance is the mean of OOP and IP.

Because turn and river play in GTO Genesis is solved with exact CFR, locking only the flop decision nodes directly measures the exploitability introduced by the AI flop approximation.

**Exact reference convergence:** Across the 1,000 benchmark spots, the exact CFR reference solves achieve a mean exploitability of `0.0188%` of pot and median `0.0190%`, with `984 / 1,000` spots at `<= 0.020%` and `5` narrow-range `thin_nodelock` spots stopping at `0.109%-0.210%` (see `benchmarks/reference/results.csv`). In exported flop strategy artifacts, any off-path decision node with `0.0` reach probability for the acting player is exported with `combos: {}` and `0.0` `aggregate_freqs`, and has no effect on node-locked EV.

**Units & scale convention:** All `*_pct` values across JSON and CSV files are on a `0-100` percentage-point scale (e.g., `5.0` means `5%` rake, `0.11` means `0.11%` of pot, `76.2` means `76.2%` of spots), while action frequencies in `artifacts/*.json` (`aggregate_freqs`, `combos`) are probabilities in `[0, 1]` summing to `1.0`.

---

## 2. Suite Design & Sampling (`N = 1,000`)

Every spot in `spots.json` is assigned a 0-based integer `id` (`0..999`) that aligns 1:1 with the row order of `benchmarks/*/results.csv` and the `scores[]` array in `benchmarks/*/metadata.json`. For fast category slicing without parsing the full `spots.json` file, see [`spots_manifest.json`](spots_manifest.json).

Every spot in `spots.json` is published; no outliers are filtered or dropped.

### Board Selection
All 1,755 strategically unique (suit-isomorphic) flops are enumerated and shuffled once using the fixed seed `20261222`. The benchmark draws **1,000 distinct canonical flops without replacement**, followed by an independent uniform random permutation of suits. Both the rendered `board` and `canonical_board` are recorded in `spots.json`.

### Four Equal Panels (250 Spots Each)
To prevent any single format (such as 100bb 6-Max single-raised pots) from dominating headline numbers, the suite is split into four equal panels of 250 spots:

1. **6-Max Cash (`6max`, 250 spots):** Seven stack depths from `20bb` to `200bb` (`100bb` weighted at 31.2%, including 100bb ante spots), with an exact `130 SRP / 60 3BP / 60 4BP` pot-type split and rake-matched preflop ranges.
2. **8-Max Straddle-Ante (`8max`, 250 spots):** `200bb` effective stacks with a `0.5bb` ante and `2bb` straddle, exact `130 SRP / 60 3BP / 60 4BP` split, and varied rake/cap settings.
3. **Heads-Up Cash (`hu`, 250 spots):** Six stack depths from `40bb` to `200bb` (including 100bb ante spots), exact `130 SRP / 60 3BP / 60 4BP` split, and rake-matched preflop ranges.
4. **Stress (`stress`, 250 spots = 5 x 50):** Out-of-library and boundary regimes designed to test continuous generalization:
   - `live_fish` (50): Wide recreational ranges (55-80% VPIP) vs. tight linear or polarized ranges (10-25% VPIP), 60-200bb, 0-10% rake.
   - `extreme_spr_rake` (50): High rake (10-20% with high caps), ultra-low SPR (`0.2-1.0`), and ultra-deep SPR (`25-60`).
   - `thin_nodelock` (50): Polarized or pruned starting ranges with effective range size `<= 15` on at least one side.
   - `weird_trees_spin` (50): Asymmetric/unusual flop trees (overbet-only, tiny+huge combinations, donk-heavy trees) plus short-stack and limped Spin & Go pots (0% rake).
   - `synthetic` (50): Non-poker random-weight ranges across all 1,326 hand combinations (both full and sparse).

### Rake & Locked Cap Lists
Within each of the three cash panels (`6max`, `8max`, `hu`):
- **50.4%** (126 spots) use `5%` rake.
- **24.8%** (62 spots) are balanced uniformly across `1%`, `2%`, `3%`, `4%`, and `10%` rake.
- **24.8%** (62 spots) are unraked (`0%`, zero-sum control).

Raked spots draw caps uniformly from permanently frozen cap lists (`[0.75, 1.0, 1.375, 1.6, 2.5, 3.0, 4.0, 5.0, 8.0, 10.0]` bb for 6-Max/8-Max; `[0.188, 0.25, 0.4, 0.48, 0.625, 0.75, 1.25, 2.0, 2.5]` bb for HU), matched to feasible spots without clamping.

---

## 3. Tree Profiles & Trimmed-Tree Disclosure

### Flop & Continuation Trees
- Across the 950 standard-tree spots (Panels 1-3 plus Stress buckets other than `weird_trees_spin`), flop bet sizing is symmetric (OOP = IP) with **`482` single-size (`50.7%`)** and **`468` multi-size (`182` `K=2`, `163` `K=3`, `123` `K=4`)** spots (fewer `K=4` trees appear at low SPR where fewer distinct non-all-in sizes fit below the all-in commitment threshold).
- Turn and river continuation trees follow three fixed profiles keyed by flop SPR:
  - **Low SPR (`< 3.0`):** turn `[10, 25, 50, 75]`, river OOP `[25, 75]` / IP `[25, 75]`, turn/river raise `[50]`.
  - **Mid SPR (`3.0 <= SPR < 8.5`):** turn `[25, 50, 75, 125]`, river OOP `[25, 75]` / IP `[50, 100]`, turn/river raise `[50]`.
  - **High SPR (`>= 8.5`):** turn `[33, 75, 150, 250]`, river OOP `[33, 100]` / IP `[75, 150]`, turn/river raise `[100]`.
- **Tree construction rules (`tree_detail`):**
  - **All-in commitment (`ai_commit`):** Any non-all-in bet or raise size that commits `>= ai_commit * effective_stack` is pruned/snapped to all-in.
  - **Unconditional all-in:** `allin` is available at every betting and raising decision node.
  - **Pot-relative raises:** Raise and reraise sizes are percentages of the pot after calling (`call_pot`).
  - **Rake model:** `min(rake_pct / 100 * final_pot, rake_cap)` is applied on all flop-and-later pots (including pots ending in a flop fold).

### 35-Spot Trim Disclosure
Exactly **35 of 1,000 spots (3.5%)** (34 high-SPR and 1 mid-SPR (`SPR = 7.95`) multi-size spots) use a slightly lighter continuation tree (`turn = [33, 75, 150]` OOP & IP, `flop raise = [100]` OOP & IP) so full exact reference solves remain tractable. Every trimmed spot is explicitly flagged with `tree_trimmed: true` in both `spots.json` and each release's `results.csv`, and exact tree parameters for every spot are recorded under `tree_detail`.

---

## 4. Non-Zero-Sum Rake & Stackelberg Dynamics

In an unraked (`0%`) spot, poker is strictly zero-sum (`EV_oop + EV_ip = pot`), so locking OOP's flop strategy causes OOP's EV loss to equal IP's best-response gain (`ND_oop = exploiter_gain_ip`).

Under rake, poker is **non-zero-sum** (`EV_oop + EV_ip = pot - E[rake]`). Locking one player's flop strategy creates a Stackelberg game in which the unconstrained opponent's best response can shift pot sizes and change total expected rake paid (`rake_delta`):

- `ND_oop = exploiter_gain_ip_pct + rake_delta_oop_pct`
- `ND_ip = exploiter_gain_oop_pct + rake_delta_ip_pct`

Because `rake_delta` can be either negative (when the locked strategy induces less total rake than Nash) or positive (when it induces more total rake), this rake shift adds variance in **both directions**: some raked spots dip slightly below `0%`, while others are pushed upward above their underlying exploiter gain. Across the suite, these positive and negative shifts largely cancel out (which is why raked Nash Distance, raked exploiter gain, and the unraked `0%` zero-sum control have very similar means). For that reason, negative Nash Distance values are **never clamped** to `0`: clamping would remove the negative rake shifts while keeping the positive ones, biasing the average upward. Every release's `results.csv` publishes raw EVs, exploiter gain, and rake delta per spot, and `metadata.json` reports the `unraked` (`0%`) slice separately as an exact zero-sum control. On a small subset of small-pot unraked spots, residual reference exploitability and 3-decimal EV precision can introduce tiny `+/-0.005%-0.05%` zero-sum rounding noise (explaining `unraked.min = -0.0065%` and small non-zero `ref_rake_paid` on a few `0%`-rake rows).

---

## 5. What This Benchmark Does Not Cover

1. **External third-party solver cross-checks:** Independent verification against third-party solvers (e.g., PioSOLVER, GTO+) is tracked separately from this internal exact-CFR referee suite.
2. **OOP check-only (no-donk) trees:** Outside `weird_trees_spin`, flop bet sizes are symmetric, so OOP always has donk-bet options at the root.
3. **Interactive mid-tree nodelocking:** While `thin_nodelock` tests narrow/pruned starting ranges, this benchmark evaluates unconstrained AI flop solves rather than mid-tree user-locked solves.
4. **Arbitrary custom turn/river trees:** Turn and river continuations follow the three SPR-keyed profiles (plus the 35 flagged trims).
5. **ICM, PKO, or multiway (>2-player) pots:** All 1,000 spots are heads-up chip-EV (with or without rake).

---

## 6. How to Verify in an External Solver

Every spot in [`spots.json`](spots.json) includes the complete board, pot, effective stack, rake percentage and cap, full bet/raise/all-in tree (`tree_detail`), and exact starting ranges (169-class weights, or exact 4-character combo weights in `oop_range` / `ip_range` whenever combos vary within a hand class).

**Full 1,000-spot strategy archives:** In addition to the 5 featured spots stored uncompressed under `benchmarks/<version>/artifacts/`, the complete flop-only strategies for **all 1,000 spots** (for every model release and the exact `reference` baseline) are published as gzipped JSON Lines (`strategies-<version>.jsonl.gz`, ~50 MB each) on [GitHub Releases](https://github.com/GTO-Genesis/ai-benchmarks/releases), with exact download URLs and SHA-256 checksums recorded in `benchmarks/<version>/artifacts/index.json` (`full_archive`) and linked from the top-level [`README.md`](../README.md). Each line uses the exact same JSON schema as the featured spot files, plus a 0-based integer `id` (`0..999`) matching `spots.json` and `results.csv`:

```python
import gzip, json

with gzip.open("strategies-v2.jsonl.gz", "rt", encoding="utf-8") as f:
    for line in f:
        art = json.loads(line)
        if art["id"] == 560:  # or art["spot_id"] == "p1_6max_186"
            print(art["spot_id"], art["summary"], len(art["nodes"]))
            break
```

To verify any spot independently in an external exact solver (such as PioSOLVER or GTO+):
1. Load the spot's board, pot, effective stack, rake (`min(rake_pct / 100 * final_pot, rake_cap)` applied on flop-and-later pots including flop folds), starting ranges, and `tree_detail` from [`spots.json`](spots.json) using the tree rules in Section 3 (unconditional `allin`, `ai_commit` pruning/snapping, pot-relative raises).
2. Solve the spot to get independent exact reference EVs and compare against `benchmarks/reference/artifacts/<spot_id>.json` (or `strategies-reference.jsonl.gz` for all 1,000 spots) and `ref_ev_oop` / `ref_ev_ip` in `benchmarks/<version>/results.csv`.
3. Node-lock OOP's (and separately IP's) flop decision nodes to the strategies published in `benchmarks/<version>/artifacts/<spot_id>.json` (or `strategies-<version>.jsonl.gz` for all 1,000 spots) and re-solve to verify the locked EVs and Nash Distance directly.

**Artifact field notes:**
- In model release artifacts (`benchmarks/<version>/artifacts/<spot_id>.json` and `strategies-<version>.jsonl.gz`), `summary.oop_ev` and `summary.ip_ev` are the AI flop solve's own reported EVs (not `ref_ev` or `lock_ev`, which are recorded in `results.csv`).
- Each node's `pot` field records the matched pot before the most recent unmatched bet.
- Nodes with `0.0` reach probability for the acting player are exported with `combos: {}` and `0.0` `aggregate_freqs`, and do not affect node-locked EV.
