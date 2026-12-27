# Bet Sizing AI - Benchmark Methodology (`bet-sizing-v1`)

This document describes the frozen, 100%-published benchmark suite used to evaluate **Bet Sizing AI** across releases on an identical population of **1,500 heads-up postflop spots** (500 Flop, 500 Turn, 500 River; deterministic seed `20261225`).

---

## 1. Metric: EV Lost

**EV Lost** measures how much EV a player gives up under a single-size-only strategy by using the AI-suggested bet or raise size instead of the exact-CFR optimal single size from the spot's legal sizing menu, expressed as a percentage of the pot in play (`pot + to_call`). Lower is better.

For every spot:
1. For each candidate size in the spot's legal menu, restrict Hero's aggressive option at the root to that single size and solve the full game tree with exact CFR to get Hero's exact EV.
2. Record the highest exact-CFR EV across the menu (`best_size_ev`) and the exact-CFR EV of the AI-suggested size (`picked_size_ev`).
3. Compute `EV Lost = (best_size_ev - picked_size_ev) / (pot + to_call) * 100`.

We also report **Exact Best-Size Rate**, the share of spots where EV Lost is `<= 0.01%` of pot. Because this metric evaluates single-size-only strategies against the optimal single size, the baseline EV cost of simplifying a full 5-size GTO tree down to a single size in the first place (alongside a fixed `75%` bet/raise baseline) is measured separately in [`../verification/`](../verification/).

**Exact CFR convergence:** Every candidate size across all 1,500 spots is solved with exact full-tree CFR targeting `<= 0.02%` of pot exploitability: `100%` of Turn and River solves and `99.81%` of Flop solves achieve `<= 0.02%`; `10 / 5,199` Flop solves (4,699 candidate sizes + 500 passive reference solves) stop between `0.021%` and `0.036%`, with chip conservation verified on 100% of solves. A 75-spot re-solve at `<= 0.005%` exploitability confirms a `0.00001%-0.00006%` mean referee noise floor (see [`../verification/`](../verification/)).

**Units & scale convention:** All `*_pct` values across JSON and CSV files are on a `0-100` percentage-point scale (e.g., `5.0` means `5%` rake, `0.02` means `0.02%` of pot). `pot`, `stacks`, `last_bet`, and `rake_cap` are in big blinds (`rake_cap` is `null` for uncapped raked spots and `0.0` for unraked spots).

---

## 2. Suite Design & Sampling (`N = 1,500`)

All 1,500 spots are published verbatim in [`spots_flop.json`](spots_flop.json), [`spots_turn.json`](spots_turn.json), [`spots_river.json`](spots_river.json) (one compact JSON object per line), with spot counts and SHA-256 checksums in [`spots_manifest.json`](spots_manifest.json). No outliers are filtered or dropped.

### Four Equal Panels (125 Spots Each Per Street)
To prevent any single format from dominating headline numbers, each street is split into four equal panels of 125 spots:

1. **6-Max Cash (`panel1_6max`, 125/street):** Seven stack depths from `20bb` to `200bb` (including `100bb` ante spots), `65 SRP / 30 3BP / 30 4BP`, and rake-matched preflop ranges.
2. **8-Max Straddle-Ante (`panel2_8max`, 125/street):** `200bb` effective stacks with a `0.5bb` ante and `2bb` straddle, `65 SRP / 30 3BP / 30 4BP`, and varied rake/cap settings.
3. **Heads-Up Cash (`panel3_hu`, 125/street):** Six stack depths from `40bb` to `200bb` (including `100bb` ante spots), `65 SRP / 30 3BP / 30 4BP`, and rake-matched preflop ranges.
4. **Stress (`panel4_stress`, 125/street = 5 x 25):** Out-of-library and boundary regimes: `stress_live_fish` (wide passive vs. tight ranges), `stress_extreme_spr_rake` (extreme SPRs and `10-20%` rake), `stress_thin_nodelock` (narrow/polarized ranges), `stress_spin` (short-stack and limped Spin & Go pots, `0%` rake), and `stress_synthetic` (random-weight ranges).

### Decision Nodes & Rake
Inside every panel on every street, spots cover all five postflop decision node types: `30%` unopened OOP (`u_oop`), `30%` unopened IP after an OOP check (`u_ip`), `15%` OOP facing a bet (`f_oop`), `15%` IP facing a bet (`f_ip`), and `10%` facing a raise (`facing_raise`, targeted 50/50 OOP/IP; 78 OOP / 72 IP overall).

Within each cash panel (`panel1_6max`, `panel2_8max`, `panel3_hu`), `50.4%` of spots use `5%` rake, `24.8%` are balanced across `1%`, `2%`, `3%`, `4%`, and `10%` rake, and `24.8%` are unraked (`0%`), using the same locked rake cap lists as [`solver-engine-ai`](../../solver-engine-ai/methodology/README.md).

### Sizing Menus (50/50 Split)
Every spot enforces real No-Limit Hold'em `>= 1bb` minimum bet/raise legality and at least 3 legal aggressive options including all-in:
- **Clean Standard Menus (`250`/street):** Standard poker sizes `[20%, 33%, 50%, 66%, 75%, 100%, 125%, 150%, 200%]` filtered to legal non-all-in sizes, plus all-in.
- **Integer-Precision Menus (`250`/street):** Up to 9 distinct legal integer percentages drawn across six sizing bands (`10%-275%`), plus all-in, to verify continuous sizing accuracy beyond fixed anchor sizes.

---

## 3. Continuation Trees

To keep every spot directly reproducible in external solvers, exact CFR evaluation uses three static SPR-keyed continuation tree profiles published in [`trees.json`](trees.json), selected by `hero_spr = min(hero_stack, villain_stack + last_bet) / (pot + last_bet)`:

- **Shallow SPR (`< 3.0`):** current-street bets `[10, 25, 50, 100]`, raises `[50]`; later-street bets `[50, 100]`, raises `[50]`.
- **Mid SPR (`3.0 <= SPR < 8.0`):** current-street bets `[25, 50, 75, 125]`, raises `[75]`; later-street bets `[50, 100]`, raises `[75]`.
- **Deep SPR (`>= 8.0`):** current-street bets `[33, 75, 150, 300]`, raises `[100]`; later-street bets `[50, 100]`, raises `[100]`.

All-in is available at every betting and raising node. `later_street_*` sizes (`[50, 100]` bets) apply only to Turn and River continuations of **Flop** spots; on **Turn** spots, River continuations use the same `current_street_*` profile sizes. On flop spots, later-street bets or raises committing `>= 75%` of effective stack snap to all-in. Rake is `min(rake_pct / 100 * final_pot, rake_cap)` applied on flop-and-later pots (including folds, raking only the matched pot).

---

## 4. What This Benchmark Does Not Cover

1. **Multi-size trees (2+ sizes simultaneously):** The main benchmark evaluates single-size-only strategies against the exact-CFR optimal single size. The baseline EV cost of simplifying a full 5-size GTO tree down to a single size in the first place (and how much picking the right single size saves over a fixed `75%` baseline) is measured separately in [`../verification/`](../verification/).
2. **Arbitrary custom continuation trees:** Exact CFR evaluation uses the three static SPR-keyed profiles in [`trees.json`](trees.json).
3. **Interactive mid-tree nodelocking:** While `stress_thin_nodelock` tests narrow starting ranges, this suite evaluates unconstrained exact-CFR continuations.
4. **ICM, PKO, or multiway (>2-player) pots:** All 1,500 spots are heads-up chip-EV (with or without rake).

---

## 5. How to Verify in an External Solver

Our exact CFR engine is independently cross-checked against **PioSOLVER 3 Pro** in [`solver-engine-ai/verification/`](../../solver-engine-ai/verification/).

Every spot in [`spots_flop.json`](spots_flop.json), [`spots_turn.json`](spots_turn.json), [`spots_river.json`](spots_river.json) includes the complete board, pot, stacks, rake, legal sizing menu, and exact starting ranges, and [`trees.json`](trees.json) specifies the continuation tree.

To verify any spot or multi-size comparison directly in PioSOLVER 2/3 (or export plain-text `.upi` scripts to inspect), use the standalone scripts in [`../verification/scripts/`](../verification/scripts/) ([`verify_spot.py`](../verification/scripts/verify_spot.py) and [`verify_multisize.py`](../verification/scripts/verify_multisize.py)).
